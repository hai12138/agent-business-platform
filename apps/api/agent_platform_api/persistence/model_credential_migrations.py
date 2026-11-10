from pathlib import Path

import psycopg

from .migrations import MIGRATION_ROOT


class ModelCredentialMigrationRunner:
    """Explicit only; credential metadata tables and the A9 test requester column."""

    _FILES = ("0061_model_credentials", "0079_credential_test_requester")

    def __init__(self, dsn: str, migration_root: Path = MIGRATION_ROOT) -> None:
        self.dsn, self.root = dsn, migration_root

    def up(self) -> None:
        self._execute("up")

    def down(self) -> None:
        """Owned disposable fixtures only; operational rollback retains all records."""
        self._execute("down")

    def _execute(self, direction: str) -> None:
        names = self._FILES if direction == "up" else tuple(reversed(self._FILES))
        with psycopg.connect(self.dsn) as connection:
            for name in names:
                connection.execute(
                    (self.root / f"{name}.{direction}.sql").read_text(encoding="utf-8")
                )
