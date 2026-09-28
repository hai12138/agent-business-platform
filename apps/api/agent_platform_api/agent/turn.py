from datetime import UTC, datetime
from uuid import UUID, uuid4

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.events.context import event_context

from .conversation import ConversationService
from .errors import AgentError
from .turn_domain import ConversationMessage, ConversationTurn, MessageRequest, TurnRepository


class ConversationTurns:
    """Messages are retained untrusted input, never commands or confirmed Human intent."""

    def __init__(self, repository: TurnRepository, conversations: ConversationService) -> None:
        self.repository, self.conversations = repository, conversations

    def send(
        self, conversation_id: UUID, request: MessageRequest, *, subject: Subject, trace_id: UUID
    ) -> ConversationTurn:
        request = MessageRequest.model_validate(request.model_dump())
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.repository.transaction(),
        ):
            conversation = self.conversations.get(
                conversation_id, subject=subject, trace_id=trace_id
            )
            if conversation.status != "active":
                raise AgentError("conversation_not_active")
            if conversation.revision != request.expected_conversation_revision:
                raise AgentError("conversation_revision_conflict")
            digest = snapshot_hash(request.model_dump(mode="json"))
            previous = self.repository.existing(conversation.id, request.idempotency_key)
            if previous is not None:
                if previous.input_hash != digest:
                    raise AgentError("turn_idempotency_conflict")
                return previous
            now = datetime.now(UTC)
            turn_id, message_id = uuid4(), uuid4()
            turn = ConversationTurn(
                id=turn_id,
                conversation_id=conversation.id,
                conversation_revision=conversation.revision,
                owner_id=conversation.owner_id,
                agent_version_id=conversation.agent_version_id,
                agent_hash=conversation.agent_hash,
                message_id=message_id,
                idempotency_key=request.idempotency_key,
                input_hash=digest,
                revision=1,
                trace_id=trace_id,
                created_at=now,
                updated_at=now,
            )
            message = ConversationMessage(
                id=message_id,
                conversation_id=conversation.id,
                turn_id=turn_id,
                owner_id=conversation.owner_id,
                text=request.text,
                created_at=now,
            )
            self.repository.accept(turn, message)
            return turn

    def get(
        self, conversation_id: UUID, turn_id: UUID, *, subject: Subject, trace_id: UUID
    ) -> ConversationTurn:
        with self.repository.transaction():
            conversation = self.conversations.get(
                conversation_id, subject=subject, trace_id=trace_id
            )
            turn = self.repository.get(turn_id)
            if (turn.conversation_id, turn.owner_id, turn.agent_version_id, turn.agent_hash) != (
                conversation.id,
                conversation.owner_id,
                conversation.agent_version_id,
                conversation.agent_hash,
            ):
                raise AccessDeniedError()
            return turn

    def messages(
        self,
        conversation_id: UUID,
        *,
        subject: Subject,
        trace_id: UUID,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[ConversationMessage, ...]:
        if not 1 <= limit <= 100 or offset < 0:
            raise AgentError("invalid_message_page")
        with self.repository.transaction():
            self.conversations.get(conversation_id, subject=subject, trace_id=trace_id)
            return self.repository.messages(conversation_id, limit, offset)

    def cancel(
        self,
        conversation_id: UUID,
        turn_id: UUID,
        expected: int,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> ConversationTurn:
        """Cancel the response attempt; never undo a Business effect or confirm another action."""
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.repository.transaction(),
        ):
            previous = self.get(conversation_id, turn_id, subject=subject, trace_id=trace_id)
            if previous.revision != expected:
                raise AgentError("turn_revision_conflict")
            if previous.status == "cancelled":
                return previous
            if previous.status not in ("accepted", "routing"):
                raise AgentError("turn_not_cancellable")
            changed = previous.model_copy(
                update={
                    "status": "cancelled",
                    "revision": expected + 1,
                    "trace_id": trace_id,
                    "updated_at": datetime.now(UTC),
                }
            )
            self.repository.save(changed, expected)
            return changed
