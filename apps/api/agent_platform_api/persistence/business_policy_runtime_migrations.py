"""Explicit additive runtime audit installation after policy management; never startup."""

from pathlib import Path

import psycopg

from .migrations import MIGRATION_ROOT


class BusinessPolicyRuntimeMigrationRunner:
    def __init__(self, dsn: str, migration_root: Path = MIGRATION_ROOT) -> None:
        self._dsn, self._root = dsn, migration_root

    def up(self) -> None:
        self._execute("up")

    def down(self) -> None:
        self._execute("down")

    def _execute(self, direction: str) -> None:
        statement = (self._root / f"0077_business_policy_runtime_audit.{direction}.sql").read_text()
        with psycopg.connect(self._dsn) as connection:
            connection.execute(statement)
            connection.execute("SET CONSTRAINTS ALL IMMEDIATE")
