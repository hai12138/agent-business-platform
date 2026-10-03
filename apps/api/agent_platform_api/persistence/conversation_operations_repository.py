from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.operations import OperationReference

from .connection import platform_connection


class PostgresConversationOperationsRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self._dsn):
            yield

    def references(
        self, conversation_id: UUID, turn_id: UUID, limit: int, offset: int
    ) -> tuple[OperationReference, ...]:
        if not 1 <= limit <= 101 or offset < 0:
            raise AgentError("invalid_page")
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT kind,id FROM ("
                "SELECT 'action' AS kind,id FROM platform_agent.action_offers "
                "WHERE conversation_id=%s AND turn_id=%s UNION ALL "
                "SELECT 'query' AS kind,id FROM platform_agent.invocations "
                "WHERE conversation_id=%s AND turn_id=%s"
                ") operations ORDER BY kind,id LIMIT %s OFFSET %s",
                (conversation_id, turn_id, conversation_id, turn_id, limit, offset),
            ).fetchall()
        return tuple(OperationReference(kind=row[0], id=row[1]) for row in rows)
