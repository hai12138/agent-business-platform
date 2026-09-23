from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from psycopg.types.json import Jsonb

from agent_platform_api.capability.discovery import DiscoveryRun

from .connection import platform_connection


class PostgresDiscoveryRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self._dsn):
            yield

    def find(self, source_id: UUID, digest: str) -> DiscoveryRun | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                """SELECT payload FROM platform_integration.discovery_runs
                WHERE source_id=%s AND digest=%s""",
                (source_id, digest),
            ).fetchone()
        return DiscoveryRun.model_validate(row[0]) if row else None

    def save(self, run: DiscoveryRun) -> DiscoveryRun:
        run = DiscoveryRun.model_validate(run.model_dump(mode="json"))
        with platform_connection(self._dsn) as connection:
            connection.execute(
                """INSERT INTO platform_integration.discovery_runs (id,source_id,digest,payload)
                VALUES (%s,%s,%s,%s)""",
                (run.id, run.source_id, run.digest, Jsonb(run.model_dump(mode="json"))),
            )
            connection.execute(
                "INSERT INTO platform_integration.discovery_outbox (id,payload) VALUES (%s,%s)",
                (run.id, Jsonb(run.model_dump(mode="json"))),
            )
        return run

    def history(self, source_id: UUID) -> tuple[DiscoveryRun, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                """SELECT payload FROM platform_integration.discovery_runs
                WHERE source_id=%s ORDER BY sequence""",
                (source_id,),
            ).fetchall()
        return tuple(DiscoveryRun.model_validate(row[0]) for row in rows)
