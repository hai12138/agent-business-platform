from pathlib import Path

import psycopg

from .migrations import MIGRATION_ROOT

MIGRATIONS = ("0050_content_files", "0051_knowledge_drafts", "0052_knowledge_processing")


class ContentMigrationRunner:
    """Explicit migration only. Reverse teardown is restricted to owned disposable fixtures."""

    def __init__(self, dsn: str, migration_root: Path = MIGRATION_ROOT) -> None:
        self.dsn, self.root = dsn, migration_root

    def up(self) -> None:
        with psycopg.connect(self.dsn) as connection:
            for name in MIGRATIONS:
                connection.execute((self.root / f"{name}.up.sql").read_text(encoding="utf-8"))

    def down(self) -> None:
        with psycopg.connect(self.dsn) as connection:
            for name in reversed(MIGRATIONS):
                connection.execute((self.root / f"{name}.down.sql").read_text(encoding="utf-8"))
