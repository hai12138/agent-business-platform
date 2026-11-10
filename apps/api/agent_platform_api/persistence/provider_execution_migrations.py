from pathlib import Path

import psycopg

from .migrations import MIGRATION_ROOT


class ProviderExecutionMigrationRunner:
    """Explicit 0062 plus the A9 claim requester column; no grants or activation."""

    _FILES = (
        "0062_provider_execution",
        "0079_credential_test_requester",
        "0081_model_usage_approvals",
    )

    def __init__(self, dsn: str, migration_root: Path = MIGRATION_ROOT) -> None:
        self.dsn, self.root = dsn, migration_root

    def up(self) -> None:
        self._execute("up")

    def down(self) -> None:
        self._execute("down")

    def _execute(self, direction: str) -> None:
        names = self._FILES if direction == "up" else tuple(reversed(self._FILES))
        with psycopg.connect(self.dsn) as connection:
            for name in names:
                connection.execute(
                    (self.root / f"{name}.{direction}.sql").read_text(encoding="utf-8")
                )
