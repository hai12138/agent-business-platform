from pathlib import Path

import psycopg

from .migrations import MIGRATION_ROOT


class AgentSessionMessageLengthMigrationRunner:
    def __init__(self, dsn: str, migration_root: Path = MIGRATION_ROOT) -> None:
        self._dsn, self._root = dsn, migration_root

    def up(self) -> None:
        self._execute("0092_agent_session_message_length.up.sql")

    def down(self) -> None:
        """Disposable fixture only; rows longer than 16000 characters block this down."""
        self._execute("0092_agent_session_message_length.down.sql")

    def is_applied(self) -> bool:
        with psycopg.connect(self._dsn) as connection:
            row = connection.execute(
                "SELECT EXISTS (SELECT 1 FROM pg_constraint WHERE "
                "conrelid='platform_conversation.session_messages'::regclass "
                "AND conname='session_messages_text_check' "
                "AND pg_get_constraintdef(oid) LIKE '%65536%')"
            ).fetchone()
        return bool(row and row[0])

    def _execute(self, name: str) -> None:
        with psycopg.connect(self._dsn) as connection:
            connection.execute((self._root / name).read_text(encoding="utf-8"))
