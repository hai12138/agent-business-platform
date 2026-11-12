"""Owner-only read of one DSH agent-session turn."""

from typing import Any
from uuid import UUID

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.persistence.agent_session_repository import PostgresAgentSessionRepository

from .turn import ConversationTurns


class AgentSessionReader:
    def __init__(
        self, turns: ConversationTurns, repository: PostgresAgentSessionRepository
    ) -> None:
        self.turns, self.repository = turns, repository

    def view(
        self, conversation_id: UUID, turn_id: UUID, *, subject: Subject, trace_id: UUID
    ) -> dict[str, Any]:
        # The turn service enforces the current owner/entry check before any record is read.
        self.turns.get(conversation_id, turn_id, subject=subject, trace_id=trace_id)
        return self.repository.view(turn_id) or {"is_session": False, "items": []}
