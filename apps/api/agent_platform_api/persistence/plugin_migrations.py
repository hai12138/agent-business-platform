from pathlib import Path

import psycopg

from .migrations import MIGRATION_ROOT


class PluginMigrationRunner:
    """Explicit only; operational rollback disables admission and retains all history."""

    def __init__(self, dsn: str, migration_root: Path = MIGRATION_ROOT) -> None:
        self.dsn, self.root = dsn, migration_root

    def up(self) -> None:
        self._execute("up")

    def down(self) -> None:
        """Newly owned disposable fixtures only, never a production rollback."""
        self._execute("down")

    def _execute(self, direction: str) -> None:
        with psycopg.connect(self.dsn) as connection:
            connection.execute(
                (self.root / f"0058_plugin_manifest_journal.{direction}.sql").read_text()
            )
