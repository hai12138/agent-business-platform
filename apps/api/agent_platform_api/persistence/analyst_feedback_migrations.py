from pathlib import Path

import psycopg

from .migrations import MIGRATION_ROOT


class AnalystFeedbackMigrationRunner:
    """Explicit additive 0074; downgrade refuses retained failed-Turn feedback."""

    def __init__(self, dsn: str, migration_root: Path = MIGRATION_ROOT) -> None:
        self.dsn, self.root = dsn, migration_root

    def up(self) -> None:
        self._execute("up")

    def down(self) -> None:
        self._execute("down")

    def _execute(self, direction: str) -> None:
        with psycopg.connect(self.dsn) as connection:
            connection.execute(
                (self.root / f"0074_analyst_failed_turn_feedback.{direction}.sql").read_text()
            )
