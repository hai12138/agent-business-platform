from __future__ import annotations

from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[4]
MIGRATION_ROOT = ROOT / "migrations" / "platform"


class MigrationRunner:
    def __init__(self, dsn: str, migration_root: Path = MIGRATION_ROOT) -> None:
        self._dsn = dsn
        self._migration_root = migration_root

    def up(self) -> None:
        self._execute("0001_identity.up.sql")

    def down(self) -> None:
        self._execute("0001_identity.down.sql")

    def is_applied(self) -> bool:
        with psycopg.connect(self._dsn) as connection:
            row = connection.execute(
                "SELECT EXISTS ("
                "SELECT 1 FROM information_schema.schemata WHERE schema_name = %s"
                ")",
                ("platform_identity",),
            ).fetchone()
        return bool(row and row[0])

    def _execute(self, file_name: str) -> None:
        sql = (self._migration_root / file_name).read_text(encoding="utf-8")
        with psycopg.connect(self._dsn) as connection:
            connection.execute(sql)


class OrganizationMigrationRunner:
    def __init__(self, dsn: str, migration_root: Path = MIGRATION_ROOT) -> None:
        self._dsn = dsn
        self._migration_root = migration_root

    def up(self) -> None:
        self._execute("0002_organization.up.sql")

    def down(self) -> None:
        self._execute("0002_organization.down.sql")

    def is_applied(self) -> bool:
        with psycopg.connect(self._dsn) as connection:
            row = connection.execute(
                "SELECT EXISTS ("
                "SELECT 1 FROM information_schema.schemata WHERE schema_name = %s"
                ")",
                ("platform_organization",),
            ).fetchone()
        return bool(row and row[0])

    def _execute(self, file_name: str) -> None:
        sql = (self._migration_root / file_name).read_text(encoding="utf-8")
        with psycopg.connect(self._dsn) as connection:
            connection.execute(sql)
