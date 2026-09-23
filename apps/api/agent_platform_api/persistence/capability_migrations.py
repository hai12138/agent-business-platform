from pathlib import Path

import psycopg

from .migrations import MIGRATION_ROOT


class CapabilityMigrationRunner:
    def __init__(self, dsn: str, migration_root: Path = MIGRATION_ROOT) -> None:
        self._dsn, self._root = dsn, migration_root

    def up(self) -> None:
        self._execute("0014_capability_registry.up.sql")

    def down(self) -> None:
        """Disposable isolated tests only; operational rollback retains integration facts."""
        self._execute("0014_capability_registry.down.sql")

    def is_applied(self) -> bool:
        with psycopg.connect(self._dsn) as connection:
            row = connection.execute(
                "SELECT to_regclass(%s) IS NOT NULL", ("platform_capability.catalog",)
            ).fetchone()
        return bool(row and row[0])

    def _execute(self, *names: str) -> None:
        with psycopg.connect(self._dsn) as connection:
            for name in names:
                connection.execute((self._root / name).read_text(encoding="utf-8"))
