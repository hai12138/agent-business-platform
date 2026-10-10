"""Real disposable PostgreSQL + public ASGI task recovery; synthetic IdP/Workflow.

No TCP/browser/real Flowable claim. The first response body is discarded by the
ASGI transport sink; recovery must use the unchanged original request envelope.
All policy changes are confined to the new fixture database, never an installation.
"""

from __future__ import annotations

import asyncio
import json
import os
from dataclasses import replace
from uuid import uuid4

# Reject operational configuration before importing production main's default app.
if any(
    name.startswith(
        (
            "PG",
            "PLATFORM_",
            "KEYCLOAK_",
            "S1_TEST_",
            "S3_FLOWABLE_",
            "DSH_",
            "MODEL_",
            "PROVIDER_",
            "CONTENT_",
            "INTEGRATION_",
        )
    )
    or name == "SSLKEYLOGFILE"
    for name in os.environ
):
    raise ValueError("fixture_requires_clean_environment")

from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import DataScope, PermissionDomain
from agent_platform_api.main import create_app
from agent_platform_api.persistence.role_repository import (
    PostgresBusinessRoleRepository,
)
from agent_platform_api.role.service import BusinessRoleService
from agent_platform_api.runtime.dispatch import RuntimeDispatcher
from agent_platform_api.runtime.domain import BusinessStart
from agent_platform_api.runtime.service import RuntimeService
from agent_platform_api.runtime.task_dispatch import TaskDispatcher
from agent_platform_api.runtime.tasks import TaskObservation
from publication_fixtures import publication_scenario
from test_access_http import SyntheticVerifier, access_request, bearer
from test_runtime_dispatch import ExternalEngine
from test_runtime_task_effects import Record, TaskEngine

from tools.test_lifecycle_fixture import isolated_database


async def discard_asgi_body(app, path: str, body: dict) -> int:
    """Send a real public ASGI request, retaining no first-response body or intent ID."""
    incoming = [
        {"type": "http.request", "body": json.dumps(body).encode(), "more_body": False}
    ]
    status = 0

    async def receive():
        return incoming.pop(0) if incoming else {"type": "http.disconnect"}

    async def send(message):
        nonlocal status
        if message["type"] == "http.response.start":
            status = message["status"]
        # Intentionally do not collect, parse or return http.response.body.

    await app(
        {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": path,
            "raw_path": path.encode("ascii"),
            "query_string": b"",
            "root_path": "",
            "headers": [
                (b"host", b"test"),
                (b"content-type", b"application/json"),
                *bearer("reader-token"),
            ],
            "client": ("127.0.0.1", 12345),
            "server": ("test", 80),
        },
        receive,
        send,
    )
    return status


