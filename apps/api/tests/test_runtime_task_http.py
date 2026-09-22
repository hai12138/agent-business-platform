from uuid import UUID, uuid4

import pytest
from runtime_fixtures import freeze_human_workflow
from runtime_http_fixtures import runtime_request as access_request
from test_access_http import SecuredHttp, bearer
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.role_repository import PostgresBusinessRoleRepository
from agent_platform_api.persistence.runtime_people import PostgresRuntimePeople
from agent_platform_api.persistence.runtime_repository import PostgresRuntimeRepository
from agent_platform_api.persistence.task_command_repository import PostgresTaskCommandRepository
from agent_platform_api.persistence.task_repository import PostgresTaskRepository
from agent_platform_api.role.service import BusinessRoleService
from agent_platform_api.runtime.authorization import RuntimeAuthorization
from agent_platform_api.runtime.domain import BusinessStart
from agent_platform_api.runtime.service import RuntimeService
from agent_platform_api.runtime.task_action_service import TaskActionService
from agent_platform_api.runtime.task_service import HumanTaskService
from agent_platform_api.runtime.tasks import TaskObservation

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_task_http_enqueues_only_confirmed_current_actor_and_exposes_no_hidden_engine_write(
    secured: SecuredHttp, runtime_database: str
) -> None:
    version, role_id = freeze_human_workflow(runtime_database, secured.admin_id, secured.reader_id)
    versions, runtime = (
        PostgresBusinessRepository(runtime_database),
        PostgresRuntimeRepository(runtime_database),
    )
    service = RuntimeService(runtime, versions)
    deploy = service.deploy(
        version.business_id, version.id, actor_id=secured.admin_id, key="deploy", trace_id=uuid4()
    )
    runtime.advance(
        runtime.advance(deploy, "dispatching"),
        "succeeded",
        deployment_id="deployment",
        definition_id="definition",
    )
    start = service.start(
        BusinessStart(deployment_id=deploy.target_id, source="api", idempotency_key="start"),
        actor_id=secured.admin_id,
        trace_id=uuid4(),
    )
    runtime.advance(
        runtime.advance(start, "dispatching"), "succeeded", process_instance_id="process"
    )
    roles = BusinessRoleService(PostgresBusinessRoleRepository(runtime_database))
    roles.assign_user(role_id, secured.reader_id)
    secured.store.replace_role_policies(
        PermissionDomain.BUSINESS,
        role_id,
        tuple(
            PermissionPolicy(
                uuid4(),
                role_id,
                PermissionDomain.BUSINESS,
                action,
                "human_task",
                DecisionEffect.ALLOW,
                environment="TEST",
                business_id=version.business_id,
                business_version_id=version.id,
            )
            for action in ("read", "complete")
        ),
        expected_version=secured.store.policy_state()[0],
        actor_id=secured.admin_id,
    )
    human = HumanTaskService(
        PostgresTaskRepository(runtime_database),
        runtime,
        versions,
        PostgresRuntimePeople(runtime_database),
        RuntimeAuthorization(secured.store, secured.access.directory, secured.access.authorization),
    )
    secured.app.state.runtime_service = service
    secured.app.state.task_action_service = TaskActionService(
        human, PostgresTaskCommandRepository(runtime_database)
    )
    task = human.observe(
        start.target_id,
        TaskObservation(
            engine_task_id="real-boundary-fixture",
            process_instance_id="process",
            definition_id="definition",
            node_id="review",
        ),
        trace_id=uuid4(),
    )
    assert task.state == "assigned"
    from dataclasses import replace

    from agent_platform_api.persistence.runtime_diagnostics import PostgresRuntimeDiagnostics

    secured.app.state.runtime_diagnostics = PostgresRuntimeDiagnostics(runtime_database)
    assert (
        access_request(
            secured.app,
            "GET",
            f"/v1/business-instances/{task.instance_id}/timeline",
            headers=bearer("reader-token"),
        )[0]
        == 403
    )
    task_policies = tuple(
        replace(p, id=uuid4())
        for p in secured.store.policy_snapshot().policies
        if p.role_id == role_id
    )
    secured.store.replace_role_policies(
        PermissionDomain.BUSINESS,
        role_id,
        (
            *task_policies,
            PermissionPolicy(
                uuid4(),
                role_id,
                PermissionDomain.BUSINESS,
                "read",
                "business_resource",
                DecisionEffect.ALLOW,
                environment="TEST",
                business_id=version.business_id,
                business_version_id=version.id,
            ),
        ),
        expected_version=secured.store.policy_state()[0],
        actor_id=secured.admin_id,
    )
    status, instances = access_request(
        secured.app, "GET", "/v1/business-instances", headers=bearer("reader-token")
    )
    assert (
        status == 200
        and isinstance(instances, dict)
        and instances["items"][0]["id"] == str(task.instance_id)
    )
    status, detail = access_request(
        secured.app,
        "GET",
        f"/v1/business-instances/{task.instance_id}/detail",
        headers=bearer("reader-token"),
    )
    assert (
        status == 200
        and isinstance(detail, dict)
        and detail["summary"]["version_id"] == str(version.id)
    )
    status, timeline = access_request(
        secured.app,
        "GET",
        f"/v1/business-instances/{task.instance_id}/timeline",
        headers=bearer("reader-token"),
    )
    assert status == 200 and isinstance(timeline, dict)
    assert any(event["event_type"] == "task.created" for event in timeline["events"])
    assert timeline["diagnostics"] == []
    status, work = access_request(
        secured.app, "GET", "/v1/human-tasks", headers=bearer("reader-token")
    )
    assert status == 200 and isinstance(work, dict) and work["items"][0]["id"] == str(task.id)
    status, scoped_work = access_request(
        secured.app,
        "GET",
        f"/v1/human-tasks?business_id={version.business_id}",
        headers=bearer("reader-token"),
    )
    assert status == 200 and scoped_work == work
    status, interaction = access_request(
        secured.app, "GET", f"/v1/human-tasks/{task.id}/interaction", headers=bearer("reader-token")
    )
    assert status == 200 and isinstance(interaction, dict)
    assert interaction["summary"]["version_id"] == str(version.id)
    assert interaction["actions"][0]["enabled"] is True
    assert (
        access_request(
            secured.app,
            "GET",
            f"/v1/human-tasks/{task.id}/interaction",
            headers=bearer("admin-token"),
        )[0]
        == 403
    )
    url = f"/v1/human-tasks/{task.id}/actions"
    body = {
        "action": "complete",
        "expected_revision": 1,
        "idempotency_key": "http-complete",
        "confirmed": True,
    }
    assert access_request(secured.app, "POST", url, body)[0] == 401
    assert access_request(secured.app, "POST", url, body, bearer("admin-token"))[0] == 403
    assert (
        access_request(
            secured.app, "POST", url, {**body, "confirmed": False}, bearer("reader-token")
        )[0]
        == 422
    )
    from concurrent.futures import ThreadPoolExecutor

    def competing(key: str) -> tuple[int, object]:
        return access_request(
            secured.app, "POST", url, {**body, "idempotency_key": key}, bearer("reader-token")
        )

    with ThreadPoolExecutor(max_workers=2) as workers:
        outcomes = list(workers.map(competing, ("concurrent-a", "concurrent-b")))
    assert sorted(outcome[0] for outcome in outcomes) == [202, 409]
    status, receipt = next(outcome for outcome in outcomes if outcome[0] == 202)
    assert status == 202 and isinstance(receipt, dict), receipt
    body["idempotency_key"] = receipt["key"]
    assert (
        len([e for e in runtime.events(start.target_id) if e.event_type == "task.action_requested"])
        == 1
    )
    assert receipt["state"] == "pending" and receipt["kind"] == "task"
    assert human.tasks.task(task.id).state == "assigned"
    assert access_request(secured.app, "POST", url, body, bearer("reader-token")) == (202, receipt)
    assert access_request(
        secured.app, "GET", "/v1/runtime-commands/" + receipt["id"], headers=bearer("reader-token")
    ) == (200, receipt)
    assert (
        access_request(
            secured.app,
            "GET",
            "/v1/runtime-commands/" + receipt["id"],
            headers=bearer("admin-token"),
        )[0]
        == 403
    )
    assert (
        access_request(
            secured.app, "POST", url, {**body, "idempotency_key": "stale"}, bearer("reader-token")
        )[0]
        == 409
    )
    status, view = access_request(
        secured.app, "GET", f"/v1/human-tasks/{task.id}", headers=bearer("reader-token")
    )
    assert status == 200 and isinstance(view, dict) and view["id"] == str(task.id)
    assert view["revision"] == 2 and view["pending_command_id"] == receipt["id"]
    secured.store.replace_role_policies(
        PermissionDomain.BUSINESS,
        role_id,
        (),
        expected_version=secured.store.policy_state()[0],
        actor_id=secured.admin_id,
    )
    assert access_request(secured.app, "POST", url, body, bearer("reader-token"))[0] == 403
    assert (
        access_request(
            secured.app, "GET", f"/v1/human-tasks/{task.id}", headers=bearer("reader-token")
        )[0]
        == 403
    )
    assert runtime.receipt(UUID(receipt["id"])).state == "pending"
    assert url.replace(str(task.id), "{task_id}") in secured.app.openapi()["paths"]
