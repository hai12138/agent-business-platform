from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from typing import Any
from uuid import UUID, uuid4

import pytest
from runtime_aggregation_fixtures import AggregationScenario, aggregation_scenario
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_runtime_postgres import runtime_database as runtime_database
from test_runtime_task_effects import TaskEngine

from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import TaskActionName
from agent_platform_api.organization.domain import OrganizationStatus
from agent_platform_api.organization.service import OrganizationService
from agent_platform_api.persistence.organization_repository import PostgresOrganizationRepository
from agent_platform_api.runtime.domain import (
    BusinessStart,
    CommandReceipt,
    FieldValue,
    RuntimeConflict,
)
from agent_platform_api.runtime.task_dispatch import TaskDispatcher
from agent_platform_api.runtime.tasks import HumanTask, TaskObservation

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def observe_synthetic_engine(
    scenario: AggregationScenario,
    *,
    fields: dict[str, FieldValue] | None = None,
) -> HumanTask:
    runtime = scenario.actions.human.runtime
    version = scenario.version
    deploy = scenario.runtime.deploy(
        version.business_id,
        version.id,
        actor_id=scenario.applicant,
        key="deploy",
        trace_id=uuid4(),
    )
    runtime.advance(
        runtime.advance(deploy, "dispatching"),
        "succeeded",
        deployment_id="deployment",
        definition_id="definition",
    )
    start = scenario.runtime.start(
        BusinessStart(
            deployment_id=deploy.target_id,
            source="api",
            idempotency_key="start",
            fields=fields or {},
        ),
        actor_id=scenario.applicant,
        trace_id=uuid4(),
    )
    runtime.advance(
        runtime.advance(start, "dispatching"), "succeeded", process_instance_id="process"
    )
    return scenario.actions.human.observe(
        start.target_id,
        TaskObservation(
            engine_task_id="task",
            process_instance_id="process",
            definition_id="definition",
            node_id="review",
        ),
        trace_id=uuid4(),
    )


@pytest.mark.parametrize("mode", ["multi_person", "any_one"])
@pytest.mark.parametrize("placement", [None, "before", "after", "parallel"])
def test_required_work_survives_restart_and_advances_once(
    runtime_database: str,
    mode: str,
    placement: str | None,
) -> None:
    scenario = aggregation_scenario(runtime_database, mode, placement)
    task = observe_synthetic_engine(scenario)
    first, second, added = scenario.humans
    assert task.state == "assigned" and len(task.participants) == 2
    from agent_platform_api.persistence.task_repository import PostgresTaskRepository

    repository = PostgresTaskRepository(runtime_database)
    business_id = scenario.actions.human.runtime.instance(task.instance_id).business_id
    assert task.id in {t.id for t in repository.list_tasks(business_id=business_id, open_only=True)}
    engine = TaskEngine()
    worker = TaskDispatcher(scenario.actions, engine)

    def act(
        actor: UUID,
        action: TaskActionName = "complete",
        target: UUID | None = None,
    ) -> HumanTask:
        receipt = scenario.submit(task.id, actor, action, target)
        assert worker.dispatch(receipt.id).state == "succeeded"
        assert worker.dispatch(receipt.id).state == "succeeded"
        return scenario.actions.human.tasks.task(task.id)

    if placement:
        before = act(first, "add_participant", added)
        assert len(before.participants) == 3 and engine.writes == 0
        if placement in ("before", "after"):
            blocked = first if placement == "before" else added
            with pytest.raises(RuntimeConflict):
                scenario.submit(task.id, blocked)
        if placement == "before":
            act(added)
    intermediate = act(first)
    completed_first = next(p for p in intermediate.participants if p.user_id == first)
    assert completed_first.state == "completed"
    if mode == "multi_person":
        assert engine.writes == 0 and intermediate.state == "in_progress"
        intermediate = act(second)
    else:
        assert next(p for p in intermediate.participants if p.user_id == second).state == "closed"
        with pytest.raises((AccessDeniedError, RuntimeConflict)):
            scenario.submit(task.id, second)
    if placement in ("after", "parallel"):
        assert intermediate.state == "in_progress" and engine.writes == 0
        intermediate = act(added)
    assert intermediate.state == "completed" and engine.writes == 1
    assert next(p for p in intermediate.participants if p.user_id == first) == completed_first
    assert repository.task(task.id) == intermediate
    # finished work stays in the full listing but not in the open-only one the router asks for
    assert task.id in {t.id for t in repository.list_tasks(business_id=business_id)}
    assert task.id not in {
        t.id for t in repository.list_tasks(business_id=business_id, open_only=True)
    }
    runtime = scenario.actions.human.runtime
    assert (
        runtime.instance(task.instance_id).business_status_id
        == scenario.version.blueprint.statuses[0].id
    )
    events = runtime.events(task.instance_id)
    assert sum(e.event_type == "task.completed" for e in events) == 1
    assert {e.id for e in events} <= {e.id for e in runtime.outbox()}


