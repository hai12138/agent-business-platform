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
                "0069_model_registry_enable",
                "0080_model_purpose_defaults",
                "0155_model_registry_delete",
            ):
                connection.execute((self.root / f"{name}.up.sql").read_text(encoding="utf-8"))

    def down(self) -> None:
        """Only newly owned disposable fixtures; never operational rollback."""
        with psycopg.connect(self.dsn) as connection:
            for name in ("0080_model_purpose_defaults", "0049_model_policy"):
                connection.execute((self.root / f"{name}.down.sql").read_text(encoding="utf-8"))
            connection.execute(
                "DROP TRIGGER IF EXISTS registry_enable_transition ON platform_model_governance.registry;"
                "DROP TRIGGER IF EXISTS registry_draft ON platform_model_governance.registry;"
                "DROP FUNCTION IF EXISTS platform_model_governance.enable_transition_guard();"
                "DROP FUNCTION IF EXISTS platform_model_governance.registry_enable_draft_guard();"
            )
            connection.execute(
                (self.root / "0048_model_registry.down.sql").read_text(encoding="utf-8")
            )
