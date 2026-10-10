"""Isolated smoke entry only: real REST, PG and production lifespan; synthetic IdP.

No engine/platform mutation is fabricated. Response loss is injected only after an
actual successful REST write. Reconciliation uses the unchanged public read methods.
"""

import asyncio
import os
import re
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any, cast
from uuid import UUID, uuid4

import pytest
from agent_platform_api import main
from agent_platform_api.authorization.domain import PermissionDomain
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.identity_repository import (
    PostgresIdentityRepository,
)
from agent_platform_api.runtime.local_runtime import WorkflowRuntimeConfiguration
from fastapi import FastAPI
from publication_fixtures import PublicationScenario, publication_scenario
from test_access_http import _access_request, access_request, bearer
from test_access_postgres import DSN
from test_access_postgres import (
    database as database,  # noqa: PLC0414 -- pytest fixture re-export
)
from test_action_publication_evidence import (
    evidence_database as evidence_database,  # noqa: PLC0414 -- pytest fixture re-export
)
from test_business_postgres import (
    modeling_database as modeling_database,  # noqa: PLC0414 -- pytest fixture re-export
)
from test_runtime_postgres import (
    runtime_database as runtime_database,  # noqa: PLC0414 -- pytest fixture re-export
)
from workflow_adapter import EngineError, EngineResult, WorkflowEngineAdapter
from workflow_lifecycle_fixtures import access_factory

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        DSN is None or not os.environ.get("S3_LIFECYCLE_GATE"),
        reason="explicit isolated production lifecycle smoke required",
    ),
]


class ObservedRealEngine(WorkflowEngineAdapter):
    def __init__(self) -> None:
        project = os.environ["S3_LIFECYCLE_GATE"]
        assert re.fullmatch(r"wf-gate-[a-f0-9]{12}", project)
        assert project == os.environ["S3_GATE_PROJECT"]
        assert (
            os.environ["S3_FLOWABLE_URL"]
            == "http://127.0.0.1:18090/flowable-rest/service"
        )
        owned = (
            Path(__file__).resolve().parents[2] / ".local" / "workflow-gate" / project
        )
        assert Path(os.environ["S3_GATE_ENVFILE"]).resolve() == owned / "compose.env"
        super().__init__(
            os.environ["S3_FLOWABLE_URL"],
            os.environ["S3_FLOWABLE_USER"],
            os.environ["S3_FLOWABLE_PASSWORD"],
        )
        self.health_calls = self.deploys = self.starts = self.completes = 0
        self.lose_start = self.lose_complete = False

    def health(self, trace_id: str) -> EngineResult:
        self.health_calls += 1
        return super().health(trace_id)

    def deploy(self, xml: str, trace_id: str) -> EngineResult:
        self.deploys += 1
        return super().deploy(xml, trace_id)

    def start(
        self, definition_id: str, business_key: str, trace_id: str
    ) -> EngineResult:
        self.starts += 1
        actual = super().start(definition_id, business_key, trace_id)
        assert actual.error is None
        if self.lose_start:
            return EngineResult(trace_id, error=EngineError("engine_timeout", True))
        return actual

    def complete_task(
        self, task_id: str, outcome: str, marker: str, command_id: str, trace_id: str
    ) -> EngineResult:
        self.completes += 1
        actual = super().complete_task(task_id, outcome, marker, command_id, trace_id)
        assert actual.error is None
        if self.lose_complete:
            return EngineResult(trace_id, error=EngineError("engine_timeout", True))
        return actual


async def until(predicate: Callable[[], bool]) -> None:
    async with asyncio.timeout(30):
        while not await asyncio.to_thread(predicate):
            await asyncio.sleep(0.01)


def deployed_request(app: FastAPI, source: PublicationScenario) -> dict[str, Any]:
    status, body = access_request(
        app,
        "POST",
        "/v1/workflow-deployments",
        {
            "business_id": str(source.version.business_id),
            "version_id": str(source.version.id),
            "environment": "TEST",
            "idempotency_key": "lifecycle-deploy",
        },
        bearer("reader-token"),
    )
    assert status == 202, body
    body = cast(dict[str, Any], body)
    assert body["state"] == "pending"
    return body


