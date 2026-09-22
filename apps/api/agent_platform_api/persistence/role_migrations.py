from pathlib import Path

import psycopg

from .migrations import MIGRATION_ROOT


class RoleMigrationRunner:
    def __init__(self, dsn: str, migration_root: Path = MIGRATION_ROOT) -> None:
        self._dsn = dsn
        self._root = migration_root

    def up(self) -> None:
        self._execute("0003_role_catalog.up.sql")

    def down(self) -> None:
        """Destructive isolated-test reset only, not a production history rollback."""
        self._execute("0003_role_catalog.down.sql")

    def is_applied(self) -> bool:
        with psycopg.connect(self._dsn) as connection:
            row = connection.execute(
                "SELECT to_regclass(%s) IS NOT NULL",
                ("platform_role.outbox",),
            ).fetchone()
        return bool(row and row[0])

    def _execute(self, name: str) -> None:
        with psycopg.connect(self._dsn) as connection:
            connection.execute((self._root / name).read_text(encoding="utf-8"))
