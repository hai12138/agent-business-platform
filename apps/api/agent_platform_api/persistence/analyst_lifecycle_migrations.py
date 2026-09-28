from pathlib import Path

import psycopg

from .migrations import MIGRATION_ROOT


class AnalystLifecycleMigrationRunner:
    def __init__(self, dsn: str, migration_root: Path = MIGRATION_ROOT) -> None:
        self._dsn, self._root = dsn, migration_root

    def up(self) -> None:
        self._execute("0041_analyst_lifecycle.up.sql")

    def down(self) -> None:
        """Fail closed if cancelled/failed/archive history exists; retain modeling facts."""
        self._execute("0041_analyst_lifecycle.down.sql")

    def is_applied(self) -> bool:
        with psycopg.connect(self._dsn) as connection:
            row = connection.execute(
                "SELECT to_regprocedure(%s) IS NOT NULL",
                ("platform_business.analyst_cancel_guard()",),
            ).fetchone()
        return bool(row and row[0])

    def _execute(self, name: str) -> None:
        with psycopg.connect(self._dsn) as connection:
            connection.execute((self._root / name).read_text(encoding="utf-8"))
