"""Visitor conversations: a public link, a signed cookie, and the tenant's system visitor user."""

from __future__ import annotations

import hashlib
import hmac
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from uuid import UUID, uuid4

from agent_platform_api.agent.conversation import ConversationService
from agent_platform_api.agent.conversation_domain import Conversation, ConversationRequest
from agent_platform_api.agent.domain import AgentVersion
from agent_platform_api.agent.entry_domain import AgentRuntimeConfiguration
from agent_platform_api.agent.turn import ConversationTurns
from agent_platform_api.agent.turn_domain import (
    ConversationMessage,
    ConversationTurn,
    MessageRequest,
)
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.persistence.content_repository import PostgresContentRepository
from agent_platform_api.release_governance.service import ReleaseService

from .eligibility import ineligible_code
from .repository import PostgresVisitorRepository
from .scope import VisitorGrant, visitor_scope


class LinkUnavailable(Exception):
    """Unknown link (404) or a link that is currently not usable (403, generic)."""

    def __init__(self, known: bool) -> None:
        super().__init__("link_unavailable")
        self.known = known


class NotYourConversation(Exception):
    pass


class VisitorService:
    def __init__(
        self,
        access: AccessApplication,
        releases: ReleaseService,
        conversations: ConversationService,
        turns: ConversationTurns,
        repository: PostgresVisitorRepository,
        content: PostgresContentRepository,
        salt: bytes,
    ) -> None:
        self.access, self.releases = access, releases
        self.conversations, self.turns = conversations, turns
        self.repository, self.content, self.salt = repository, content, salt

    # -- eligibility (shared with the entry service) --------------------------------------------
    def policy(self, version: AgentVersion) -> str | None:
        references = tuple(r.resource_id for r in version.configuration.extra_knowledge)
        return ineligible_code(version.configuration, self.content.public_assets(references))

    def ip_hash(self, address: str) -> str:
        return hmac.new(self.salt, address.encode(), hashlib.sha256).hexdigest()

    # -- link resolution ------------------------------------------------------------------------
    def resolve(
        self, link: UUID
    ) -> tuple[AgentRuntimeConfiguration, VisitorGrant, str, AgentVersion]:
        """The public entry behind a link, or LinkUnavailable. Re-evaluated on every call."""
        repository = self.releases.repository
        with repository.transaction():
            try:
                channel = repository.channel(link)
            except Exception:  # noqa: BLE001 -- any lookup failure is an unknown link
                raise LinkUnavailable(False) from None
            settings = channel.configuration.settings
            if getattr(settings, "audience", "entry") != "visitor" or settings.kind not in (
                "web",
                "h5",
            ):
                raise LinkUnavailable(False)
            if not channel.enabled or channel.deployment_id is None:
                raise LinkUnavailable(True)
            deployment = repository.deployment(channel.deployment_id)
            candidate = repository.candidate(deployment.candidate_id)
            configuration = candidate.source.configuration
            version = candidate.source.version
            tenant = self.access.directory.agent_tenant(channel.agent_id)
            if (
                tenant is None
                or deployment.state != "active"
                or not configuration.policy.public_visitor
                or self.policy(version) is not None
            ):
                raise LinkUnavailable(True)
        user = self.repository.system_user(tenant)
        return configuration, VisitorGrant(tenant, user, link), settings.kind, version

    @contextmanager
    def acting(self, grant: VisitorGrant) -> Iterator[Subject]:
        subject = Subject(id=grant.user, kind=SubjectKind.HUMAN)
        with self.access.acting_as(subject), visitor_scope(grant):
            yield subject

    @contextmanager
    def turn_scope(self, turn_id: UUID) -> Iterator[None]:
        """Worker side: the visitor scope for a stored turn, re-evaluated now (link enabled,
        entry public, version eligible), never taken from a request."""
        link = self.repository.link_for_turn(turn_id)
        if link is None:
            yield
            return
        _, grant, _, _ = self.resolve(link)
        with visitor_scope(grant):
            yield

    # -- operations -----------------------------------------------------------------------------
    def describe(self, link: UUID) -> dict[str, str]:
        _, _, _, version = self.resolve(link)
        return {
            "name": version.configuration.name,
            "description": version.configuration.description,
        }

    def register(self, link: UUID, visitor: UUID, address: str) -> None:
        _, grant, _, _ = self.resolve(link)
        self.repository.touch(visitor, grant.tenant, self.ip_hash(address))

    def open_conversation(
        self, link: UUID, visitor: UUID, address: str, title: str
    ) -> Conversation:
        configuration, grant, channel, _ = self.resolve(link)
        self.repository.touch(visitor, grant.tenant, self.ip_hash(address))
        with self.acting(grant) as subject:
            conversation = self.conversations.create(
                ConversationRequest(
                    configuration_id=configuration.id,
                    channel=channel,  # type: ignore[arg-type]
                    title=title,
                    idempotency_key=str(uuid4()),
                ),
                subject=subject,
                trace_id=uuid4(),
            )
        self.repository.link_conversation(visitor, conversation.id, link)
        return conversation

    def _own(self, link: UUID, visitor: UUID, conversation: UUID) -> VisitorGrant:
        _, grant, _, _ = self.resolve(link)
        if not self.repository.owns(visitor, conversation, link):
            raise NotYourConversation()
        return grant

    def conversation(self, link: UUID, visitor: UUID, conversation: UUID) -> Conversation:
        grant = self._own(link, visitor, conversation)
        with self.acting(grant) as subject:
            return self.conversations.get(conversation, subject=subject, trace_id=uuid4())

    def send(
        self, link: UUID, visitor: UUID, conversation: UUID, request: MessageRequest
    ) -> ConversationTurn:
        grant = self._own(link, visitor, conversation)
        with self.acting(grant) as subject:
            return self.turns.send(conversation, request, subject=subject, trace_id=uuid4())

    def messages(
        self, link: UUID, visitor: UUID, conversation: UUID, limit: int, offset: int
    ) -> tuple[ConversationMessage, ...]:
        grant = self._own(link, visitor, conversation)
        with self.acting(grant) as subject:
            return self.turns.messages(
                conversation, subject=subject, trace_id=uuid4(), limit=limit, offset=offset
            )

    def turn(self, link: UUID, visitor: UUID, conversation: UUID, turn: UUID) -> ConversationTurn:
        grant = self._own(link, visitor, conversation)
        with self.acting(grant) as subject:
            return self.turns.get(conversation, turn, subject=subject, trace_id=uuid4())

    def session(
        self, link: UUID, visitor: UUID, conversation: UUID, turn: UUID, reader: Any
    ) -> dict[str, Any]:
        grant = self._own(link, visitor, conversation)
        with self.acting(grant) as subject:
            view: dict[str, Any] = reader.view(
                conversation, turn, subject=subject, trace_id=uuid4()
            )
            return view

    def stream_ticket(
        self, link: UUID, visitor: UUID, conversation: UUID, turn: UUID, reader: Any, hub: Any
    ) -> str:
        grant = self._own(link, visitor, conversation)
        with self.acting(grant) as subject:
            reader.view(conversation, turn, subject=subject, trace_id=uuid4())
            ticket: str = hub.tickets.issue(subject.id, conversation, turn)
            return ticket
