"""Roll back the agent part of a one-click repair; TEST only, never calls a model."""

from typing import Literal
from uuid import UUID

from pydantic import Field

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.business.domain import Definition

from .assembly import AgentAssemblyService
from .entry import AgentRuntimeAdministration
from .errors import AgentError
from .routing_evaluation import AgentRoutingEvaluations
from .routing_evaluation_domain import AgentRoutingEvaluationCase


class RepairRollbackRequest(Definition):
    base_agent_version_id: UUID
    idempotency_key: str = Field(min_length=1, max_length=160, pattern="^[A-Za-z0-9.:-]+$")


class RepairChange(Definition):
    """A change the repair made that is not reverted automatically."""

    kind: Literal["capability_added", "capability_removed", "business_version_changed"]
    publication_id: UUID | None = None
    business_version_id: UUID | None = None


class RepairRollbackResult(Definition):
    agent_version_id: UUID
    agent_revision: int
    configuration_id: UUID
    configuration_revision: int
    reused: bool
    cases: tuple[AgentRoutingEvaluationCase, ...]
    restored_case_indexes: tuple[int, ...]
    left_unreverted: tuple[RepairChange, ...]


def restore_cases(
    cases: tuple[AgentRoutingEvaluationCase, ...],
) -> tuple[tuple[AgentRoutingEvaluationCase, ...], tuple[int, ...]]:
    """Rewritten cases return to their original utterance; the rewrite record stays elsewhere."""
    restored: list[AgentRoutingEvaluationCase] = []
    indexes: list[int] = []
    for index, case in enumerate(cases):
        if case.rewritten_from:
            restored.append(
                AgentRoutingEvaluationCase(
                    utterance=case.rewritten_from,
                    expected_publication_id=case.expected_publication_id,
                    follow_up=case.follow_up,
                )
            )
            indexes.append(index)
        else:
            restored.append(case)
    return tuple(restored), tuple(indexes)


def left_unreverted(
    base_publications: tuple[UUID, ...],
    repaired_publications: tuple[UUID, ...],
    base_business_versions: frozenset[UUID],
    repaired_business_versions: frozenset[UUID],
) -> tuple[RepairChange, ...]:
    changes = [
        RepairChange(kind="capability_added", publication_id=item)
        for item in repaired_publications
        if item not in base_publications
    ]
    changes += [
        RepairChange(kind="capability_removed", publication_id=item)
        for item in base_publications
        if item not in repaired_publications
    ]
    changes += [
        RepairChange(kind="business_version_changed", business_version_id=item)
        for item in sorted(repaired_business_versions - base_business_versions, key=str)
    ]
    return tuple(changes)


class AgentRepairRollback:
    def __init__(
        self,
        evaluations: AgentRoutingEvaluations,
        assembly: AgentAssemblyService,
        administration: AgentRuntimeAdministration,
    ) -> None:
        self.evaluations, self.assembly, self.administration = evaluations, assembly, administration

    def rollback(
        self, identifier: UUID, request: RepairRollbackRequest, *, subject: Subject, trace_id: UUID
    ) -> RepairRollbackResult:
        request = RepairRollbackRequest.model_validate(request.model_dump(mode="json"))
        with self.evaluations.repository.transaction():
            run = self.evaluations._owned(identifier, subject=subject, trace_id=trace_id)  # noqa: SLF001
            if run.environment != "TEST":
                raise AgentError("repair_rollback_test_only")
            base = self.assembly.version(
                run.agent_id, request.base_agent_version_id, subject=subject, trace_id=trace_id
            )
            repaired = self.assembly.version(
                run.agent_id, run.agent_version_id, subject=subject, trace_id=trace_id
            )
            if base.id == repaired.id or base.revision >= repaired.revision:
                raise AgentError("repair_rollback_base_invalid")
            cases, indexes = restore_cases(run.cases)
            changes = left_unreverted(
                tuple(base.configuration.publication_ids),
                tuple(repaired.configuration.publication_ids),
                frozenset(item.business_version_id for item in base.capabilities),
                frozenset(item.business_version_id for item in repaired.capabilities),
            )
            versions = self.assembly.versions(run.agent_id, subject=subject, trace_id=trace_id)
            wanted = (base.configuration.instruction, tuple(base.configuration.publication_ids))
            latest = max(versions, key=lambda item: item.revision)
            reused = (
                latest.id != repaired.id
                and (latest.configuration.instruction, tuple(latest.configuration.publication_ids))
                == wanted
            )
            if reused:
                version = latest
            else:
                draft = self.assembly.get(run.agent_id, subject=subject, trace_id=trace_id)
                config = draft.configuration.model_copy(
                    update={
                        "instruction": base.configuration.instruction,
                        "publication_ids": base.configuration.publication_ids,
                    }
                )
                saved = self.assembly.update(
                    run.agent_id, draft.revision, config, subject=subject, trace_id=trace_id
                )
                version = self.assembly.freeze(
                    run.agent_id, saved.revision, subject=subject, trace_id=trace_id
                )
            current = self.administration.repository.find(version.id)
            if current is None:
                previous = self.administration.read(
                    run.configuration_id, subject=subject, trace_id=trace_id
                )
                current = self.administration.configure(
                    run.agent_id,
                    version.id,
                    0,
                    previous.policy,
                    subject=subject,
                    trace_id=trace_id,
                )
            return RepairRollbackResult(
                agent_version_id=version.id,
                agent_revision=version.revision,
                configuration_id=current.id,
                configuration_revision=current.revision,
                reused=reused,
                cases=cases,
                restored_case_indexes=indexes,
                left_unreverted=changes,
            )
