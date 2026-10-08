from pathlib import Path

import psycopg

from .migrations import MIGRATION_ROOT


class ModelCredentialMigrationRunner:
    """Explicit only; seven credential metadata tables, no grants or secret material."""

    def __init__(self, dsn: str, migration_root: Path = MIGRATION_ROOT) -> None:
        self.dsn, self.root = dsn, migration_root

    def up(self) -> None:
        self._execute("up")

    def down(self) -> None:
        """Owned disposable fixtures only; operational rollback retains all records."""
        self._execute("down")

    def _execute(self, direction: str) -> None:
        with psycopg.connect(self.dsn) as connection:
            connection.execute(
                (self.root / f"0061_model_credentials.{direction}.sql").read_text(encoding="utf-8")
            )
