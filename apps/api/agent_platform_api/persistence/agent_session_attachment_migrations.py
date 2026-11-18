from pathlib import Path

import psycopg

from .migrations import MIGRATION_ROOT


class AgentSessionAttachmentCallMigrationRunner:
    def __init__(self, dsn: str, migration_root: Path = MIGRATION_ROOT) -> None:
        self._dsn, self._root = dsn, migration_root

    def up(self) -> None:
        self._execute("0097_agent_session_attachment_calls.up.sql")

    def down(self) -> None:
        """Disposable fixture only; retained attachment tool calls block this down."""
        self._execute("0097_agent_session_attachment_calls.down.sql")

    def is_applied(self) -> bool:
        with psycopg.connect(self._dsn) as connection:
            row = connection.execute(
                "SELECT to_regclass('platform_conversation.session_attachment_calls') IS NOT NULL"
            ).fetchone()
        return bool(row and row[0])

    def _execute(self, name: str) -> None:
        with psycopg.connect(self._dsn) as connection:
            connection.execute((self._root / name).read_text(encoding="utf-8"))
