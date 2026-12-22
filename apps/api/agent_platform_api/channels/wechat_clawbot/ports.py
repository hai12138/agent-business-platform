"""The platform services behind the bridge, each call made as the bound human for a short time."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

from agent_platform_api.agent.action_confirmation_domain import ActionConfirmationRequest
from agent_platform_api.agent.turn_domain import MessageRequest
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.release_governance.routing import (
    ReleasedConversationService,
    RoutedConversationRequest,
)

from .bridge import CHANNEL


class PlatformPorts:
    def __init__(self, state: Any, access: AccessApplication) -> None:
        self._state, self._access = state, access

    def _released(self) -> ReleasedConversationService:
        return ReleasedConversationService(
            self._state.release_service, self._state.agent_runtime_services.conversations
        )

    def owner_enabled(self, user_id: UUID) -> bool:
        principal = self._access.directory.principal(Subject(user_id, SubjectKind.HUMAN))
        return bool(principal.enabled and principal.facts_complete)

    def agents(self, subject: Subject) -> list[tuple[UUID, str]]:
        with self._access.acting_as(subject):
            found = self._released().my_agents(CHANNEL, subject, uuid4())  # type: ignore[arg-type]
        return [(item.agent_id, item.name) for item in found]

    def open_conversation(self, agent_id: UUID, key: str, subject: Subject) -> Any:
        request = RoutedConversationRequest(
            agent_id=agent_id,
            channel=CHANNEL,  # type: ignore[arg-type]
            title="微信对话",
            idempotency_key=key,
        )
        with self._access.acting_as(subject):
            return self._released().open(request, subject, uuid4())

    def conversation(self, conversation_id: UUID, subject: Subject) -> Any:
        with self._access.acting_as(subject):
            return self._state.agent_runtime_services.conversations.get(
                conversation_id, subject=subject, trace_id=uuid4()
            )

    def send(
        self, conversation_id: UUID, text: str, revision: int, key: str, subject: Subject
    ) -> Any:
        request = MessageRequest(
            expected_conversation_revision=revision, idempotency_key=key, text=text
        )
        with self._access.acting_as(subject):
            return self._state.conversation_turns.send(
                conversation_id, request, subject=subject, trace_id=uuid4()
            )

    def turn(self, conversation_id: UUID, turn_id: UUID, subject: Subject) -> Any:
        with self._access.acting_as(subject):
            return self._state.conversation_turns.get(
                conversation_id, turn_id, subject=subject, trace_id=uuid4()
            )

    def session(self, conversation_id: UUID, turn_id: UUID, subject: Subject) -> dict[str, Any]:
        with self._access.acting_as(subject):
            view = self._state.agent_session_reader.view(
                conversation_id, turn_id, subject=subject, trace_id=uuid4()
            )
        return dict(view)

    def offer(self, offer_id: UUID, subject: Subject) -> Any:
        with self._access.acting_as(subject):
            return self._state.conversation_actions.read_offer(
                offer_id, subject=subject, trace_id=uuid4()
            )

    def offer_display(self, offer_id: UUID, subject: Subject) -> dict[str, dict[str, str | None]]:
        with self._access.acting_as(subject):
            return dict(
                self._state.conversation_actions.offer_display(
                    offer_id, subject=subject, trace_id=uuid4()
                )
            )

    def offer_summary(self, offer_id: UUID, subject: Subject) -> list[tuple[str, str]]:
        with self._access.acting_as(subject):
            return list(
                self._state.conversation_actions.offer_egress_summary(
                    offer_id, subject=subject, trace_id=uuid4()
                )
            )

    def confirm(self, offer: Any, revision: int, key: str, subject: Subject) -> Any:
        request = ActionConfirmationRequest(
            offer_hash=offer.integrity_hash,
            expected_conversation_revision=revision,
            confirmed=True,
            idempotency_key=key,
        )
        with self._access.acting_as(subject):
            return self._state.conversation_actions.confirm(
                offer.id, request, subject=subject, trace_id=uuid4()
            )

    def receipt(self, invocation_id: UUID, subject: Subject) -> Any:
        with self._access.acting_as(subject):
            return self._state.conversation_action_execution.receipt(
                invocation_id, subject=subject, trace_id=uuid4()
            )
