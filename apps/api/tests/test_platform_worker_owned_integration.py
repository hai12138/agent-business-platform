"""Actual platform worker on owned PG, plus independent real Flowable public-adapter evidence.

No existing DSN, provider, Keycloak or Gateway is used. Synthetic identity/availability and
the explicitly configured-model positive control are named test Ports, not product features.
"""

import json
import os
from collections.abc import Callable
from dataclasses import asdict
from typing import Any
from uuid import uuid4

import psycopg
import pytest
from batch_worker_fixtures import ControlledModel
from platform_worker_owned_fixtures import OwnedWorkerScenario, WorkerPair
from platform_worker_owned_fixtures import owned_platform_flowable as owned_platform_flowable
from platform_worker_owned_fixtures import owned_worker_scenario as owned_worker_scenario
from psycopg import sql
from tools.analyst_owned_postgres import USER
from tools.business_policy_owned_workflow import OwnedWorkflow

from agent_platform_api import platform_worker
from agent_platform_api.agent.model_policy import AgentTestModelBinding, AgentTestModelPolicies
from agent_platform_api.agent.routing_domain import AssistantResponse
from agent_platform_api.agent.runtime_worker import ConversationRuntimeWorker
from agent_platform_api.analyst.domain import AnalystError, AnalystTurn
from agent_platform_api.analyst.worker import AnalystGenerationWorker
from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("T21_OWNED_INTEGRATION") != "1",
        reason="T21 owned integration opt-in required",
    ),
]


def assert_rejected(worker: platform_worker.PlatformWorker, pair: WorkerPair) -> None:
    conversation, analyst = worker.run_once(10)
    assert conversation == () and analyst == ()
    assert [(item.id, item.status) for item in conversation.rejected] == [
        (pair.conversation.id, "rejected")
    ]
    assert [(item.id, item.status) for item in analyst.rejected] == [(pair.analyst.id, "rejected")]


