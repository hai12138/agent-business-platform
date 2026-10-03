from pathlib import Path

import psycopg

from .migrations import MIGRATION_ROOT


class AgentRuntimeEvidenceMigrationRunner:
    def __init__(self, dsn: str, migration_root: Path = MIGRATION_ROOT) -> None:
        self._dsn, self._root = dsn, migration_root

    def up(self) -> None:
        self._execute("0040_agent_runtime_evidence.up.sql")
        self._execute("0046_runtime_evidence_linux_target.up.sql")

    def down(self) -> None:
        """Disposable fixture only; operational rollback retains TEST claims and evidence."""
        self._execute("0040_agent_runtime_evidence.down.sql")

    def is_applied(self) -> bool:
        with psycopg.connect(self._dsn) as connection:
            row = connection.execute(
                "SELECT to_regclass(%s) IS NOT NULL", ("platform_agent.runtime_test_claims",)
            ).fetchone()
        return bool(row and row[0])

    def _execute(self, name: str) -> None:
        with psycopg.connect(self._dsn) as connection:
            connection.execute((self._root / name).read_text(encoding="utf-8"))
