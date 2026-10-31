"""Route and deliver the claim's explicitly confirmed Action, without declaring TEST success."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.dsh.profile import DshGatewayProfile, forwarding_payload
from agent_platform_api.events.context import event_context
from agent_platform_api.persistence.connection import require_standalone_dispatch

from .action_dispatch import ConversationActionDispatcher
from .action_execution import ConversationActionExecution
from .action_execution_domain import ConversationActionReceipt
from .conversation_domain import ConversationRequest
from .errors import AgentError
from .router import AgentRouter
from .routing import ConversationRouting
from .runtime_action_test_domain import AgentRuntimeActionDelivery
from .runtime_action_testing import AgentRuntimeActionTesting
from .runtime_evidence_domain import AgentRuntimeTestAttempt, AgentRuntimeTestClaim
from .turn_domain import MessageRequest


class AgentRuntimeActionTestWorker:
    def __init__(
        self,
        actions: AgentRuntimeActionTesting,
        execution: ConversationActionExecution,
        gateway_endpoint: str,
        context_key: bytes,
        *,
        profile: DshGatewayProfile = DshGatewayProfile.PLATFORM_FORWARDING,
    ) -> None:
        self.actions, self.execution = actions, execution
        self.testing, self.repository = actions.testing, actions.repository
        self._gateway_payload = forwarding_payload(profile)
        self.dispatcher = ConversationActionDispatcher(
            execution, gateway_endpoint, context_key, profile=profile
        )

    def route(self, claim_id: UUID) -> AgentRuntimeTestAttempt:
        require_standalone_dispatch()
        with self.repository.transaction():
            claim = self.testing.admit(claim_id)
            attempt = self._attempt(claim)
        model = self.testing.model_policies.resolve(
            claim.model_evidence.policy,
            pool="agent_runtime",
            task="intent_classification",
            environment="TEST",
        )
        if model.evidence != claim.model_evidence:
            raise AgentError("agent_runtime_test_source_mismatch")
        base = self.actions.confirmations.routing
        routing = ConversationRouting(
            base.repository,
            base.turns,
            AgentRouter(
                base.router.conversations,
                base.router.queries,
                model,
                actions=self.actions.confirmations.projections,
                knowledge=self.testing.knowledge,
            ),
            model_evidence=model.evidence.evidence_kind,
        )
        response = routing.run(attempt.turn_id)
        with self.repository.transaction():
            self.testing.admit(claim_id)
            if (
                response.decision.outcome not in ("single_match", "ambiguous")
                or not response.decision.requires_confirmation
                or not any(choice.kind == "Action" for choice in response.decision.choices)
            ):
                raise AgentError("agent_action_test_selection_required")
        return attempt

    def dispatch(self, claim_id: UUID) -> AgentRuntimeActionDelivery:
        require_standalone_dispatch()
        with self.repository.transaction():
            claim = self.testing.admit(claim_id)
            confirmation = self.repository.confirmation(claim_id)
            attempt = self.testing.repository.attempt(claim_id)
            if confirmation is None or attempt is None:
                raise AgentError("agent_action_test_confirmation_required")
            invocation = self.execution.admit_dispatch(confirmation.invocation_id)
            if (
                invocation.integrity_hash != confirmation.invocation_hash
                or (invocation.conversation_id, invocation.turn_id)
                != (attempt.conversation_id, attempt.turn_id)
                or (invocation.owner_id, invocation.trace_id) != (claim.actor_id, claim.trace_id)
                or (invocation.agent_version_id, invocation.agent_hash)
                != (claim.agent_version_id, claim.agent_hash)
                or invocation.capability not in claim.capabilities
            ):
                raise AgentError("agent_action_test_source_mismatch")
            previous = self.repository.delivery(claim_id)
            if previous is not None:
                self._current_delivery(claim, previous)
                return previous
        delivered = self.dispatcher.dispatch(invocation.id)
        if delivered.status != "success" or delivered.code is not None or delivered.outcome_unknown:
            raise AgentError("agent_action_test_delivery_unproven")
        forwarded = ConversationActionReceipt.model_validate(delivered.data)
        with (
            event_context(actor_id=claim.actor_id, actor_kind="human", trace_id=claim.trace_id),
            self.repository.transaction(),
        ):
            self.testing.admit(claim_id)
            current = self.execution.receipt(
                invocation.id,
                subject=Subject(claim.actor_id, SubjectKind.HUMAN),
                trace_id=claim.trace_id,
            )
            link = self.execution.repository.get(invocation.id)
            if (
                self.repository.confirmation(claim_id) != confirmation
                or self.testing.repository.attempt(claim_id) != attempt
                or self.actions.confirmations.repository.get(invocation.id) != invocation
                or forwarded.model_dump(exclude={"result": {"state"}})
                != current.model_dump(exclude={"result": {"state"}})
                or (delivered.execution_id, delivered.trace_id)
                != (invocation.execution_id, invocation.trace_id)
            ):
                raise AgentError("agent_action_test_source_mismatch")
            previous = self.repository.delivery(claim_id)
            if previous is not None:
                self._current_delivery(claim, previous)
                return previous
            delivery = AgentRuntimeActionDelivery(
                claim_id=claim.id,
                attempt_id=attempt.id,
                confirmation_hash=confirmation.integrity_hash,
                invocation_id=invocation.id,
                invocation_hash=invocation.integrity_hash,
                execution_link_id=link.id,
                execution_link_hash=link.integrity_hash,
                receipt=forwarded,
                receipt_hash=snapshot_hash(forwarded.model_dump(mode="json")),
                gateway_payload_sha256=self._gateway_payload,
                gateway_result_hash=snapshot_hash(delivered.model_dump(mode="json")),
                actor_id=claim.actor_id,
                trace_id=claim.trace_id,
                created_at=datetime.now(UTC),
                integrity_hash="0" * 64,
            )
            delivery = delivery.model_copy(
                update={"integrity_hash": snapshot_hash(delivery.model_dump(mode="json"))}
            )
            self.repository.add_delivery(delivery)
            return delivery

    def _attempt(self, claim: AgentRuntimeTestClaim) -> AgentRuntimeTestAttempt:
        previous = self.testing.repository.attempt(claim.id)
        if previous is not None:
            if previous.claim_hash != claim.integrity_hash:
                raise AgentError("agent_action_test_source_mismatch")
            return previous
        subject = Subject(claim.actor_id, SubjectKind.HUMAN)
        turns = self.actions.confirmations.routing.turns
        conversation = turns.conversations.create_test(
            ConversationRequest(
                configuration_id=claim.configuration_id,
                channel=claim.channel,
                title="Agent TEST Action scenario",
                idempotency_key=f"agent-test:{claim.id}",
            ),
            subject=subject,
            trace_id=claim.trace_id,
        )
        turn = turns.send(
            conversation.id,
            MessageRequest(
                expected_conversation_revision=conversation.revision,
                idempotency_key=f"agent-test:{claim.id}",
                text=claim.user_input,
            ),
            subject=subject,
            trace_id=claim.trace_id,
        )
        attempt = AgentRuntimeTestAttempt(
            id=uuid4(),
            claim_id=claim.id,
            claim_hash=claim.integrity_hash,
            conversation_id=conversation.id,
            turn_id=turn.id,
            actor_id=claim.actor_id,
            trace_id=claim.trace_id,
            created_at=datetime.now(UTC),
            integrity_hash="0" * 64,
        )
        attempt = attempt.model_copy(
            update={"integrity_hash": snapshot_hash(attempt.model_dump(mode="json"))}
        )
        self.testing.repository.add_attempt(attempt)
        return attempt

    def _current_delivery(
        self, claim: AgentRuntimeTestClaim, delivery: AgentRuntimeActionDelivery
    ) -> None:
        receipt = self.execution.receipt(
            delivery.invocation_id,
            subject=Subject(claim.actor_id, SubjectKind.HUMAN),
            trace_id=claim.trace_id,
        )
        link = self.execution.repository.get(delivery.invocation_id)
        if delivery.receipt.model_dump(exclude={"result": {"state"}}) != receipt.model_dump(
            exclude={"result": {"state"}}
        ) or (delivery.execution_link_id, delivery.execution_link_hash) != (
            link.id,
            link.integrity_hash,
        ):
            raise AgentError("agent_action_test_source_mismatch")
