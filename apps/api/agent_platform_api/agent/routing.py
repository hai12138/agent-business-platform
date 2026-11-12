"""One durable response attempt per accepted Turn; no Business command dispatch."""

from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid4

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.events.context import event_context
from agent_platform_api.persistence.connection import (
    platform_shared_latch,
    require_standalone_dispatch,
)

from .context import LayeredContext
from .errors import AgentError
from .intent_workload import routing_workload
from .router import AgentRouter, IntentClassification
from .routing_domain import AssistantResponse, RoutingClaim, RoutingRepository
from .turn import ConversationTurns

_RESPONSE_TEXT = {
    "single_match": "已识别可用能力；尚未执行业务操作。",
    "ambiguous": "匹配到多个可用能力，请选择；尚未执行业务操作。",
    "no_match": "当前没有匹配的可用能力，请补充你的需求。",
    "clarification_required": "请补充信息后再继续；尚未执行业务操作。",
}


class ConversationRouting:
    def __init__(
        self,
        repository: RoutingRepository,
        turns: ConversationTurns,
        router: AgentRouter,
        *,
        model_evidence: Literal["test_adapter", "real_provider"],
        read_latch: Literal["exclusive", "shared"] = "exclusive",
    ) -> None:
        self.repository, self.turns, self.router = repository, turns, router
        self.model_evidence = model_evidence
        # "shared" (evaluation worker only): read-only context building holds the security latch
        # shared like HTTP GETs; every write keeps its own exclusive transaction and checks.
        self.read_latch = read_latch

    def _context_under_shared_latch(
        self, conversation_id: UUID, text: str, subject: Subject, trace_id: UUID, *, cached: bool
    ) -> LayeredContext:
        # No outer transaction: every service call inside prepare() is its own short shared-latch
        # transaction, so the latch is released between calls instead of held for the whole build.
        with platform_shared_latch():
            return self.router.prepare(
                conversation_id,
                text,
                subject=subject,
                trace_id=trace_id,
                capability_cache=self.router.capability_cache if cached else None,
                short_transactions=True,
            )

    def run(self, turn_id: UUID) -> AssistantResponse:
        """Trusted worker: derive owner/input from storage; never accept uploaded model output."""
        require_standalone_dispatch()
        prebuilt: LayeredContext | None = None
        if self.read_latch == "shared":
            with platform_shared_latch(), self.repository.transaction():
                early = self.turns.repository.get(turn_id)
                early_text = (
                    self.turns.repository.message(early.message_id).text
                    if early.status == "accepted"
                    else None
                )
            if early_text is not None:
                prebuilt = self._context_under_shared_latch(
                    early.conversation_id,
                    early_text,
                    Subject(early.owner_id, SubjectKind.HUMAN),
                    early.trace_id,
                    cached=True,
                )
        with self.repository.transaction():
            accepted = self.turns.repository.get(turn_id)
            subject = Subject(accepted.owner_id, SubjectKind.HUMAN)
            if accepted.status == "completed":
                return self.get(
                    accepted.conversation_id, turn_id, subject=subject, trace_id=accepted.trace_id
                )
            if accepted.status != "accepted" or self.repository.claim_for_turn(turn_id) is not None:
                raise AgentError("routing_already_claimed")
            conversation = self.turns.conversations.get(
                accepted.conversation_id, subject=subject, trace_id=accepted.trace_id
            )
            self.turns.get(conversation.id, turn_id, subject=subject, trace_id=accepted.trace_id)
            if conversation.revision != accepted.conversation_revision:
                raise AgentError("conversation_revision_conflict")
            message = self.turns.repository.message(accepted.message_id)
            context = (
                prebuilt
                if prebuilt is not None
                else self.router.prepare(
                    conversation.id,
                    message.text,
                    subject=subject,
                    trace_id=accepted.trace_id,
                    capability_cache=self.router.capability_cache,
                )
            )
            now = datetime.now(UTC)
            claim = RoutingClaim(
                id=uuid4(),
                turn_id=turn_id,
                conversation_id=conversation.id,
                owner_id=subject.id,
                agent_version_id=accepted.agent_version_id,
                agent_hash=accepted.agent_hash,
                message_id=message.id,
                input_hash=accepted.input_hash,
                context_hash=snapshot_hash(context.model_dump(mode="json")),
                allowed=tuple(item.reference for item in context.layers[2].items),
                evidence_kind=self.model_evidence,
                trace_id=accepted.trace_id,
                created_at=now,
                integrity_hash="0" * 64,
            )
            claim = claim.model_copy(
                update={"integrity_hash": snapshot_hash(claim.model_dump(mode="json"))}
            )
            routing = accepted.model_copy(
                update={"status": "routing", "revision": 2, "updated_at": now}
            )
            self.turns.repository.save(routing, accepted.revision)
            self.repository.add_claim(claim)
        # No platform transaction/security latch spans model latency. A prior durable claim
        # prevents a second worker silently repeating a potentially billed request.
        try:
            # Source text stays on-platform. Online search may use its own bounded embedding
            # budget; a proven quote does not call the Agent intent model.
            knowledge_text = self.router.knowledge_answer(
                context, subject=subject, trace_id=claim.trace_id
            )
            with routing_workload(claim):
                classification = (
                    IntentClassification()
                    if knowledge_text is not None
                    else self.router.classify(context)
                )
            reply_context: LayeredContext | None = None
            if (
                self.read_latch == "shared"
                and (knowledge_text is not None or classification.dialogue_reply is not None)
                and not classification.matching_publication_ids
                and not classification.clarification
            ):
                reply_context = self._context_under_shared_latch(
                    conversation.id, message.text, subject, claim.trace_id, cached=False
                )
            clarification_context: LayeredContext | None = None
            if self.read_latch == "shared" and classification.clarification:
                # The clarification rule needs the full current set; build it under the shared
                # latch right before the write transaction instead of inside it.
                clarification_context = self._context_under_shared_latch(
                    conversation.id, message.text, subject, claim.trace_id, cached=False
                )
            with (
                event_context(actor_id=subject.id, actor_kind="human", trace_id=claim.trace_id),
                self.repository.transaction(),
            ):
                current = self.turns.repository.get(turn_id)
                if current.status == "cancelled":
                    raise AgentError("turn_cancelled")
                if current != routing or self.repository.claim_for_turn(turn_id) != claim:
                    raise AgentError("routing_claim_conflict")
                current_conversation = self.turns.conversations.get(
                    conversation.id, subject=subject, trace_id=claim.trace_id
                )
                if current_conversation.revision != accepted.conversation_revision:
                    raise AgentError("conversation_revision_conflict")
                decision = self.router.complete(
                    conversation.id,
                    message.text,
                    context,
                    classification,
                    subject=subject,
                    trace_id=claim.trace_id,
                    current_context=clarification_context,
                )
                text = _RESPONSE_TEXT[decision.outcome]
                if decision.outcome == "no_match":
                    # Re-resolve source and current authority before retaining any free text.
                    uses_context = (
                        knowledge_text is not None or classification.dialogue_reply is not None
                    )
                    if reply_context is not None:
                        current_context = reply_context
                    elif self.read_latch == "shared" and not uses_context:
                        # Nothing below reads it; do not rebuild the context under the write latch.
                        current_context = None
                    else:
                        current_context = self.router.prepare(
                            conversation.id, message.text, subject=subject, trace_id=claim.trace_id
                        )
                    if knowledge_text is not None:
                        assert current_context is not None
                        text = (
                            self.router.knowledge_answer(
                                current_context, subject=subject, trace_id=claim.trace_id
                            )
                            or text
                        )
                    elif classification.dialogue_reply is not None:
                        assert current_context is not None
                        visible = {item.reference for item in current_context.layers[2].items}
                        if all(reference in visible for reference in claim.allowed):
                            text = classification.dialogue_reply
                now = datetime.now(UTC)
                response = AssistantResponse(
                    id=uuid4(),
                    claim_id=claim.id,
                    turn_id=turn_id,
                    conversation_id=conversation.id,
                    owner_id=subject.id,
                    decision=decision,
                    text=text,
                    evidence_kind=claim.evidence_kind,
                    created_at=now,
                    integrity_hash="0" * 64,
                )
                response = response.model_copy(
                    update={"integrity_hash": snapshot_hash(response.model_dump(mode="json"))}
                )
                completed = routing.model_copy(
                    update={"status": "completed", "revision": 3, "updated_at": now}
                )
                self.turns.repository.save(completed, routing.revision)
                self.repository.add_response(response)
                return response
        except Exception:
            # Record a technical failed attempt without retaining provider exception text.
            # A cancellation that won during model latency must stay cancelled.
            with self.repository.transaction():
                current = self.turns.repository.get(turn_id)
                if current.status == "routing":
                    self.turns.repository.save(
                        current.model_copy(
                            update={
                                "status": "failed",
                                "revision": current.revision + 1,
                                "updated_at": datetime.now(UTC),
                            }
                        ),
                        current.revision,
                    )
            raise

    def get(
        self, conversation_id: UUID, turn_id: UUID, *, subject: Subject, trace_id: UUID
    ) -> AssistantResponse:
        with self.repository.transaction():
            turn = self.turns.get(conversation_id, turn_id, subject=subject, trace_id=trace_id)
            response = self.repository.response(turn_id)
            if turn.status != "completed" or response is None:
                raise AgentError("routing_response_unavailable")
            message = self.turns.repository.message(turn.message_id)
            current = self.router.prepare(
                conversation_id,
                message.text,
                subject=subject,
                trace_id=trace_id,
                require_active=False,
            )
            claim = self.repository.claim_for_turn(turn_id)
            if claim is None:
                raise AgentError("routing_integrity_conflict")
            # Model text can refer to any presented candidate, not only selected choices.
            # Retained history is not permission to reveal a now-revoked model context.
            visible = {item.reference for item in current.layers[2].items}
            if any(reference not in visible for reference in claim.allowed):
                raise AccessDeniedError()
            return response