def test_default_process_rejects_before_claim_and_retains_requests_after_pg_restart(
    owned_worker_scenario: OwnedWorkerScenario, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    scenario = owned_worker_scenario
    with scenario.environment(monkeypatch):
        app = platform_worker.create_worker_app()
        pair = scenario.seed(app)
        before = scenario.snapshot(app, pair)
        worker = platform_worker.build_worker(app)
        with pytest.raises(AnalystError, match="^analyst_model_not_configured$"):
            worker.analyst.run(pair.analyst.conversation_id, pair.analyst.id)
        for _ in range(2):
            assert_rejected(worker, pair)
            assert scenario.snapshot(app, pair) == before
        assert platform_worker.main(["--limit", "10"]) == 0
        assert capsys.readouterr().out == (
            "conversation succeeded=0 rejected=1\nanalyst succeeded=0 rejected=1\n"
        )
        assert scenario.snapshot(app, pair) == before
    scenario.pg.restart()
    with scenario.environment(monkeypatch):
        reopened = platform_worker.create_worker_app()
        assert_rejected(platform_worker.build_worker(reopened), pair)
        assert platform_worker.main(["--limit", "10"]) == 0
        assert capsys.readouterr().out == (
            "conversation succeeded=0 rejected=1\nanalyst succeeded=0 rejected=1\n"
        )
        assert scenario.snapshot(reopened, pair) == before


def test_trusted_test_composition_completes_both_real_loops_and_rechecks_human_authority(
    owned_worker_scenario: OwnedWorkerScenario, monkeypatch: pytest.MonkeyPatch,
) -> None:
    scenario = owned_worker_scenario
    with scenario.environment(monkeypatch):
        app = platform_worker.create_worker_app()
        pair = scenario.seed(app)
        worker = platform_worker.build_worker(app)
        model = ControlledModel()
        # Explicit trusted test composition only: build_worker has no product model-config input.
        worker.conversation.policies = AgentTestModelPolicies((
            AgentTestModelBinding(scenario.model_policy, "t21-positive-control", "1", model),
        ))
        worker.analyst = AnalystGenerationWorker(
            app.state.analyst_application.service, scenario.access.repository,
            scenario.access.directory, scenario.access.authorization, model, environment="TEST",
        )
        conversation, analyst = worker.run_once(10)
        assert len(conversation) == len(analyst) == 1
        response, completed = conversation[0], analyst[0]
        assert isinstance(response, AssistantResponse) and isinstance(completed, AnalystTurn)
        assert response.turn_id == pair.conversation.id and completed.id == pair.analyst.id
        assert conversation.rejected == analyst.rejected == ()
        assert model.calls == 2
        snapshot = scenario.snapshot(app, pair)
        assert snapshot[0].status == "questions" and snapshot[0].job is not None
        assert snapshot[6].status == "completed" and snapshot[9] is not None
        assert all(len(batch) == 0 and batch.rejected == () for batch in worker.run_once(10))
        assert model.calls == 2

        denied = scenario.seed(app)
        before = scenario.snapshot(app, denied)
        IdentityService(PostgresIdentityRepository(scenario.dsn)).set_platform_user_status(
            scenario.source.other.id, LifecycleStatus.DISABLED
        )
        assert_rejected(worker, denied)
        assert scenario.snapshot(app, denied) == before and model.calls == 2


def test_real_connection_failure_stops_main_before_the_analyst_loop(
    owned_worker_scenario: OwnedWorkerScenario, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    scenario = owned_worker_scenario
    with scenario.environment(monkeypatch):
        app = platform_worker.create_worker_app()
        pair = scenario.seed(app)
        before = scenario.snapshot(app, pair)
    calls = {"conversation": 0, "analyst": 0}
    conversation_loop = ConversationRuntimeWorker.run_once
    analyst_loop = AnalystGenerationWorker.run_once

    def conversation(self: Any, limit: int = 100) -> Any:
        calls["conversation"] += 1
        return conversation_loop(self, limit)

    def analyst(self: Any, limit: int = 100) -> Any:
        calls["analyst"] += 1
        return analyst_loop(self, limit)

    monkeypatch.setattr(ConversationRuntimeWorker, "run_once", conversation)
    monkeypatch.setattr(AnalystGenerationWorker, "run_once", analyst)
    scenario.pg.verify()
    # Only this verified owned platform DB rejects new connections. The already-open
    # control connection restores admission in finally, preserving owned-tool cleanup.
    with psycopg.connect(scenario.dsn, dbname="postgres", autocommit=True) as control:
        assert control.execute("SELECT current_database()").fetchone() == ("postgres",)
        control.execute(sql.SQL("ALTER DATABASE {} ALLOW_CONNECTIONS false").format(
            sql.Identifier(USER)
        ))
        try:
            with scenario.environment(monkeypatch):
                assert platform_worker.main(["--limit", "10"]) == 1
        finally:
            control.execute(sql.SQL("ALTER DATABASE {} ALLOW_CONNECTIONS true").format(
                sql.Identifier(USER)
            ))
    assert calls == {"conversation": 1, "analyst": 0}
    captured = capsys.readouterr()
    assert captured.out == "FAIL: platform worker unavailable; durable work retained\n"
    assert scenario.dsn not in captured.out + captured.err
    assert scenario.snapshot(app, pair) == before


def test_platform_process_preserves_pending_workflow_and_real_flowable_public_state(
    owned_worker_scenario: OwnedWorkerScenario, owned_platform_flowable: OwnedWorkflow,
    monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest,
    capsys: pytest.CaptureFixture[str],
) -> None:
    scenario, flowable = owned_worker_scenario, owned_platform_flowable
    request.node.user_properties.append(("t21_owned_workflow", json.dumps(asdict(flowable))))
    assert scenario.pg.container_id != flowable.database.container_id
    flowable.verify()
    adapter_factory: Callable[[], Any] = flowable.adapter
    engine = adapter_factory()
    assert engine.health(str(uuid4())).error is None
    with scenario.environment(monkeypatch):
        app = platform_worker.create_worker_app()
        pair = scenario.seed(app)
        before = scenario.snapshot(app, pair)
        runtime = app.state.runtime_service
        pending = runtime.deploy(
            scenario.source.version.business_id, scenario.source.version.id,
            actor_id=scenario.source.subject.id, key="t21-retained-workflow", trace_id=uuid4(),
        )
        artifact = runtime.repository.deployment(pending.target_id)
        pending_commands = runtime.repository.pending_commands()
        events = runtime.repository.outbox()
    # Seed the owned engine only through the genuine public adapter. The platform command
    # deliberately remains pending; the T21 process has no workflow-dispatch responsibility.
    deployed = engine.deploy(artifact.artifact, str(uuid4()))
    assert deployed.error is None and len(deployed.records) == 1
    definitions = engine.definitions(deployed.records[0].id, str(uuid4()))
    assert definitions.error is None and len(definitions.records) == 1
    started = engine.start(definitions.records[0].id, "t21-" + uuid4().hex, str(uuid4()))
    assert started.error is None and len(started.records) == 1
    instance_id = started.records[0].id
    instance = engine.instance(instance_id, str(uuid4()))
    tasks = engine.tasks(instance_id, str(uuid4()))
    assert instance.error is None and tasks.error is None and len(tasks.records) == 1

    with scenario.environment(monkeypatch):
        assert not hasattr(app.state, "workflow_runtime")
        assert platform_worker.main(["--limit", "10"]) == 0
        assert capsys.readouterr().out == (
            "conversation succeeded=0 rejected=1\nanalyst succeeded=0 rejected=1\n"
        )
        assert_rejected(platform_worker.build_worker(app), pair)
        assert scenario.snapshot(app, pair) == before
        assert runtime.repository.receipt(pending.id) == pending
        assert runtime.repository.pending_commands() == pending_commands
        assert runtime.repository.outbox() == events
    flowable.verify()
    observed_instance = engine.instance(instance_id, str(uuid4()))
    observed_tasks = engine.tasks(instance_id, str(uuid4()))
    assert observed_instance.error is None and observed_tasks.error is None
    assert observed_instance.records == instance.records
    assert observed_tasks.records == tasks.records
    assert engine.definitions(deployed.records[0].id, str(uuid4())).records == definitions.records
