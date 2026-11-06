"""Open the currently bound version, retaining the original Conversation on retries."""

from typing import Literal
from uuid import UUID

from pydantic import Field

from agent_platform_api.agent.conversation import ConversationService
from agent_platform_api.agent.conversation_domain import Conversation, ConversationRequest
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import Definition

from .domain import ReleaseError
from .service import ReleaseService


class RoutedConversationRequest(Definition):
    agent_id: UUID
    channel: Literal["web", "h5"]
    title: str = Field(min_length=1, max_length=200)
    idempotency_key: str = Field(min_length=1, max_length=160, pattern=r"^[^\x00-\x1f]+$")
    # Compatibility for an existing TEST entry which has no release-center binding yet.
    # Once a binding exists, it alone selects the version; this never bypasses a paused route.
    fallback_configuration_id: UUID | None = None


class ReleasedConversationService:
    def __init__(self, releases: ReleaseService, conversations: ConversationService) -> None:
        self.releases, self.conversations = releases, conversations

    def recover(self, key: str, subject: Subject, trace: UUID) -> Conversation:
        if subject.kind is not SubjectKind.HUMAN:
            raise AccessDeniedError()
        with self.conversations.repository.transaction():
            original = self.conversations.repository.existing(subject.id, key)
            if original is None or original.mode != "runtime":
                raise AgentError("conversation_not_found")
            return self.conversations.get(original.id, subject=subject, trace_id=trace)

    def open(
        self, request: RoutedConversationRequest, subject: Subject, trace: UUID
    ) -> Conversation:
        if subject.kind is not SubjectKind.HUMAN:
            raise AccessDeniedError()
        with self.releases.repository.transaction(), self.conversations.repository.transaction():
            original = self.conversations.repository.existing(subject.id, request.idempotency_key)
            if original is not None:
                # Current owner/entry/knowledge authority still applies after a route rollback.
                # Recovery must precede new-admission checks: a paused route preserves history.
                original = self.recover(request.idempotency_key, subject, trace)
                if (original.agent_id, original.channel, original.title) != (
                    request.agent_id,
                    request.channel,
                    request.title,
                ):
                    raise AgentError("conversation_idempotency_conflict")
                return original
            channel = self.releases.repository.binding(request.agent_id, "TEST", request.channel)
            if channel is None:
                configuration_id = request.fallback_configuration_id
                if configuration_id is None:
                    raise AccessDeniedError()
            else:
                if (
                    not channel.enabled
                    or channel.deployment_id is None
                    or subject.id not in channel.configuration.audience_user_ids
                ):
                    raise AccessDeniedError()
                deployment = self.releases.repository.deployment(channel.deployment_id)
                try:
                    candidate = self.releases.binding_ready(channel, deployment, subject, trace)
                except ReleaseError as error:
                    raise AccessDeniedError() from error
                configuration_id = candidate.source.configuration.id
            entry = self.conversations.entry.require_entry(
                configuration_id, request.channel, subject=subject, trace_id=trace
            )
            if (
                entry.version.agent_id != request.agent_id
                or entry.configuration.environment != "TEST"
            ):
                raise AccessDeniedError()
            # create() repeats the live release check and commits the existing source/hash/event
            # schema. No new routing ledger, model work, task or alternate Conversation is made.
            return self.conversations.create(
                ConversationRequest(
                    configuration_id=configuration_id,
                    channel=request.channel,
                    title=request.title,
                    idempotency_key=request.idempotency_key,
                ),
                subject=subject,
                trace_id=trace,
            )
