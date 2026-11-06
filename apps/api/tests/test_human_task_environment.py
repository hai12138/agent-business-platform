"""Real authorization/services; memory persistence and engine, never live PROD."""

from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from fake_platform_transaction import fake_platform_transaction
from test_runtime_blueprint_contract import runtime_blueprint_payload
from test_runtime_task_effects import Record, Result, TaskEngine
from test_workflow_environment_binding import graph

from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.repository import PolicySnapshot
from agent_platform_api.business.domain import Blueprint
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.runtime.domain import BusinessStart, RuntimeConflict
from agent_platform_api.runtime.queries import RuntimeQueries
from agent_platform_api.runtime.task_action_service import TaskActionService
from agent_platform_api.runtime.task_dispatch import TaskDispatcher
from agent_platform_api.runtime.task_observer import TaskObserver
from agent_platform_api.runtime.task_service import HumanTaskService
from agent_platform_api.runtime.tasks import TaskActionRequest, TaskObservation


class TaskStore:
    def __init__(self, runtime: Any) -> None:
        self.runtime = runtime
        self.tasks: dict[Any, Any] = {}
        self.commands: dict[Any, Any] = {}

    def transaction(self) -> Any:
        return fake_platform_transaction()

    def task(self, identifier: Any) -> Any:
        return self.tasks[identifier]

    def command(self, identifier: Any) -> Any:
        return self.commands[identifier]

    def find_engine_task(self, identifier: str) -> Any:
        return next((t for t in self.tasks.values() if t.engine_task_id == identifier), None)

    def store_task(self, task: Any, **_: Any) -> None:
        self.tasks[task.id] = task

    def list_tasks(self, **_: Any) -> tuple[Any, ...]:
        return tuple(self.tasks.values())

    def participant_origin(self, *_: Any) -> None:
        return None

    def reserve(self, receipt: Any, command: Any) -> None:
        self.commands[receipt.id] = command
        self.runtime.commands[receipt.id] = receipt
        self.tasks[receipt.target_id] = command.before.model_copy(
            update={
                "revision": command.before.revision + 1,
                "pending_command_id": receipt.id,
            }
        )

    def advance(self, receipt: Any, state: str, **fields: Any) -> Any:
        result = self.runtime.advance(receipt, state, **fields)
        if state == "succeeded":
            command = self.commands[receipt.id]
            self.tasks[receipt.target_id] = command.after.model_copy(
                update={
                    "revision": command.before.revision + 2,
                    "pending_command_id": None,
                }
            )
        return result


class CountingEngine(TaskEngine):
    def __init__(self) -> None:
        self.reads = self.writes = 0
        self.record = Record()
        self.lose_response = False

    def read_task(self, *args: Any, **kwargs: Any) -> Any:
        self.reads += 1
        return super().read_task(*args, **kwargs)

    def completion_marker(self, instance_id: str, marker: str, trace_id: str) -> Any:
        self.reads += 1
        return Result((replace(self.record, instance_id=instance_id),))

    def tasks(self, *_: Any, **__: Any) -> Any:
        self.reads += 1
        return SimpleNamespace(error=None, total=1, records=(self.record,))


