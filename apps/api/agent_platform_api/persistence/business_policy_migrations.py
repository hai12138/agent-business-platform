"""Explicit policy installation after Identity, Business and Role; never startup work."""
from pathlib import Path

import psycopg

from .migrations import MIGRATION_ROOT

NAMES = ("0075_business_permission_policy", "0076_business_policy_commands")


class BusinessPolicyMigrationRunner:
    def __init__(self, dsn: str, migration_root: Path = MIGRATION_ROOT) -> None:
        self._dsn, self._root = dsn, migration_root

    def up(self) -> None:
        self._execute("up")

    def down(self) -> None:
        """Empty owned-test schemas only; SQL refuses retained policy facts."""
        self._execute("down")

    def _execute(self, direction: str) -> None:
        names = NAMES if direction == "up" else tuple(reversed(NAMES))
        statements = [
            (self._root / f"{name}.{direction}.sql").read_text(encoding="utf-8")
            for name in names
        ]
        with psycopg.connect(self._dsn) as connection:
            for statement in statements:
                connection.execute(statement)
            connection.execute("SET CONSTRAINTS ALL IMMEDIATE")
