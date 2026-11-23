"""Bind explicit Human Action selection/confirmation to the TEST claim's own attempt."""

from datetime import UTC, datetime
from uuid import UUID

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.events.context import event_context

from .action_confirmation_domain import (
    ActionConfirmationRequest,
    ActionOffer,
    ActionPreparation,
    ConfirmedActionInvocation,
    EnterpriseActionPreparation,
)
from .action_confirmations import ConversationActions
from .errors import AgentError
from .runtime_action_test_domain import (
    AgentRuntimeActionConfirmation,
    AgentRuntimeActionSelection,
    AgentRuntimeActionTestRepository,
)
from .runtime_evidence import AgentRuntimeTesting
from .runtime_evidence_domain import AgentRuntimeTestClaim


class AgentRuntimeActionTesting:
    def __init__(
        self,
        testing: AgentRuntimeTesting,
        repository: AgentRuntimeActionTestRepository,
        confirmations: ConversationActions,
    ) -> None:
        self.testing, self.repository, self.confirmations = testing, repository, confirmations

    def prepare(
        self,
        claim_id: UUID,
        request: ActionPreparation,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> ActionOffer:
        if isinstance(request, EnterpriseActionPreparation):
            raise AgentError("enterprise_action_runtime_test_unsupported")
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.repository.transaction(),
        ):
            claim = self._owned(claim_id, subject)
            attempt = self.testing.repository.attempt(claim_id)
            if attempt is None:
                raise AgentError("agent_action_test_routing_required")
            offer = self.confirmations.prepare(
                attempt.conversation_id,
                attempt.turn_id,
                request,
                subject=subject,
                trace_id=claim.trace_id,
            )
            previous = self.repository.selection(claim_id)
            if previous is not None:
                if (previous.offer_id, previous.offer_hash) != (offer.id, offer.integrity_hash):
                    raise AgentError("agent_action_test_selection_conflict")
                return offer
            selection = AgentRuntimeActionSelection(
                claim_id=claim.id,
                claim_hash=claim.integrity_hash,
                attempt_id=attempt.id,
                offer_id=offer.id,
                offer_hash=offer.integrity_hash,
                actor_id=claim.actor_id,
                trace_id=claim.trace_id,
                created_at=datetime.now(UTC),
                integrity_hash="0" * 64,
            )
            selection = selection.model_copy(
                update={"integrity_hash": snapshot_hash(selection.model_dump(mode="json"))}
            )
            self.repository.add_selection(selection)
            return offer

    def confirm(
        self,
        claim_id: UUID,
        request: ActionConfirmationRequest,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> ConfirmedActionInvocation:
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.repository.transaction(),
        ):
            claim = self._owned(claim_id, subject)
            selection = self.repository.selection(claim_id)
            if selection is None:
                raise AgentError("agent_action_test_selection_required")
            invocation = self.confirmations.confirm(
                selection.offer_id, request, subject=subject, trace_id=claim.trace_id
            )
            previous = self.repository.confirmation(claim_id)
            if previous is not None:
                if (previous.invocation_id, previous.invocation_hash) != (
                    invocation.id,
                    invocation.integrity_hash,
                ):
                    raise AgentError("agent_action_test_source_mismatch")
                return invocation
            confirmation = AgentRuntimeActionConfirmation(
                claim_id=claim_id,
                selection_hash=selection.integrity_hash,
                invocation_id=invocation.id,
                invocation_hash=invocation.integrity_hash,
                actor_id=claim.actor_id,
                trace_id=claim.trace_id,
                created_at=datetime.now(UTC),
                integrity_hash="0" * 64,
            )
            confirmation = confirmation.model_copy(
                update={"integrity_hash": snapshot_hash(confirmation.model_dump(mode="json"))}
            )
            self.repository.add_confirmation(confirmation)
            return invocation

    def _owned(self, claim_id: UUID, subject: Subject) -> AgentRuntimeTestClaim:
        claim = self.testing.repository.claim(claim_id)
        if subject.kind is not SubjectKind.HUMAN or claim.actor_id != subject.id:
            raise AccessDeniedError()
        return self.testing.admit(claim_id)
