from pathlib import Path

import psycopg

from .migrations import MIGRATION_ROOT


class AgentRoutingFollowUpMigrationRunner:
    def __init__(self, dsn: str, migration_root: Path = MIGRATION_ROOT) -> None:
        self._dsn, self._root = dsn, migration_root

    def up(self) -> None:
        self._execute("0093_agent_routing_follow_ups.up.sql")

    def down(self) -> None:
        """Disposable fixture only; recorded follow-up rounds block this down."""
        self._execute("0093_agent_routing_follow_ups.down.sql")

    def is_applied(self) -> bool:
        with psycopg.connect(self._dsn) as connection:
            row = connection.execute(
                "SELECT to_regclass('platform_agent.routing_evaluation_follow_ups') IS NOT NULL"
            ).fetchone()
        return bool(row and row[0])

    def _execute(self, name: str) -> None:
        with psycopg.connect(self._dsn) as connection:
            connection.execute((self._root / name).read_text(encoding="utf-8"))