@pytest.mark.parametrize("mode", ["success", "lost_start", "lost_complete", "revoke"])
def test_real_production_lifespan_task_history_and_unknown_recovery(
    evidence_database: str, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    dsn = evidence_database
    source = publication_scenario(
        dsn, environment="TEST", operations=("start", "task_action")
    )
    IdentityService(PostgresIdentityRepository(dsn)).bind_identity(
        platform_user_id=source.other.id,
        issuer="https://http.example.test",
        subject="admin",
    )
    access_factory(monkeypatch, dsn)
    engine = ObservedRealEngine()
    engine.lose_start, engine.lose_complete = (
        mode == "lost_start",
        mode == "lost_complete",
    )
    config = WorkflowRuntimeConfiguration(
        dsn, engine, engine, engine, engine, engine, poll_seconds=0.1
    )
    app = main.create_production_app(workflow_runtime=config)
    queued = deployed_request(app, source)
    assert engine.health_calls == engine.deploys == 0
    runtime = app.state.workflow_runtime
    repo = runtime.repository
    initial_status = next(s.id for s in source.version.blueprint.statuses if s.initial)

    async def execute() -> None:
        async with app.router.lifespan_context(app):
            await until(lambda: repo.receipt(UUID(queued["id"])).state == "succeeded")
            status, started = await _access_request(
                app,
                "POST",
                "/v1/business-instances",
                {
                    "deployment_id": queued["target_id"],
                    "source": "api",
                    "idempotency_key": "start",
                    "fields": {},
                },
                bearer("admin-token"),
            )
            assert status == 202, started
            started = cast(dict[str, Any], started)
            instance_id = UUID(started["target_id"])
            await until(lambda: repo.receipt(UUID(started["id"])).state == "succeeded")
            human = app.state.task_action_service.human
            await until(lambda: bool(human.tasks.list_tasks(instance_id=instance_id)))
            task = human.tasks.list_tasks(instance_id=instance_id)[0]
            assert (
                task.state == "assigned"
                and task.participants[0].user_id == source.subject.id
            )
            # Stop selecting new items, then finish this lifespan before enqueueing/revoking.
            runtime.stopping.set()
        candidate = source.companions[0]
        status, intent = await _access_request(
            app,
            "POST",
            f"/v1/business-capability-publications/candidates/{candidate.id}/action-tests",
            {
                "kind": "task_action",
                "task_id": str(task.id),
                "action": "complete",
                "expected_revision": task.revision,
                "confirmed": True,
                "idempotency_key": "complete",
                "fields": {},
            },
            bearer("reader-token"),
        )
        assert status == 202, intent
        intent = cast(dict[str, Any], intent)
        if mode == "revoke":
            snapshot = source.access.policy_snapshot()
            source.access.replace_role_policies(
                PermissionDomain.BUSINESS,
                source.role_id,
                tuple(
                    replace(p, id=uuid4())
                    for p in snapshot.policies
                    if p.role_id == source.role_id and p.action != "complete"
                ),
                expected_version=snapshot.version,
                actor_id=source.subject.id,
            )
        assert engine.completes == 0
        # New production graph, same durable pending/unknown facts. No hand-written repo.advance.
        restarted = main.create_production_app(workflow_runtime=config)
        async with restarted.router.lifespan_context(restarted):
            expected = "failed" if mode == "revoke" else "succeeded"
            await until(
                lambda: repo.receipt(UUID(intent["command_id"])).state == expected
            )
            if mode != "revoke":
                await until(
                    lambda: repo.instance(instance_id).workflow_state == "completed"
                )
        result = repo.instance(instance_id)
        assert (
            result.business_status_id == initial_status
        )  # Workflow end is not Business success.
        assert engine.deploys == engine.starts == 1
        assert engine.completes == (0 if mode == "revoke" else 1)
        if mode == "revoke":
            assert result.workflow_state == "running"
            assert human.tasks.task(task.id).state == "assigned"
        else:
            assert human.tasks.task(task.id).state == "completed"
        before = repo.events(instance_id)
        final = main.create_production_app(workflow_runtime=config)
        async with final.router.lifespan_context(final):
            await until(
                lambda: (
                    final.state.workflow_runtime.last_code != "workflow_dispatch_closed"
                )
            )
        assert repo.events(instance_id) == before
        deployment = repo.deployment(UUID(queued["target_id"]))
        assert deployment.definition_id is not None
        records = engine.find_instances(
            deployment.definition_id, str(instance_id), str(uuid4())
        )
        assert records.error is None and len(records.records) == 1
        assert records.records[0].id == result.process_instance_id
        if mode != "revoke":
            history = engine.read_task(task.engine_task_id, str(uuid4()), history=True)
            assert history.error is None and len(history.records) == 1
            assert history.records[0].ended is True
            assert result.process_instance_id is not None
            marker = engine.completion_marker(
                result.process_instance_id,
                "platform_command_" + task.id.hex,
                str(uuid4()),
            )
            assert marker.error is None and len(marker.records) == 1
            assert marker.records[0].command_id == intent["command_id"]
        assert engine.deploys == engine.starts == 1
        assert engine.completes == (0 if mode == "revoke" else 1)
        outbox = repo.outbox()
        assert len({event.id for event in outbox}) == len(outbox)
        assert {event.id for event in before}.issubset({event.id for event in outbox})

    asyncio.run(execute())
