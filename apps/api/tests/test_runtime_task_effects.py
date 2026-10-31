from dataclasses import dataclass, replace
from typing import Any
from uuid import UUID, uuid4

import pytest
from runtime_fixtures import freeze_human_workflow
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.business.domain import TaskActionName
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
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
from agent_platform_api.runtime.task_dispatch import TaskDispatcher
from agent_platform_api.runtime.task_service import HumanTaskService
from agent_platform_api.runtime.tasks import TaskActionRequest, TaskObservation

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@dataclass(frozen=True)
class Record:
    id: str = "task"
    definition_id: str = "definition"
    instance_id: str = "process"
    node_id: str = "review"
    ended: bool = False
    command_id: str | None = None
    assignee: str | None = None
    owner: str | None = None
    delegation_state: str | None = None
    delete_reason: str | None = None
    business_key: str | None = None


@dataclass(frozen=True)
class Error:
    code: str = "engine_timeout"
    outcome_unknown: bool = True


@dataclass(frozen=True)
class Result:
    records: tuple[Record, ...] = ()
    error: Error | None = None


class TaskEngine:
    """External engine boundary only; platform services, policies and persistence remain real."""

    record = Record()
    writes = 0
    lose_response = False

    def result(self, record: Record) -> Result:
        self.writes += 1
        self.record = record
        return Result(error=Error()) if self.lose_response else Result()

    def read_task(self, task_id: str, trace_id: str, *, history: bool = False) -> Result:
        return Result((self.record,))

    def complete_task(
        self, task_id: str, outcome: str, marker: str, command_id: str, trace_id: str
    ) -> Result:
        return self.result(replace(self.record, ended=True, command_id=command_id))

    def completion_marker(self, instance_id: str, marker: str, trace_id: str) -> Result:
        return Result((self.record,))

    def claim_task(self, task_id: str, assignee: str, trace_id: str) -> Result:
        assert self.record.assignee is None
        return self.result(replace(self.record, assignee=assignee))

    def release_task(self, task_id: str, command_id: str, trace_id: str) -> Result:
        return self.result(
            replace(
                self.record, assignee=None, owner=None, delegation_state=None, command_id=command_id
            )
        )

    def assign_task(self, task_id: str, assignee: str, command_id: str, trace_id: str) -> Result:
        return self.result(
            replace(
                self.record,
                assignee=assignee,
                owner=None,
                delegation_state=None,
                command_id=command_id,
            )
        )

    def delegate_task(
        self, task_id: str, owner: str, delegate: str, command_id: str, trace_id: str
    ) -> Result:
        return self.result(
            replace(
                self.record,
                assignee=delegate,
                owner=owner,
                delegation_state="pending",
                command_id=command_id,
            )
        )

    def resolve_task(self, task_id: str, trace_id: str) -> Result:
        assert self.record.delegation_state == "pending"
        return self.result(
            replace(self.record, assignee=self.record.owner, delegation_state="resolved")
        )

    def cancel_instance(self, instance_id: str, command_id: str, trace_id: str) -> Result:
        return self.result(
            replace(self.record, ended=True, delete_reason="platform-command:" + command_id)
        )

    def instance(self, instance_id: str, trace_id: str, *, history: bool = False) -> Result:
        return Result((replace(self.record, id="process"),))