@pytest.mark.parametrize("recovery", [False, True])
def test_local_progress_must_not_ignore_unresolved_engine_delegation(
    runtime_database: str,
    recovery: bool,
) -> None:
    scenario = aggregation_scenario(runtime_database, "multi_person")
    task = observe_synthetic_engine(scenario)
    receipt = scenario.submit(task.id, scenario.humans[0])
    engine = TaskEngine()
    engine.record = replace(engine.record, delegation_state="pending", owner="unexpected-owner")
    worker = TaskDispatcher(scenario.actions, engine)
    if recovery:
        scenario.actions.commands.advance(receipt, "dispatching")
        result = worker.reconcile(receipt.id)
        assert result.state != "succeeded"
    else:
        result = worker.dispatch(receipt.id)
        assert result.state == "failed" and result.error_code == "engine_delegation_pending"
    assert engine.writes == 0
    assert scenario.actions.human.tasks.task(task.id).participants == task.participants


def test_concurrent_opposite_results_reserve_only_one_round(runtime_database: str) -> None:
    scenario = aggregation_scenario(runtime_database, "any_one")
    task = observe_synthetic_engine(scenario)

    def submit(index: int) -> CommandReceipt | None:
        try:
            return scenario.submit(
                task.id,
                scenario.humans[index],
                "complete" if index == 0 else "reject",
                revision=task.revision,
            )
        except RuntimeConflict:
            return None

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(submit, (0, 1)))
    accepted = [result for result in results if result is not None]
    assert len(accepted) == 1
    engine = TaskEngine()
    worker = TaskDispatcher(scenario.actions, engine)
    assert worker.dispatch(accepted[0].id).state == "succeeded"
    assert engine.writes == 1
    finished = scenario.actions.human.tasks.task(task.id)
    assert finished.state == "completed"
    assert sorted(p.state for p in finished.participants) == ["closed", "completed"]


@pytest.mark.parametrize("operation", ["claim", "transfer", "delegate", "add_participant"])
@pytest.mark.parametrize("already_queued", [False, True])
def test_current_scope_revocation_applies_to_existing_work(
    runtime_database: str,
    operation: TaskActionName,
    already_queued: bool,
) -> None:
    organization = OrganizationService(PostgresOrganizationRepository(runtime_database))
    company = organization.create_organization(name="Synthetic", code="synthetic")
    unit = organization.create_organization_unit(
        organization_id=company.id,
        parent_id=None,
        name="Reviewers",
        code="reviewers",
        sort_order=0,
    )

    def configure(data: dict[str, Any], role: UUID) -> None:
        node = data["runtime_definition"]["human_tasks"][0]
        scope = {"role_ids": [str(role)], "organization_unit_ids": [str(unit.id)]}
        if operation == "claim":
            node["assignment"] = {"mode": "pool", "user_ids": [], "scope": scope}
            node["actions"].append({"action": "claim", "actor": "candidate"})
        else:
            node["actions"].append(
                {
                    "action": operation,
                    "actor": "assignee",
                    "target_scope": scope,
                    **({"placement": "parallel"} if operation == "add_participant" else {}),
                }
            )
        if operation == "delegate":
            for action in node["actions"]:
                if action["action"] in ("complete", "reject"):
                    action["additional_actors"].append("delegate")

    scenario = aggregation_scenario(runtime_database, "designated", configure_extra=configure)
    for human in scenario.humans:
        organization.add_membership(
            platform_user_id=human,
            organization_unit_id=unit.id,
            membership_type="member",
            is_primary=False,
        )
    task = observe_synthetic_engine(scenario)
    first, target, _ = scenario.humans
    receipt = scenario.submit(task.id, first, operation, None if operation == "claim" else target)
    engine = TaskEngine()
    worker = TaskDispatcher(scenario.actions, engine)
    assert worker.dispatch(receipt.id).state == "succeeded"
    actor = first if operation == "claim" else target
    before = scenario.actions.human.tasks.task(task.id)
    pending = scenario.submit(task.id, actor) if already_queued else None
    organization.set_organization_unit_status(unit.id, OrganizationStatus.DISABLED)
    writes = engine.writes
    if pending:
        failed = worker.dispatch(pending.id)
        assert failed.state == "failed" and failed.error_code == "current_action_denied"
    else:
        with pytest.raises(AccessDeniedError):
            scenario.submit(task.id, actor)
    assert engine.writes == writes
    assert scenario.actions.human.tasks.task(task.id).participants == before.participants
