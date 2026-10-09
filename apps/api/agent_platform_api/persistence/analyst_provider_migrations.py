from pathlib import Path

import psycopg

from .migrations import MIGRATION_ROOT


class AnalystProviderMigrationRunner:
    """Explicit additive 0063; operational downgrade preserves Provider history."""

    def __init__(self, dsn: str, migration_root: Path = MIGRATION_ROOT) -> None:
        self.dsn, self.root = dsn, migration_root

    def up(self) -> None:
        self._execute("up")

    def down(self) -> None:
        self._execute("down")

    def _execute(self, direction: str) -> None:
        with psycopg.connect(self.dsn) as connection:
            connection.execute(
                (self.root / f"0063_analyst_provider_receipts.{direction}.sql").read_text()
            )
