"""Public phase flags use the same frozen model as start/task admission.

Persistence and authority ports are in memory; query, action selection and lifecycle
validation are real. These tests do not claim database or browser integration.
"""

from contextlib import nullcontext
from types import SimpleNamespace
from typing import Any, cast
from uuid import UUID, uuid4

import pytest
from test_phase_required_services import PhaseScenario

from agent_platform_api.agent.action_projection import (
    BusinessActionProjection,
    StartTarget,
    TaskTarget,
)
from agent_platform_api.agent.errors import PublicationError
from agent_platform_api.agent.publication import CapabilityMapping, PublicationCandidate
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import (
    Blueprint,
    CapabilityDeclaration,
    ResourceReference,
    TaskActionName,
)
from agent_platform_api.runtime.queries import RuntimeQueries


class ProjectionScenario(PhaseScenario):
    def __init__(self, action: TaskActionName | None = None) -> None:
        super().__init__()
        data = self.version.blueprint.model_dump(mode="json")
        data["ui_fields"] = [
            {
                "field_id": field.id,
                "label": field.name,
                "order": index,
                "node_ids": ["fulfill"] if str(field.id) == self.future else [],
            }
            for index, field in enumerate(self.version.blueprint.fields)
        ]
        self.version = self.version.model_copy(update={"blueprint": Blueprint.model_validate(data)})
        if action == "claim":
            self.task = self.task.model_copy(
                update={
                    "state": "unclaimed",
                    "participants": (),
                    "candidate_ids": (self.subject.id,),
                }
            )
        self.human.tasks = SimpleNamespace(transaction=nullcontext, task=lambda _: self.task)
        self.store.has_pending_instance_command = lambda _: False
        self.actions.commands.transaction = nullcontext  # type: ignore[method-assign]
        self.start_reads: list[UUID] = []
        self.human.authorization.require_start = lambda subject, deployment, trace: (
            self.start_reads.append(deployment.id)
        )
        self.queries = RuntimeQueries(self.actions)
        declaration = CapabilityDeclaration(
            id=uuid4(),
            version="1",
            name="Phase action",
            kind="Action",
            input_fields=(UUID(self.current),)
            if action
            else tuple(f.id for f in self.version.blueprint.fields),
            semantics="Inspect a selected phase",
            side_effects="Requires separate confirmation",
            authorization=ResourceReference(resource_id=uuid4(), version="1"),
            intent="async",
        )
        self.candidate = PublicationCandidate(
            id=uuid4(),
            mapping=CapabilityMapping(
                business_id=self.version.business_id,
                business_version_id=self.version.id,
                capability_id=declaration.id,
                operation="task_action" if action else "start",
                node_id="review" if action else None,
                task_action=action,
            ),
            declaration=declaration,
            business_hash=self.version.integrity_hash,
            digest="b" * 64,
            created_by=self.subject.id,
            created_at=self.now,
        )
        self.authority = SimpleNamespace(require=lambda *args: None)
        self.projection = BusinessActionProjection(
            cast(
                Any,
                SimpleNamespace(
                    repository=SimpleNamespace(transaction=nullcontext),
                    resolve_available=lambda _: self.candidate,
                ),
            ),
            self.queries,
            cast(Any, self.authority),
        )
        self.target = (
            TaskTarget(task_id=self.task.id)
            if action
            else StartTarget(deployment_id=self.deployment.id)
        )

    def inspect(self) -> Any:
        return self.projection.inspect(
            self.candidate.id, self.target, subject=self.subject, trace_id=uuid4()
        ).interaction


def test_start_projection_defers_both_nodes_and_preserves_readonly_and_frozen_fields() -> None:
    s = ProjectionScenario()
    frozen, instance, task = s.version.model_dump_json(), s.instance, s.task
    interaction = s.inspect()
    fields = {str(f.id): f for f in interaction.fields}
    assert fields[s.starter].required
    assert not fields[s.current].required
    assert not fields[s.future].required
    assert not fields[s.current].readonly
    assert fields[s.external].readonly
    assert interaction.confirmation is True
    assert s.start_reads == [s.deployment.id]
    assert s.version.model_dump_json() == frozen
    assert (s.instance, s.task, s.stored, s.admissions) == (instance, task, [], {})
    # Generic detail projections keep definition metadata; only an exact phase changes it.
    assert all(f.required for f in s.queries.fields(s.version.blueprint, {})[:3])


@pytest.mark.parametrize("action", ["reject", "return", "claim"])
def test_selected_nonpositive_action_does_not_advertise_current_field_as_required(
    action: TaskActionName,
) -> None:
    s = ProjectionScenario(action)
    frozen, instance, task = s.version.model_dump_json(), s.instance, s.task
    interaction = s.inspect()
    assert [a.action for a in interaction.actions] == [action]
    assert interaction.actions[0].enabled
    assert interaction.actions[0].requires_reason == (action in ("reject", "return"))
    assert len(interaction.fields) == 1
    assert interaction.fields[0].id == UUID(s.current)
    assert interaction.fields[0].value is None
    assert not interaction.fields[0].required
    assert not interaction.fields[0].readonly
    assert s.version.model_dump_json() == frozen
    assert (s.instance, s.task, s.stored, s.admissions) == (instance, task, [], {})


@pytest.mark.parametrize("action", ["submit", "approve", "complete", "release"])
def test_positive_and_historical_actions_still_advertise_required_current_field(
    action: TaskActionName,
) -> None:
    s = ProjectionScenario(action)
    interaction = s.inspect()
    assert [a.action for a in interaction.actions] == [action]
    assert interaction.fields[0].required
    assert not interaction.fields[0].readonly


def test_phase_projection_still_checks_current_capability_authority() -> None:
    s = ProjectionScenario("reject")

    def deny(*args: object) -> None:
        raise AccessDeniedError()

    s.authority.require = deny
    with pytest.raises(AccessDeniedError):
        s.inspect()
    assert s.stored == [] and s.admissions == {}


def test_phase_projection_does_not_enable_an_unavailable_action() -> None:
    s = ProjectionScenario("reject")
    s.instance = s.instance.model_copy(update={"workflow_state": "completed"})
    with pytest.raises(PublicationError, match="action_not_available"):
        s.inspect()
    assert s.stored == [] and s.admissions == {}
