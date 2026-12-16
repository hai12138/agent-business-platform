from pathlib import Path

import psycopg

from .migrations import MIGRATION_ROOT


class AgentMigrationRunner:
    def __init__(self, dsn: str, migration_root: Path = MIGRATION_ROOT) -> None:
        self._dsn, self._root = dsn, migration_root

    def up(self) -> None:
        self._execute("0031_agent_assembly.up.sql")
        self._deletions(
            "CREATE TABLE IF NOT EXISTS platform_agent.deletions ("
            "agent_id uuid PRIMARY KEY "
            "REFERENCES platform_agent.agents(id) ON DELETE RESTRICT, "
            "actor_id uuid NOT NULL, trace_id uuid NOT NULL, "
            "deleted_at timestamptz NOT NULL DEFAULT now())"
        )

    def down(self) -> None:
        """Disposable fixture only; operational rollback retains Agent versions and history."""
        self._deletions("DROP TABLE IF EXISTS platform_agent.deletions")
        self._execute("0031_agent_assembly.down.sql")

    def _deletions(self, statement: str) -> None:
        """Fixture stand-in for migration 0163's table (its triggers need later schemas)."""
        with psycopg.connect(self._dsn) as connection:
            connection.execute(statement)

    def is_applied(self) -> bool:
        with psycopg.connect(self._dsn) as connection:
            row = connection.execute(
                "SELECT to_regclass(%s) IS NOT NULL", ("platform_agent.versions",)
            ).fetchone()
        return bool(row and row[0])

    def _execute(self, name: str) -> None:
        with psycopg.connect(self._dsn) as connection:
            connection.execute((self._root / name).read_text(encoding="utf-8"))
