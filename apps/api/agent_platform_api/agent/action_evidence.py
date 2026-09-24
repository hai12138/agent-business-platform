from contextlib import AbstractContextManager
from datetime import UTC, datetime
from typing import Protocol
from uuid import UUID, uuid4

from pydantic import Field

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.business.domain import Definition
from agent_platform_api.events.context import event_context
from agent_platform_api.runtime.domain import CommandReceipt

from .capability_actions import BusinessCapabilityActions
from .errors import PublicationError
from .publication import PublicationTest


class ActionExecutionEvidence(Definition):
    id: UUID
    intent_id: UUID
    candidate_id: UUID
    digest: str = Field(pattern="^[a-f0-9]{64}$")
    actor_id: UUID
    trace_id: UUID
    receipt: CommandReceipt
    created_at: datetime


class ActionEvidenceRepository(Protocol):
    def transaction(self) -> AbstractContextManager[None]: ...
    def get(self, identifier: UUID) -> ActionExecutionEvidence: ...
    def tested(self, intent_id: UUID) -> PublicationTest | None: ...
    def record(self, evidence: ActionExecutionEvidence, tested: PublicationTest) -> None: ...


class BusinessCapabilityActionTesting:
    """Observe durable successful S3 execution; no supplied success flag and no external replay."""

    def __init__(
        self, actions: BusinessCapabilityActions, repository: ActionEvidenceRepository
    ) -> None:
        self.actions, self.repository = actions, repository

    def record(self, intent_id: UUID, *, subject: Subject, trace_id: UUID) -> PublicationTest:
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.repository.transaction(),
        ):
            receipt = self.actions.read(intent_id, subject=subject, trace_id=trace_id)
            if receipt.state != "succeeded":
                raise PublicationError("successful_action_evidence_required")
            previous = self.repository.tested(intent_id)
            if previous:
                return previous
            intent = self.actions.repository.get(intent_id)
            now = datetime.now(UTC)
            evidence = ActionExecutionEvidence(
                id=uuid4(),
                intent_id=intent.id,
                candidate_id=intent.candidate_id,
                digest=intent.digest,
                actor_id=subject.id,
                trace_id=trace_id,
                receipt=receipt,
                created_at=now,
            )
            tested = PublicationTest(
                id=uuid4(),
                candidate_id=intent.candidate_id,
                digest=intent.digest,
                state="passed",
                execution_ref=evidence.id,
                actor_id=subject.id,
                trace_id=trace_id,
                created_at=now,
            )
            self.repository.record(evidence, tested)
            return tested