@pytest.mark.parametrize("mapped_termination", [False, True])
@pytest.mark.parametrize("lost_response", [False, True])
@pytest.mark.parametrize("termination", ["cancel", "withdraw"])
def test_pool_claim_release_transfer_and_delegate_return_preserve_current_facts(
    runtime_database: str,
    lost_response: bool,
    termination: TaskActionName,
    mapped_termination: bool,
) -> None:
    identities = IdentityService(PostgresIdentityRepository(runtime_database))
    applicant = identities.create_platform_user()
    humans = [identities.create_platform_user() for _ in range(3)]
    terminal_statuses = {"withdraw": uuid4(), "cancel": uuid4()}

    def configure(data: dict[str, Any], role: UUID) -> None:
        node = data["runtime_definition"]["human_tasks"][0]
        scope = {"role_ids": [str(role)]}
        node["assignment"] = {"mode": "pool", "user_ids": [], "scope": scope}
        node["actions"] = [
            {"action": "claim", "actor": "candidate"},
            {"action": "release", "actor": "assignee"},
            {"action": "transfer", "actor": "assignee", "target_scope": scope},
            {"action": "delegate", "actor": "assignee", "target_scope": scope},
            {"action": "cancel", "actor": "assignee"},
            {"action": "withdraw", "actor": "applicant"},
            {
                "action": "complete",
                "actor": "assignee",
                "additional_actors": ["delegate"],
                "outcome": "accepted",
            },
        ]
        if mapped_termination:
            for operation, status_id in terminal_statuses.items():
                outcome = f"explicit {operation} conclusion"
                action = next(item for item in node["actions"] if item["action"] == operation)
                action["outcome"] = outcome
                data["statuses"].append({
                    "id": str(status_id), "code": operation, "label": outcome, "terminal": True,
                })
                data["runtime_definition"]["status_mappings"].append({
                    "event": "task.action_executed", "from_id": data["statuses"][0]["id"],
                    "to_id": str(status_id), "workflow_node_id": node["node_id"],
                    "outcome": outcome,
                })

    version, role_id = freeze_human_workflow(
        runtime_database, applicant.id, humans[0].id, configure=configure
    )
    identities.register_identity_provider(name="Test", issuer="https://effects.example.test")
    identities.bind_identity(
        platform_user_id=applicant.id, issuer="https://effects.example.test", subject="admin"
    )
    access = PostgresAccessRepository(runtime_database)
    access.bootstrap(applicant.id, trusted_issuer="https://effects.example.test")
    roles = BusinessRoleService(PostgresBusinessRoleRepository(runtime_database))
    for human in humans:
        roles.assign_user(role_id, human.id)
    access.replace_role_policies(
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
            for action in ("read", "claim", "release", "transfer", "delegate", "complete", "cancel")
        ),
        expected_version=access.policy_state()[0],
        actor_id=applicant.id,
    )
    runtime, versions = (
        PostgresRuntimeRepository(runtime_database),
        PostgresBusinessRepository(runtime_database),
    )
    applicant_role = roles.create_role(code="applicant", name="Synthetic applicant")
    roles.assign_user(applicant_role.id, applicant.id)
    access.replace_role_policies(
        PermissionDomain.BUSINESS,
        applicant_role.id,
        (
            PermissionPolicy(
                uuid4(),
                applicant_role.id,
                PermissionDomain.BUSINESS,
                "withdraw",
                "human_task",
                DecisionEffect.ALLOW,
                environment="TEST",
                business_id=version.business_id,
                business_version_id=version.id,
            ),
        ),
        expected_version=access.policy_state()[0],
        actor_id=applicant.id,
    )
    service = RuntimeService(runtime, versions)
    deploy = service.deploy(
        version.business_id, version.id, actor_id=applicant.id, key="deploy", trace_id=uuid4()
    )
    runtime.advance(
        runtime.advance(deploy, "dispatching"),
        "succeeded",
        deployment_id="deployment",
        definition_id="definition",
    )
    start = service.start(
        BusinessStart(deployment_id=deploy.target_id, source="api", idempotency_key="start"),
        actor_id=applicant.id,
        trace_id=uuid4(),
    )
    runtime.advance(
        runtime.advance(start, "dispatching"), "succeeded", process_instance_id="process"
    )
    repository = PostgresTaskRepository(runtime_database)
    human_service = HumanTaskService(
        repository,
        runtime,
        versions,
        PostgresRuntimePeople(runtime_database),
        RuntimeAuthorization(
            access,
            PostgresPrincipalDirectory(runtime_database),
            AuthorizationService(CasbinAuthorizationEngine()),
        ),
    )
    task = human_service.observe(
        start.target_id,
        TaskObservation(
            engine_task_id="task",
            process_instance_id="process",
            definition_id="definition",
            node_id="review",
        ),
        trace_id=uuid4(),
    )
    assert task.state == "unclaimed" and set(task.candidate_ids) == {h.id for h in humans}
    actions = TaskActionService(human_service, PostgresTaskCommandRepository(runtime_database))
    engine = TaskEngine()
    engine.lose_response = lost_response
    worker = TaskDispatcher(actions, engine)

    def act(action: TaskActionName, actor: UUID, target: UUID | None = None) -> None:
        current = repository.task(task.id)
        receipt = actions.submit(
            task.id,
            TaskActionRequest(
                action=action,
                expected_revision=current.revision,
                idempotency_key=str(uuid4()),
                confirmed=True,
                target_user_id=target,
            ),
            subject=Subject(actor, SubjectKind.HUMAN),
            trace_id=uuid4(),
        )
        writes = engine.writes
        dispatched = worker.dispatch(receipt.id)
        if lost_response:
            assert dispatched.state == "outcome_unknown"
            assert worker.dispatch(receipt.id) == dispatched
            actual = engine.record
            engine.record = replace(actual, definition_id="another-definition")
            assert worker.reconcile(receipt.id) == dispatched
            assert engine.writes == writes + 1
            engine.record = actual
            assert worker.reconcile(receipt.id).state == "succeeded"
        else:
            assert dispatched.state == "succeeded"
        assert engine.writes == writes + 1

    act("claim", humans[0].id)
    assert repository.task(task.id).state == "assigned"
    act("release", humans[0].id)
    assert repository.task(task.id).state == "unclaimed"
    act("claim", humans[0].id)
    act("transfer", humans[0].id, humans[1].id)
    act("delegate", humans[1].id, humans[2].id)
    act("complete", humans[2].id)
    pending = repository.task(task.id)
    assert pending.state == "in_progress" and not engine.record.ended
    assert pending.participants[-1].user_id == humans[1].id
    assert pending.participants[-1].state == "awaiting_confirmation"
    assert pending.participants[-1].delegated_outcome == "accepted"
    assert all(work.state == "closed" for work in pending.participants[:-1])
    act("complete", humans[1].id)
    assert repository.task(task.id).state == "completed" and engine.record.ended
    assert runtime.instance(start.target_id).business_status_id == version.blueprint.statuses[0].id
    historical = repository.task(task.id)
    engine.record = Record(id="later-task", business_key=str(start.target_id))
    task = human_service.observe(
        start.target_id,
        TaskObservation(
            engine_task_id="later-task",
            process_instance_id="process",
            definition_id="definition",
            node_id="review",
        ),
        trace_id=uuid4(),
    )
    sibling = human_service.observe(
        start.target_id,
        TaskObservation(
            engine_task_id="parallel-task",
            process_instance_id="process",
            definition_id="definition",
            node_id="review",
        ),
        trace_id=uuid4(),
    )
    act("claim", humans[0].id)
    from agent_platform_api.authorization.errors import AccessDeniedError

    if termination == "withdraw":
        with pytest.raises(AccessDeniedError):
            act("withdraw", humans[0].id)
    act(termination, applicant.id if termination == "withdraw" else humans[0].id)
    assert repository.task(task.id).state == "cancelled"
    assert repository.task(sibling.id).state == "cancelled"
    assert repository.task(historical.id) == historical
    assert runtime.instance(start.target_id).workflow_state == "cancelled"
    events = runtime.events(start.target_id)
    final_status = runtime.instance(start.target_id).business_status_id
    if mapped_termination:
        assert final_status == terminal_statuses[termination]
        action = next(event for event in events if event.event_type == "task.action_executed"
                      and event.outcome == f"explicit {termination} conclusion")
        changed = next(event for event in events if event.event_type == "business.status_changed")
        assert changed.cause_event_id == action.id
        assert changed.to_status_id == terminal_statuses[termination]
    else:
        assert final_status == version.blueprint.statuses[0].id
        assert not any(event.event_type == "business.status_changed" for event in events)
    assert any(event.event_type == "instance.cancelled" for event in events)
