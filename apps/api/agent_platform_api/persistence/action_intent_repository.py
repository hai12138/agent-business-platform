from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from psycopg.types.json import Jsonb

from agent_platform_api.agent.action_intents import ActionIntent
from agent_platform_api.agent.errors import PublicationError

from .connection import platform_connection
from .publication_repository import PostgresPublicationRepository


class PostgresActionIntentRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self._dsn):
            yield

    def get(self, identifier: UUID) -> ActionIntent:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload FROM platform_publication.action_intents WHERE id=%s", (identifier,)
            ).fetchone()
        if row is None:
            raise PublicationError("action_intent_not_found")
        return ActionIntent.model_validate(row[0])

    def find(self, actor_id: UUID, key: str) -> ActionIntent | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload FROM platform_publication.action_intents "
                "WHERE actor_id=%s AND key=%s",
                (actor_id, key),
            ).fetchone()
        return ActionIntent.model_validate(row[0]) if row else None

    def add(self, intent: ActionIntent) -> None:
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_publication.action_intents "
                "(id,candidate_id,digest,actor_id,command_id,key,payload) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (
                    intent.id,
                    intent.candidate_id,
                    intent.digest,
                    intent.actor_id,
                    intent.command_id,
                    intent.input.idempotency_key,
                    Jsonb(intent.model_dump(mode="json")),
                ),
            )
            PostgresPublicationRepository(self._dsn).record_event(
                intent.candidate_id, "action.test_requested", intent.actor_id, intent.trace_id
            )
