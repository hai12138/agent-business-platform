from psycopg.rows import dict_row

from agent_platform_api.events.facts import FactEvent

from .connection import platform_connection


class PostgresFactOutboxRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def events(self, *, after_sequence: int = 0, limit: int = 1000) -> tuple[FactEvent, ...]:
        if after_sequence < 0 or not 1 <= limit <= 1000:
            raise ValueError("invalid event page")
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            rows = connection.execute(
                """SELECT * FROM platform_fact.outbox WHERE sequence>%s
                ORDER BY sequence LIMIT %s""",
                (after_sequence, limit),
            ).fetchall()
        return tuple(FactEvent.model_validate(row) for row in rows)
