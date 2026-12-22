"""Open the currently bound version, retaining the original Conversation on retries."""

import logging
from typing import Literal
from uuid import UUID

from pydantic import Field

from agent_platform_api.agent.conversation import ConversationService
from agent_platform_api.agent.conversation_domain import Conversation, ConversationRequest
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.publication import publication_resolution_cache
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import Definition
from agent_platform_api.environment import Environment
from agent_platform_api.request_scope import request_read_memo
from agent_platform_api.runtime.task_service import HumanTaskService

from .domain import Candidate, Channel, ReleaseError
from .service import ReleaseService

logger = logging.getLogger(__name__)


class RoutedConversationRequest(Definition):
    agent_id: UUID
    channel: Literal["web", "h5", "wechat"]
    title: str = Field(min_length=1, max_length=200)
    idempotency_key: str = Field(min_length=1, max_length=160, pattern=r"^[^\x00-\x1f]+$")
    # Compatibility for an existing TEST entry which has no release-center binding yet.
    # Once a binding exists, it alone selects the version; this never bypasses a paused route.
    fallback_configuration_id: UUID | None = None


class MyAgent(Definition):
    agent_id: UUID
    name: str
    description: str
    environment: Environment
    channel_id: UUID
    deployment_id: UUID
    configuration_id: UUID
    configuration_revision: int
    agent_version_id: UUID
    agent_hash: str


class WorkAgent(Definition):
    agent_id: UUID | None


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

    def released_candidate(self, channel: Channel, subject: Subject, trace: UUID) -> Candidate:
        """The one openability check: enabled, bound, audience member and a ready binding."""
        if (
            not channel.enabled
            or channel.deployment_id is None
            or (
                channel.configuration.audience_user_ids
                and subject.id not in channel.configuration.audience_user_ids
            )
        ):
            raise AccessDeniedError()
        deployment = self.releases.repository.deployment(channel.deployment_id)
        try:
            return self.releases.binding_ready(channel, deployment, subject, trace)
        except ReleaseError as error:
            raise AccessDeniedError() from error

    def work_agent(
        self,
        instance_id: UUID,
        channel: Literal["web", "h5"],
        subject: Subject,
        trace: UUID,
        human: HumanTaskService,
    ) -> UUID | None:
        """The first agent the caller can open (as in `my_agents`) that covers this instance's business version."""  # noqa: E501
        if subject.kind is not SubjectKind.HUMAN:
            raise AccessDeniedError()
        with human.runtime.transaction():
            instance = human.runtime.instance(instance_id)
            human.authorization.require_instance_read(subject, instance, trace)
        agents = self.conversations.entry.administration.agents
        for agent in self.my_agents(channel, subject, trace):
            version = agents.version(agent.agent_id, agent.agent_version_id)
            if any(
                (item.business_id, item.business_version_id)
                == (instance.business_id, instance.version_id)
                for item in version.capabilities
            ):
                return agent.agent_id
        return None

    def my_agents(
        self, channel_kind: Literal["web", "h5", "wechat"], subject: Subject, trace: UUID
    ) -> tuple[MyAgent, ...]:
        """Published agents this Human can open on a channel; self-scoped, TEST routing only."""
        if subject.kind is not SubjectKind.HUMAN:
            raise AccessDeniedError()
        found: dict[UUID, MyAgent] = {}
        with self.releases.repository.transaction():
            for offset in range(0, 1000, 100):
                ids = self.releases.repository.ids("channel", "TEST", 100, offset)
                for identifier in ids:
                    channel = self.releases.repository.channel(identifier)
                    if channel.configuration.settings.kind != channel_kind:
                        continue
                    try:
                        candidate = self.released_candidate(channel, subject, trace)
                    except (AccessDeniedError, ReleaseError) as error:
                        cause = error.__cause__ if error.__cause__ is not None else error
                        logger.warning(
                            "my-agents channel %s not openable: %s %s",
                            channel.id, type(cause).__name__, str(cause)[:80],
                        )  # fmt: skip
                        continue
                    version, configuration = (
                        candidate.source.version,
                        candidate.source.configuration,
                    )
                    try:  # the entry's people / role / audience checks apply on every channel
                        self.conversations.entry.require_entry(
                            configuration.id, channel_kind, subject=subject, trace_id=trace
                        )
                    except (AccessDeniedError, AgentError):
                        continue
                    found[channel.agent_id] = MyAgent(
                        agent_id=channel.agent_id,
                        name=version.configuration.name,
                        description=version.configuration.description,
                        environment=channel.environment,
                        channel_id=channel.id,
                        deployment_id=channel.deployment_id,  # type: ignore[arg-type]
                        configuration_id=configuration.id,
                        configuration_revision=configuration.revision,
                        agent_version_id=version.id,
                        agent_hash=version.integrity_hash,
                    )
                if len(ids) < 100:
                    break
        return tuple(sorted(found.values(), key=lambda item: item.name))

    def open(
        self, request: RoutedConversationRequest, subject: Subject, trace: UUID
    ) -> Conversation:
        if subject.kind is not SubjectKind.HUMAN:
            raise AccessDeniedError()
        with (
            self.releases.repository.transaction(),
            self.conversations.repository.transaction(),
            request_read_memo(),
            publication_resolution_cache(),
        ):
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
                candidate = self.released_candidate(channel, subject, trace)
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