def task_graph(environment: Any = "TEST") -> Any:
    g = graph(environment)
    role = g.policies[1].role_id
    need = uuid4()
    data = runtime_blueprint_payload()
    node = data["runtime_definition"]["human_tasks"][0]
    node["assignment"]["user_ids"] = [str(g.subject.id)]
    node["forbid_self_approval"] = False
    data["requirements"] = [
        {
            "id": str(need),
            "kind": "business_role",
            "description": "Handler",
            "source_node_id": "review",
            "confirmed": True,
        }
    ]
    data["bindings"] = [
        {
            "requirement_id": str(need),
            "confirmed_by": str(g.subject.id),
            "confirmed_at": datetime.now(UTC).isoformat(),
            "reference": {"resource_id": str(role), "version": "1"},
        }
    ]
    g.store.frozen = g.store.frozen.model_copy(update={"blueprint": Blueprint.model_validate(data)})
    g.store.frozen = g.store.frozen.model_copy(
        update={"integrity_hash": snapshot_hash(g.store.frozen.model_dump(mode="json"))}
    )
    deployment = g.store.deployment(g.command.target_id)
    g.store.deployments[deployment.id] = deployment.model_copy(
        update={"snapshot_hash": g.store.frozen.integrity_hash}
    )
    g.dispatcher.dispatch(g.command.id)
    start = g.service.start(
        BusinessStart(
            deployment_id=deployment.id,
            source="api",
            idempotency_key="start",
        ),
        actor_id=g.subject.id,
        trace_id=uuid4(),
    )
    g.dispatcher.dispatch(start.id)
    g.instance = g.store.instance(start.target_id)
    g.store.has_pending_instance_command = lambda _: False
    g.store.list_instances = lambda **_: tuple(g.store.instances.values())
    g.store.list_deployments = lambda **_: tuple(g.store.deployments.values())
    g.policies += tuple(
        PermissionPolicy(
            uuid4(),
            role,
            PermissionDomain.BUSINESS,
            action,
            resource,
            DecisionEffect.ALLOW,
            environment=environment,
            business_id=g.instance.business_id,
            business_version_id=g.instance.version_id,
        )
        for resource, action in [
            ("human_task", "complete"),
            ("human_task", "read"),
            ("business_resource", "read"),
        ]
    )
    g.access.policy_snapshot = lambda: PolicySnapshot(2, g.policies, True)
    people: Any = SimpleNamespace(
        principals=lambda _: (g.authority.directory.principal(g.subject),)
    )
    g.tasks = TaskStore(g.store)
    g.human = HumanTaskService(
        g.tasks, g.store, g.store, people, g.authority, environment=environment
    )
    g.actions = TaskActionService(g.human, g.tasks)
    g.engine = CountingEngine()
    g.engine.record = replace(
        g.engine.record,
        instance_id=g.instance.process_instance_id,
        definition_id=g.instance.definition_id,
    )
    g.observation = TaskObservation(
        engine_task_id="task",
        node_id="review",
        process_instance_id=g.instance.process_instance_id,
        definition_id=g.instance.definition_id,
    )
    g.task = g.human.observe(g.instance.id, g.observation, trace_id=uuid4())
    g.dispatcher = TaskDispatcher(g.actions, g.engine)
    return g


def submit(g: Any) -> Any:
    return g.actions.submit(
        g.task.id,
        TaskActionRequest(
            action="complete",
            expected_revision=g.task.revision,
            idempotency_key="complete",
            confirmed=True,
        ),
        subject=g.subject,
        trace_id=uuid4(),
    )


@pytest.mark.parametrize("environment", ["TEST", "PROD"])
@pytest.mark.parametrize("lost", [False, True])
def test_target_environment_assignment_read_submit_and_exact_recovery(
    environment: Any, lost: bool
) -> None:
    g = task_graph(environment)
    assert g.task.state == "assigned" and g.task.participants[0].user_id == g.subject.id
    assert g.actions.read(g.task.id, subject=g.subject, trace_id=uuid4()).id == g.task.id
    g.human.authorization.require_instance_read(g.subject, g.instance, uuid4())
    receipt = submit(g)
    g.engine.lose_response = lost
    result = g.dispatcher.dispatch(receipt.id)
    assert result.state == ("outcome_unknown" if lost else "succeeded")
    if lost:
        assert g.dispatcher.dispatch(receipt.id) == result
        assert g.dispatcher.reconcile(receipt.id).state == "succeeded"
    assert g.engine.writes == 1
    assert g.actions.receipt(receipt.id, subject=g.subject, trace_id=uuid4()).state == "succeeded"
    assert g.tasks.task(g.task.id).state == "completed"


