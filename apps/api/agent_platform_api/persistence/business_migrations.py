from pathlib import Path

import psycopg

from .migrations import MIGRATION_ROOT


class BusinessMigrationRunner:
    def __init__(self, dsn: str, migration_root: Path = MIGRATION_ROOT) -> None:
        self._dsn, self._root = dsn, migration_root

    def up(self) -> None:
        self._execute("0005_business_modeling.up.sql")
        self._execute("0006_business_proposal_rejection.up.sql")
        self._execute("0007_business_dependency_guard.up.sql")

    def down(self) -> None:
        """Destructive isolated-test reset only; production rollback retains Business facts."""
        self._execute("0005_business_modeling.down.sql")

    def rollback_proposal_rejection(self) -> None:
        """Narrow 0006 rollback; refuses to erase an already recorded rejected outcome."""
        self._execute("0006_business_proposal_rejection.down.sql")

    def is_applied(self) -> bool:
        with psycopg.connect(self._dsn) as connection:
            row = connection.execute(
                "SELECT to_regclass(%s) IS NOT NULL", ("platform_business.drafts",)
            ).fetchone()
        return bool(row and row[0])

    def _execute(self, name: str) -> None:
        with psycopg.connect(self._dsn) as connection:
            connection.execute((self._root / name).read_text(encoding="utf-8"))
