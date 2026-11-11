from pathlib import Path

import psycopg

from .migrations import MIGRATION_ROOT


class AdmissionGuardMigrationRunner:
    """Explicit 0082 function-only upgrade; no table, row or grant changes."""

    def __init__(self, dsn: str, migration_root: Path = MIGRATION_ROOT) -> None:
        self.dsn, self.root = dsn, migration_root

    def up(self) -> None:
        self._execute("up")

    def down(self) -> None:
        self._execute("down")

    def _execute(self, direction: str) -> None:
        with psycopg.connect(self.dsn) as connection:
            connection.execute(
                (self.root / f"0082_admission_guard_shared_credentials.{direction}.sql").read_text(
                    encoding="utf-8"
                )
            )
