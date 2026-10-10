"""Actual production factory, HTTP, PostgreSQL and worker; external IdP/engine are synthetic."""

import asyncio
from collections.abc import Callable
from dataclasses import replace
from threading import Event
from typing import Any, cast
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from publication_fixtures import PublicationScenario, publication_scenario
from test_access_http import _access_request, access_request, bearer
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_action_publication_evidence import evidence_database as evidence_database
from test_business_postgres import modeling_database as modeling_database
from test_runtime_postgres import runtime_database as runtime_database
from workflow_adapter import EngineResult
from workflow_lifecycle_fixtures import LifecycleEngine, access_factory, configuration

from agent_platform_api import main
from agent_platform_api.authorization.domain import PermissionDomain
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


async def until(predicate: Callable[[], bool]) -> None:
    async with asyncio.timeout(5):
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
def test_production_http_queue_task_and_verified_history_are_consumed_without_replay(
    evidence_database: str, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    dsn = evidence_database
    source = publication_scenario(dsn, environment="TEST", operations=("start", "task_action"))
    IdentityService(PostgresIdentityRepository(dsn)).bind_identity(
        platform_user_id=source.other.id, issuer="https://http.example.test", subject="admin"
    )
    access_factory(monkeypatch, dsn)
    engine = LifecycleEngine()
    engine.lose_start, engine.lose_complete = mode == "lost_start", mode == "lost_complete"
    config = replace(configuration(dsn, engine), poll_seconds=0.1)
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
            assert task.state == "assigned" and task.participants[0].user_id == source.subject.id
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
            await until(lambda: repo.receipt(UUID(intent["command_id"])).state == expected)
            if mode != "revoke":
                await until(lambda: repo.instance(instance_id).workflow_state == "completed")
        result = repo.instance(instance_id)
        assert result.business_status_id == initial_status  # Workflow end is not Business success.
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
                lambda: final.state.workflow_runtime.last_code != "workflow_dispatch_closed"
            )
        assert repo.events(instance_id) == before
        assert engine.deploys == engine.starts == 1
        assert engine.completes == (0 if mode == "revoke" else 1)
        outbox = repo.outbox()
        assert len({event.id for event in outbox}) == len(outbox)
        assert {event.id for event in before}.issubset({event.id for event in outbox})

    asyncio.run(execute())


@pytest.mark.parametrize("stored_environment", ["default", "PROD", "uninitialized"])
def test_persistent_installation_environment_is_checked_before_engine_health(
    evidence_database: str, monkeypatch: pytest.MonkeyPatch, stored_environment: str
) -> None:
    if stored_environment != "uninitialized":
        publication_scenario(evidence_database, environment=stored_environment)
    access_factory(monkeypatch, evidence_database)
    engine = LifecycleEngine()
    app = main.create_production_app(workflow_runtime=configuration(evidence_database, engine))

    async def run() -> None:
        with pytest.raises(ValueError, match="start_unavailable"):
            async with app.router.lifespan_context(app):
                pytest.fail("wrong persistent TEST trust")

    asyncio.run(run())
    assert engine.health_calls == engine.deploys == 0
    assert not app.state.workflow_runtime.active


def test_tick_rejects_ambient_enqueue_transaction(
    evidence_database: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = publication_scenario(evidence_database, environment="TEST")
    access_factory(monkeypatch, evidence_database)
    engine = LifecycleEngine()
    app = main.create_production_app(workflow_runtime=configuration(evidence_database, engine))
    runtime = app.state.workflow_runtime
    runtime.active = True
    with source.access.transaction(), pytest.raises(RuntimeError, match="dispatch"):
        runtime.tick()
    assert engine.health_calls == engine.deploys == engine.starts == 0
    assert runtime._tick_lock.acquire(False)
    runtime._tick_lock.release()


def test_background_dispatch_keeps_security_latch_until_engine_effect_commits(
    evidence_database: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = publication_scenario(evidence_database, environment="TEST")
    access_factory(monkeypatch, evidence_database)
    engine, entered, release, revoking = LifecycleEngine(), Event(), Event(), Event()
    original = engine.deploy

    def blocked(xml: str, trace_id: str) -> EngineResult:
        entered.set()
        assert release.wait(3)
        return original(xml, trace_id)

    monkeypatch.setattr(engine, "deploy", blocked)
    app = main.create_production_app(workflow_runtime=configuration(evidence_database, engine))
    queued = deployed_request(app, source)
    snapshot = source.access.policy_snapshot()
    role = next(p.role_id for p in snapshot.policies if p.resource_type == "workflow_deployment")

    def revoke() -> None:
        revoking.set()
        source.access.replace_role_policies(
            PermissionDomain.PLATFORM,
            role,
            (),
            expected_version=snapshot.version,
            actor_id=source.subject.id,
        )

    async def run() -> None:
        async with app.router.lifespan_context(app):
            assert await asyncio.to_thread(entered.wait, 2)
            pending = asyncio.create_task(asyncio.to_thread(revoke))
            try:
                assert await asyncio.to_thread(revoking.wait, 2)
                await asyncio.sleep(0.05)
                assert not pending.done()  # Revocation cannot overtake the admitted effect.
            finally:
                release.set()
            await asyncio.wait_for(pending, 2)
            await until(
                lambda: (
                    app.state.runtime_service.repository.receipt(UUID(queued["id"])).state
                    == "succeeded"
                )
            )
        denied, _ = await _access_request(
            app,
            "POST",
            "/v1/workflow-deployments",
            {
                "business_id": str(source.version.business_id),
                "version_id": str(source.version.id),
                "environment": "TEST",
                "idempotency_key": "after-revoke",
            },
            bearer("reader-token"),
        )
        assert denied == 403
        assert engine.deploys == 1

    asyncio.run(run())