def test_completed_self_task_recovers_original_key_after_lost_response_but_not_revocation():
    with isolated_database() as dsn:
        scenario = publication_scenario(dsn, operation="task_action")
        human = scenario.services.testing.queries.human
        tasks = scenario.services.testing.queries.actions
        actions = scenario.services.actions
        runtime = RuntimeService(human.runtime, human.versions)
        BusinessRoleService(PostgresBusinessRoleRepository(dsn)).assign_user(
            scenario.role_id, scenario.other.id
        )
        snapshot = scenario.access.policy_snapshot()
        policies = tuple(
            replace(
                policy,
                id=uuid4(),
                scope=DataScope.SELF_OWNED
                if (policy.resource_type, policy.action) == ("human_task", "read")
                else policy.scope,
            )
            for policy in snapshot.policies
            if policy.domain is PermissionDomain.BUSINESS
            and policy.role_id == scenario.role_id
        )
        assert (
            sum(
                policy.resource_type == "human_task" and policy.action == "read"
                for policy in policies
            )
            == 1
        )
        scenario.access.replace_role_policies(
            PermissionDomain.BUSINESS,
            scenario.role_id,
            policies,
            expected_version=snapshot.version,
            actor_id=scenario.subject.id,
        )
        authority = scenario.services.publications.authority
        app = create_app(
            access_application=AccessApplication(
                authority.repository,
                authority.directory,
                SyntheticVerifier(),
                authority.authorization,
            )
        )
        app.state.publication_services = scenario.services
        app.state.runtime_service = runtime
        app.state.task_action_service = tasks
        headers = bearer("reader-token")

        deployment = runtime.deploy(
            scenario.version.business_id,
            scenario.version.id,
            actor_id=scenario.subject.id,
            key="self-recovery-deploy",
            trace_id=uuid4(),
        )
        workflow = ExternalEngine(
            human.runtime.deployment(deployment.target_id).process_key
        )
        workflow_worker = RuntimeDispatcher(
            human.runtime, workflow, human.authorization
        )
        assert workflow_worker.dispatch(deployment.id).state == "succeeded"
        started = runtime.start(
            BusinessStart(
                deployment_id=deployment.target_id,
                source="admin_test",
                idempotency_key="self-recovery-start",
            ),
            actor_id=scenario.other.id,
            trace_id=uuid4(),
        )
        assert workflow_worker.dispatch(started.id).state == "succeeded"
        task = human.observe(
            started.target_id,
            TaskObservation(
                engine_task_id="task",
                process_instance_id="process-1",
                definition_id="definition-1",
                node_id="review",
            ),
            trace_id=uuid4(),
        )
        assert (
            task.state == "assigned"
            and task.participants[0].user_id == scenario.subject.id
        )
        task_path = "/v1/human-tasks/" + str(task.id)
        assert access_request(app, "GET", task_path, headers=headers)[0] == 200
        assert (
            access_request(app, "GET", task_path + "/interaction", headers=headers)[0]
            == 200
        )
        path = (
            "/v1/business-capability-publications/candidates/"
            + str(scenario.candidate.id)
            + "/action-tests"
        )
        body = {
            "kind": "task_action",
            "task_id": str(task.id),
            "action": "complete",
            "expected_revision": task.revision,
            "idempotency_key": "lost-self-completion",
            "fields": {},
            "confirmed": True,
        }
        assert asyncio.run(discard_asgi_body(app, path, body)) == 202
        # Server-only evidence lookup, not a client read of the discarded response.
        retained = actions.repository.find(scenario.subject.id, body["idempotency_key"])
        assert retained is not None
        before_command = tasks.commands.command(retained.command_id)
        assert before_command.before == task
        engine = TaskEngine()
        engine.record = Record(definition_id="definition-1", instance_id="process-1")
        worker = TaskDispatcher(tasks, engine, admission=actions)
        succeeded = worker.dispatch(retained.command_id)
        assert succeeded.state == "succeeded" and engine.writes == 1
        completed = human.tasks.task(task.id)
        assert completed.state == "completed" and completed.revision > task.revision
        # Natural loss of SELF read scope after original participant completion.
        assert access_request(app, "GET", task_path, headers=headers)[0] == 403
        assert (
            access_request(app, "GET", task_path + "/interaction", headers=headers)[0]
            == 403
        )
        assert access_request(app, "POST", path, body, headers) == (
            202,
            retained.model_dump(mode="json"),
        )
        assert access_request(app, "POST", path, body, headers) == (
            202,
            retained.model_dump(mode="json"),
        )
        receipt_path = "/v1/business-capability-publications/action-tests/" + str(
            retained.id
        )
        assert access_request(app, "GET", receipt_path, headers=headers) == (
            200,
            succeeded.model_dump(mode="json"),
        )
        for changed in (
            {"comment": "changed input"},
            {"expected_revision": completed.revision},
        ):
            assert (
                access_request(app, "POST", path, {**body, **changed}, headers)[0]
                == 409
            )
        assert worker.dispatch(retained.command_id) == succeeded and engine.writes == 1
        assert tasks.commands.command(retained.command_id) == before_command

        # A current revocation is different from losing the current task's read owner.
        snapshot = scenario.access.policy_snapshot()
        revoked = tuple(
            replace(policy, id=uuid4())
            for policy in snapshot.policies
            if policy.domain is PermissionDomain.BUSINESS
            and policy.role_id == scenario.role_id
            and (policy.resource_type, policy.action) != ("human_task", "complete")
        )
        scenario.access.replace_role_policies(
            PermissionDomain.BUSINESS,
            scenario.role_id,
            revoked,
            expected_version=snapshot.version,
            actor_id=scenario.subject.id,
        )
        assert access_request(app, "POST", path, body, headers)[0] == 403
        assert access_request(app, "GET", receipt_path, headers=headers)[0] == 403
        assert (
            actions.repository.find(scenario.subject.id, body["idempotency_key"])
            == retained
        )
        assert human.runtime.receipt(retained.command_id) == succeeded
        assert human.tasks.task(task.id) == completed
        assert tasks.commands.command(retained.command_id) == before_command
        assert engine.writes == 1
        print(
            json.dumps(
                {
                    "status": "PASS_WITH_LIMITATIONS",
                    "transport": "inprocess_public_ASGI_not_TCP",
                    "database": "fresh_isolated_real_PostgreSQL",
                    "external_ports": "synthetic_IdP_Workflow",
                    "intent_id": str(retained.id),
                    "command_id": str(retained.command_id),
                    "task_id": str(task.id),
                    "original_revision": task.revision,
                    "completed_revision": completed.revision,
                    "workflow_effect_count": engine.writes,
                    "current_self_read": 403,
                    "original_key_recovery": 202,
                    "changed_body_or_revision": 409,
                    "revoked_replay_and_receipt": 403,
                },
                sort_keys=True,
            )
        )
