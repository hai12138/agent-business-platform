from pathlib import Path

import psycopg

from .migrations import MIGRATION_ROOT


class KnowledgeCommandAdminMigrationRunner:
    def __init__(self, dsn: str, migration_root: Path = MIGRATION_ROOT) -> None:
        self._dsn, self._root = dsn, migration_root

    def up(self) -> None:
        self._execute("0100_knowledge_command_installation_admin.up.sql")

    def down(self) -> None:
        """Disposable fixture only; administrator-started commands block this down."""
        self._execute("0100_knowledge_command_installation_admin.down.sql")

    def is_applied(self) -> bool:
        with psycopg.connect(self._dsn) as connection:
            row = connection.execute(
                "SELECT position('installation_admin' in prosrc)>0 FROM pg_proc "
                "WHERE oid='platform_knowledge_execution.command_guard()'::regprocedure"
            ).fetchone()
        return bool(row and row[0])

    def _execute(self, name: str) -> None:
        with psycopg.connect(self._dsn) as connection:
            connection.execute((self._root / name).read_text(encoding="utf-8"))
