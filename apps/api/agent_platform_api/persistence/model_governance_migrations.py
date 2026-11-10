from pathlib import Path

import psycopg

from .migrations import MIGRATION_ROOT


class ModelGovernanceMigrationRunner:
    """Explicit only: registry owns shared Outbox; policy depends on registry and Agent."""

    def __init__(self, dsn: str, migration_root: Path = MIGRATION_ROOT) -> None:
        self.dsn, self.root = dsn, migration_root

    def up(self) -> None:
        with psycopg.connect(self.dsn) as connection:
            for name in (
                "0048_model_registry",
                "0049_model_policy",
                "0080_model_purpose_defaults",
            ):
                connection.execute((self.root / f"{name}.up.sql").read_text(encoding="utf-8"))

    def down(self) -> None:
        """Only newly owned disposable fixtures; never operational rollback."""
        with psycopg.connect(self.dsn) as connection:
            for name in (
                "0080_model_purpose_defaults",
                "0049_model_policy",
                "0048_model_registry",
            ):
                connection.execute((self.root / f"{name}.down.sql").read_text(encoding="utf-8"))
