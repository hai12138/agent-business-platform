from pathlib import Path

import psycopg

from .migrations import MIGRATION_ROOT


class ModelEnableMigrationRunner:
    """Explicit opt-in after 0048; never part of startup or a manual approved snapshot."""

    def __init__(self, dsn: str, migration_root: Path = MIGRATION_ROOT) -> None:
        self.dsn, self.root = dsn, migration_root

    def up(self) -> None:
        with psycopg.connect(self.dsn) as connection:
            connection.execute((self.root / "0069_model_registry_enable.up.sql").read_text())

    def down(self) -> None:
        """Disposable fixtures only; rejects retained enable events or unknown dependents."""
        with psycopg.connect(self.dsn) as connection:
            connection.execute((self.root / "0069_model_registry_enable.down.sql").read_text())
