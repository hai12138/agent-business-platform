from pathlib import Path

import psycopg

from .migrations import MIGRATION_ROOT


class AgentRuntimeActionTestMigrationRunner:
    def __init__(self, dsn: str, migration_root: Path = MIGRATION_ROOT) -> None:
        self._dsn, self._root = dsn, migration_root

    def up(self) -> None:
        self._execute("0045_agent_runtime_action_test.up.sql")
        self._execute("0047_action_test_linux_target.up.sql")

    def down(self) -> None:
        """Refuse retained Action test causes; operational rollback closes admission only."""
        self._execute("0045_agent_runtime_action_test.down.sql")

    def is_applied(self) -> bool:
        with psycopg.connect(self._dsn) as connection:
            row = connection.execute(
                "SELECT to_regclass(%s) IS NOT NULL",
                ("platform_agent.runtime_action_test_selections",),
            ).fetchone()
        return bool(row and row[0])

    def _execute(self, name: str) -> None:
        with psycopg.connect(self._dsn) as connection:
            connection.execute((self._root / name).read_text(encoding="utf-8"))