@pytest.mark.parametrize("stage", ["read", "instance", "submit", "assignment", "dispatch"])
def test_test_grants_do_not_authorize_prod_task(stage: str) -> None:
    g = task_graph("PROD")
    receipt = submit(g) if stage == "dispatch" else None
    g.policies = tuple(replace(p, environment="TEST") for p in g.policies)
    if stage == "assignment":
        g.tasks.tasks.clear()
        result = g.human.observe(g.instance.id, g.observation, trace_id=uuid4())
        assert result.state == "intervention_required" and not result.participants
    elif stage == "dispatch":
        assert g.dispatcher.dispatch(receipt.id).state == "failed"
    else:
        with pytest.raises(AccessDeniedError):
            if stage == "read":
                g.actions.read(g.task.id, subject=g.subject, trace_id=uuid4())
            elif stage == "instance":
                g.human.authorization.require_instance_read(g.subject, g.instance, uuid4())
            else:
                submit(g)
    assert g.engine.reads == g.engine.writes == 0


@pytest.mark.parametrize("stage", ["dispatch", "reconcile", "observe", "read", "receipt", "submit"])
def test_foreign_environment_retains_original_commands_and_performs_no_io(stage: str) -> None:
    g = task_graph("PROD")
    receipt = submit(g)
    if stage == "reconcile":
        receipt = g.tasks.advance(receipt, "outcome_unknown")
    human = HumanTaskService(g.tasks, g.store, g.store, g.human.people, g.authority)
    actions = TaskActionService(human, g.tasks)
    dispatcher = TaskDispatcher(actions, g.engine)
    before = dict(g.store.commands), dict(g.tasks.tasks)
    with pytest.raises(RuntimeConflict, match="workflow_environment_mismatch"):
        if stage in ("dispatch", "reconcile"):
            getattr(dispatcher, stage)(receipt.id)
        elif stage == "observe":
            TaskObserver(human, g.engine).synchronize(g.instance.id)
        elif stage == "read":
            actions.read(g.task.id, subject=g.subject, trace_id=uuid4())
        elif stage == "receipt":
            actions.receipt(receipt.id, subject=g.subject, trace_id=uuid4())
        else:
            actions.submit(
                g.task.id, g.tasks.command(receipt.id).request, subject=g.subject, trace_id=uuid4()
            )
    assert (g.store.commands, g.tasks.tasks) == before
    assert g.engine.reads == g.engine.writes == 0
    assert dispatcher.run_once() == ()
    queries = RuntimeQueries(actions)
    assert queries.my_work(g.subject).items == queries.instances(g.subject).items == ()
    assert queries.deployments(g.subject).items == ()


@pytest.mark.parametrize("stage", ["dispatch", "reconcile"])
@pytest.mark.parametrize(
    "problem",
    [
        "receipt_version",
        "receipt_hash",
        "command_instance",
        "after_instance",
        "current_engine",
        "snapshot",
    ],
)
def test_mismatched_task_causation_never_uses_engine(stage: str, problem: str) -> None:
    g = task_graph()
    receipt = submit(g)
    if stage == "reconcile":
        receipt = g.tasks.advance(receipt, "outcome_unknown")
    command = g.tasks.command(receipt.id)
    if problem.startswith("receipt"):
        field, value = (
            ("version_id", uuid4()) if problem.endswith("version") else ("request_hash", "0" * 64)
        )
        receipt = receipt.model_copy(update={field: value})
        g.store.commands[receipt.id] = receipt
    elif problem == "command_instance":
        other = g.instance.model_copy(update={"id": uuid4()})
        g.store.instances[other.id] = other
        g.tasks.commands[receipt.id] = command.model_copy(update={"instance_id": other.id})
    elif problem == "after_instance":
        g.tasks.commands[receipt.id] = command.model_copy(
            update={"after": command.after.model_copy(update={"instance_id": uuid4()})}
        )
    elif problem == "current_engine":
        current = g.tasks.task(g.task.id)
        g.tasks.tasks[current.id] = current.model_copy(update={"engine_task_id": "foreign"})
    else:
        d = g.store.deployment(g.instance.deployment_id)
        g.store.deployments[d.id] = d.model_copy(update={"snapshot_hash": "0" * 64})
    before = dict(g.store.commands), dict(g.tasks.tasks)
    with pytest.raises(RuntimeConflict, match="workflow_(target|snapshot)_mismatch"):
        getattr(g.dispatcher, stage)(receipt.id)
    assert g.engine.reads == g.engine.writes == 0
    assert (g.store.commands, g.tasks.tasks) == before


