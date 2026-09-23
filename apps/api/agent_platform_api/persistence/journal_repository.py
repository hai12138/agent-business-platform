from psycopg.types.json import Jsonb

from agent_platform_api.capability.errors import CapabilityConflict
from agent_platform_api.events.delivery import EventEnvelope

from .connection import platform_connection


class PostgresEventJournalRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def record(self, event: EventEnvelope) -> None:
        event = EventEnvelope.model_validate(event.model_dump(mode="json"))
        with platform_connection(self._dsn) as connection:
            connection.execute(
                """INSERT INTO platform_event_journal.entries (stream,event_id,payload)
                VALUES (%s,%s,%s) ON CONFLICT (stream,event_id) DO NOTHING""",
                (event.stream, event.id, Jsonb(event.model_dump(mode="json"))),
            )
            row = connection.execute(
                "SELECT payload FROM platform_event_journal.entries "
                "WHERE stream=%s AND event_id=%s",
                (event.stream, event.id),
            ).fetchone()
            if row is None or EventEnvelope.model_validate(row[0]) != event:
                raise CapabilityConflict("event_identity_conflict")

    def events(self) -> tuple[EventEnvelope, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT payload FROM platform_event_journal.entries ORDER BY sequence",
            ).fetchall()
        return tuple(EventEnvelope.model_validate(row[0]) for row in rows)
