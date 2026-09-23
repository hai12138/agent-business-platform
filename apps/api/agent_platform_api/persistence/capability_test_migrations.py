from pathlib import Path

import psycopg

from .migrations import MIGRATION_ROOT


class CapabilityTestMigrationRunner:
    def __init__(self, dsn: str, migration_root: Path = MIGRATION_ROOT) -> None:
        self._dsn, self._root = dsn, migration_root

    def up(self) -> None:
        self._execute("0022_capability_contract_tests.up.sql")

    def down(self) -> None:
        self._execute("0022_capability_contract_tests.down.sql")

    def _execute(self, name: str) -> None:
        with psycopg.connect(self._dsn) as connection:
            connection.execute((self._root / name).read_text(encoding="utf-8"))