def test_final_environment_change_preserves_dispatching_without_read_or_write() -> None:
    g = task_graph()
    receipt = submit(g)
    advance = g.tasks.advance

    def replace_target(command: Any, state: str, **kwargs: Any) -> Any:
        result = advance(command, state, **kwargs)
        if state == "dispatching":
            d = g.store.deployment(g.instance.deployment_id)
            g.store.deployments[d.id] = d.model_copy(update={"environment": "PROD"})
        return result

    g.tasks.advance = replace_target
    with pytest.raises(RuntimeConflict, match="workflow_environment_mismatch"):
        g.dispatcher.dispatch(receipt.id)
    assert g.store.receipt(receipt.id).state == "dispatching"
    assert g.engine.reads == g.engine.writes == 0


def test_unbound_instance_authorization_and_service_principal_cannot_fall_back() -> None:
    g = task_graph()
    with pytest.raises(RuntimeConflict, match="workflow_environment_binding_required"):
        g.authority.require_instance_read(g.subject, g.instance, uuid4())
    with pytest.raises(AccessDeniedError):
        g.actions.submit(
            g.task.id,
            TaskActionRequest(
                action="complete", expected_revision=1, idempotency_key="service", confirmed=True
            ),
            subject=Subject(g.subject.id, SubjectKind.SERVICE),
            trace_id=uuid4(),
        )
    with pytest.raises(ValueError, match="workflow_authorization_binding_mismatch"):
        HumanTaskService(
            g.tasks, g.store, g.store, g.human.people, g.human.authorization, environment="PROD"
        )
    assert g.engine.reads == g.engine.writes == 0


def test_transfer_candidates_use_the_instance_environment() -> None:
    from agent_platform_api.business.domain import TaskActionDefinition

    g = task_graph("PROD")
    definition = g.store.frozen.blueprint.runtime_definition.human_tasks[0]
    action = TaskActionDefinition.model_validate(
        {
            "action": "transfer",
            "actor": "assignee",
            "target_scope": {"role_ids": [str(g.policies[1].role_id)]},
        }
    )
    assert g.actions.eligible_targets(
        g.task, g.instance, definition, action, trace_id=uuid4()
    ) == frozenset((g.subject.id,))
    g.policies = tuple(replace(p, environment="TEST") for p in g.policies)
    assert (
        g.actions.eligible_targets(g.task, g.instance, definition, action, trace_id=uuid4())
        == frozenset()
    )


def test_foreign_task_queue_does_not_starve_matching_task() -> None:
    g = task_graph()
    receipt = submit(g)
    command = g.tasks.command(receipt.id)
    original = g.store.deployment(g.instance.deployment_id)
    deployment = original.model_copy(update={"id": uuid4(), "environment": "PROD"})
    instance = g.instance.model_copy(update={"id": uuid4(), "deployment_id": deployment.id})
    before = command.before.model_copy(update={"id": uuid4(), "instance_id": instance.id})
    after = command.after.model_copy(update={"id": before.id, "instance_id": instance.id})
    request = command.request.model_copy(update={"idempotency_key": "foreign"})
    foreign = receipt.model_copy(
        update={
            "id": uuid4(),
            "target_id": before.id,
            "key": request.idempotency_key,
            "request_hash": snapshot_hash(
                {
                    "kind": "task",
                    "task_id": str(before.id),
                    "request": request.model_dump(mode="json"),
                }
            ),
        }
    )
    g.store.deployments[deployment.id] = deployment
    g.store.instances[instance.id] = instance
    g.tasks.reserve(
        foreign,
        command.model_copy(
            update={
                "id": foreign.id,
                "instance_id": instance.id,
                "before": before,
                "after": after,
                "request": request,
            }
        ),
    )
    g.store.commands = {foreign.id: foreign, receipt.id: receipt}
    (result,) = g.dispatcher.run_once()
    assert result.id == receipt.id and result.state == "succeeded"
    assert g.store.receipt(foreign.id) == foreign
    assert g.engine.writes == 1
