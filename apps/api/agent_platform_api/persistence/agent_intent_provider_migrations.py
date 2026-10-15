from pathlib import Path

import psycopg

from .migrations import MIGRATION_ROOT


class AgentIntentProviderMigrationRunner:
    """Explicit additive 0073; downgrade refuses retained real Agent intent history."""

    def __init__(self, dsn: str, migration_root: Path = MIGRATION_ROOT) -> None:
        self.dsn, self.root = dsn, migration_root

    def up(self) -> None:
        self._execute("up")

    def down(self) -> None:
        self._execute("down")

    def _execute(self, direction: str) -> None:
        with psycopg.connect(self.dsn) as connection:
            connection.execute(
                (self.root / f"0073_agent_intent_real_provider.{direction}.sql").read_text()
            )
