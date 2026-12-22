from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid4

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.events.context import event_context
from agent_platform_api.request_scope import request_read_memo

from .conversation_domain import Conversation, ConversationRepository, ConversationRequest
from .entry import AgentEntryService
from .entry_domain import AgentEntryContext
from .errors import AgentError
from .publication import publication_resolution_cache


class ConversationService:
    """Owner-bound history; current entry never derives authority from an old snapshot."""

    def __init__(self, repository: ConversationRepository, entry: AgentEntryService) -> None:
        self.repository, self.entry = repository, entry

    def create(
        self, request: ConversationRequest, *, subject: Subject, trace_id: UUID
    ) -> Conversation:
        return self._create(request, "runtime", subject, trace_id)

    def create_test(
        self, request: ConversationRequest, *, subject: Subject, trace_id: UUID
    ) -> Conversation:
        """Explicit TEST administration, not fallback when normal availability denies."""
        return self._create(request, "candidate_test", subject, trace_id)

    def _create(
        self,
        request: ConversationRequest,
        mode: Literal["candidate_test", "runtime"],
        subject: Subject,
        trace_id: UUID,
    ) -> Conversation:
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.repository.transaction(),
        ):
            admission = self._entry(
                request.configuration_id, request.channel, mode, subject, trace_id
            )
            request_hash = snapshot_hash({"request": request.model_dump(mode="json"), "mode": mode})
            previous = self.repository.existing(subject.id, request.idempotency_key)
            if previous is not None:
                if previous.request_hash != request_hash:
                    raise AgentError("conversation_idempotency_conflict")
                return self.get(previous.id, subject=subject, trace_id=trace_id)
            if mode == "runtime":
                self.entry.require_new_admission(admission, subject, trace_id)
            now = datetime.now(UTC)
            conversation = Conversation(
                id=uuid4(),
                owner_id=subject.id,
                agent_id=admission.version.agent_id,
                agent_version_id=admission.version.id,
                agent_hash=admission.version.integrity_hash,
                configuration_id=admission.configuration.id,
                entry_revision=admission.configuration.revision,
                entry_digest=admission.configuration.digest,
                mode=mode,
                channel=admission.channel,
                title=request.title,
                idempotency_key=request.idempotency_key,
                request_hash=request_hash,
                revision=1,
                trace_id=trace_id,
                created_at=now,
                updated_at=now,
            )
            self.repository.save(conversation, 0)
            return conversation

    def get(self, identifier: UUID, *, subject: Subject, trace_id: UUID) -> Conversation:
        with self.repository.transaction(), request_read_memo(), publication_resolution_cache():
            conversation = self.repository.get(identifier)
            self._authorize(conversation, subject, trace_id)
            return conversation

    def list_owned(
        self,
        *,
        subject: Subject,
        trace_id: UUID,
        include_archived: bool = False,
        limit: int = 100,
        offset: int = 0,
        agent_id: UUID | None = None,
        mode: str | None = None,
        newest: bool = False,
        channels: tuple[str, ...] | None = None,
    ) -> tuple[Conversation, ...]:
        if (
            not 1 <= limit <= 100
            or offset < 0
            or mode not in (None, "runtime", "candidate_test")
            or (channels is not None and not set(channels) <= {"web", "h5", "wechat"})
        ):
            raise AgentError("invalid_conversation_page")
        with (
            self.repository.transaction(),
            request_read_memo(),
            publication_resolution_cache(),
        ):
            principal = self.entry.administration.authority.directory.principal(subject)
            if (
                subject.kind is not SubjectKind.HUMAN
                or not principal.enabled
                or not principal.facts_complete
            ):
                raise AccessDeniedError()
            rows = self.repository.list_owned(
                subject.id, include_archived, limit, offset, agent_id, mode, newest, channels
            )
            permitted = []
            for row in rows:
                try:
                    self._authorize(row, subject, trace_id)
                except AccessDeniedError:
                    continue
                permitted.append(row)
            return tuple(permitted)

    def history(
        self, identifier: UUID, *, subject: Subject, trace_id: UUID
    ) -> tuple[Conversation, ...]:
        with self.repository.transaction():
            self.get(identifier, subject=subject, trace_id=trace_id)
            return self.repository.history(identifier)

    def archive(
        self, identifier: UUID, expected: int, *, subject: Subject, trace_id: UUID
    ) -> Conversation:
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.repository.transaction(),
        ):
            previous = self.get(identifier, subject=subject, trace_id=trace_id)
            if previous.revision != expected:
                raise AgentError("conversation_revision_conflict")
            if previous.status == "archived":
                return previous
            changed = previous.model_copy(
                update={
                    "status": "archived",
                    "revision": expected + 1,
                    "updated_at": datetime.now(UTC),
                    "trace_id": trace_id,
                }
            )
            self.repository.save(changed, expected)
            return changed

    def _authorize(
        self, conversation: Conversation, subject: Subject, trace_id: UUID
    ) -> AgentEntryContext:
        if subject.kind is not SubjectKind.HUMAN or conversation.owner_id != subject.id:
            raise AccessDeniedError()
        admission = self._entry(
            conversation.configuration_id,
            conversation.channel,
            conversation.mode,
            subject,
            trace_id,
        )
        if (admission.version.agent_id, admission.version.id, admission.version.integrity_hash) != (
            conversation.agent_id,
            conversation.agent_version_id,
            conversation.agent_hash,
        ):
            raise AccessDeniedError()
        return admission

    def _entry(
        self,
        configuration_id: UUID,
        channel: str,
        mode: Literal["candidate_test", "runtime"],
        subject: Subject,
        trace_id: UUID,
    ) -> AgentEntryContext:
        if mode == "candidate_test":
            return self.entry.require_test_entry(
                configuration_id, channel, subject=subject, trace_id=trace_id
            )
        return self.entry.require_entry(
            configuration_id, channel, subject=subject, trace_id=trace_id
        )
