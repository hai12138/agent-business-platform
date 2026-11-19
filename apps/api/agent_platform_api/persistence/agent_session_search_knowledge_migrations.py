from pathlib import Path

import psycopg

from .migrations import MIGRATION_ROOT


class AgentSessionSearchKnowledgeMigrationRunner:
    def __init__(self, dsn: str, migration_root: Path = MIGRATION_ROOT) -> None:
        self._dsn, self._root = dsn, migration_root

    def up(self) -> None:
        self._execute("0099_agent_session_search_knowledge_calls.up.sql")

    def down(self) -> None:
        """Disposable fixture only; retained search_knowledge calls block this down."""
        self._execute("0099_agent_session_search_knowledge_calls.down.sql")

    def is_applied(self) -> bool:
        with psycopg.connect(self._dsn) as connection:
            row = connection.execute(
                "SELECT EXISTS (SELECT 1 FROM pg_constraint WHERE "
                "conrelid='platform_conversation.session_attachment_calls'::regclass "
                "AND pg_get_constraintdef(oid) LIKE '%search_knowledge%')"
            ).fetchone()
        return bool(row and row[0])

    def _execute(self, name: str) -> None:
        with psycopg.connect(self._dsn) as connection:
            connection.execute((self._root / name).read_text(encoding="utf-8"))
