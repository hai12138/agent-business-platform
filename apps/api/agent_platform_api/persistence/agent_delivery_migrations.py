from pathlib import Path

import psycopg

from .migrations import MIGRATION_ROOT


class AgentDeliveryMigrationRunner:
    def __init__(self, dsn: str, migration_root: Path = MIGRATION_ROOT) -> None:
        self._dsn, self._root = dsn, migration_root

    def up(self) -> None:
        self._execute("0068_agent_delivery.up.sql")

    def down(self) -> None:
        """Disposable empty history only; operational rollback disables workers, keeps facts."""
        self._execute("0068_agent_delivery.down.sql")

    def _execute(self, name: str) -> None:
        with psycopg.connect(self._dsn) as connection:
            connection.execute((self._root / name).read_text(encoding="utf-8"))
