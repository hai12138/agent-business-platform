from pathlib import Path

import psycopg

from .migrations import MIGRATION_ROOT


class ActionIntentMigrationRunner:
    def __init__(self, dsn: str, migration_root: Path = MIGRATION_ROOT) -> None:
        self._dsn, self._root = dsn, migration_root

    def up(self) -> None:
        self._execute("0029_capability_action_intents.up.sql")

    def down(self) -> None:
        """Disposable fixture only; operational rollback retains historical command references."""
        self._execute("0029_capability_action_intents.down.sql")

    def is_applied(self) -> bool:
        with psycopg.connect(self._dsn) as connection:
            row = connection.execute(
                "SELECT to_regclass(%s) IS NOT NULL", ("platform_publication.action_intents",)
            ).fetchone()
        return bool(row and row[0])

    def _execute(self, name: str) -> None:
        with psycopg.connect(self._dsn) as connection:
            connection.execute((self._root / name).read_text(encoding="utf-8"))
