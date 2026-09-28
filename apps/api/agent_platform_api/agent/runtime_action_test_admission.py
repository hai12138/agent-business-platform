"""Current TEST claim admission for confirmed Actions, including callbacks and S3 effects."""

from uuid import UUID

from .action_confirmation_domain import ConfirmedActionInvocation
from .errors import AgentError
from .runtime_action_test_domain import AgentRuntimeActionTestRepository
from .runtime_evidence import AgentRuntimeTesting


class AgentRuntimeActionTestAdmission:
    def __init__(
        self, testing: AgentRuntimeTesting, repository: AgentRuntimeActionTestRepository
    ) -> None:
        self.testing, self.repository = testing, repository

    def require(self, claim_id: UUID, invocation: ConfirmedActionInvocation) -> None:
        with self.repository.transaction():
            claim = self.testing.admit(claim_id)
            attempt = self.testing.repository.attempt(claim_id)
            selection = self.repository.selection(claim_id)
            confirmation = self.repository.confirmation(claim_id)
            if attempt is None or selection is None or confirmation is None:
                raise AgentError("agent_action_test_source_mismatch")
            if (
                (attempt.claim_id, attempt.claim_hash, attempt.actor_id, attempt.trace_id)
                != (claim.id, claim.integrity_hash, claim.actor_id, claim.trace_id)
                or (selection.claim_id, selection.claim_hash, selection.attempt_id)
                != (claim.id, claim.integrity_hash, attempt.id)
                or (selection.offer_id, selection.offer_hash)
                != (invocation.offer_id, invocation.offer_hash)
                or (selection.actor_id, selection.trace_id) != (claim.actor_id, claim.trace_id)
                or (confirmation.claim_id, confirmation.selection_hash)
                != (claim.id, selection.integrity_hash)
                or (confirmation.invocation_id, confirmation.invocation_hash)
                != (invocation.id, invocation.integrity_hash)
                or (confirmation.actor_id, confirmation.trace_id)
                != (claim.actor_id, claim.trace_id)
                or (invocation.conversation_id, invocation.turn_id)
                != (attempt.conversation_id, attempt.turn_id)
                or (invocation.agent_version_id, invocation.agent_hash)
                != (claim.agent_version_id, claim.agent_hash)
                or (invocation.owner_id, invocation.trace_id) != (claim.actor_id, claim.trace_id)
                or invocation.capability not in claim.capabilities
            ):
                raise AgentError("agent_action_test_source_mismatch")
