from pathlib import Path

import psycopg

from .migrations import MIGRATION_ROOT


class AgentSessionEvidenceMigrationRunner:
    def __init__(self, dsn: str, migration_root: Path = MIGRATION_ROOT) -> None:
        self._dsn, self._root = dsn, migration_root

    def up(self) -> None:
        self._execute("0091_agent_session_evidence.up.sql")

    def down(self) -> None:
        """Disposable fixture only; operational rollback retains offer evidence."""
        self._execute("0091_agent_session_evidence.down.sql")

    def is_applied(self) -> bool:
        with psycopg.connect(self._dsn) as connection:
            row = connection.execute(
                "SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE "
                "table_schema='platform_agent' AND table_name='runtime_test_results' "
                "AND column_name='tool_call_id')"
            ).fetchone()
        return bool(row and row[0])

    def _execute(self, name: str) -> None:
        with psycopg.connect(self._dsn) as connection:
            connection.execute((self._root / name).read_text(encoding="utf-8"))
