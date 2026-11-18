from pathlib import Path

import psycopg

from .migrations import MIGRATION_ROOT


class ContentOpenAttachmentMigrationRunner:
    def __init__(self, dsn: str, migration_root: Path = MIGRATION_ROOT) -> None:
        self._dsn, self._root = dsn, migration_root

    def up(self) -> None:
        self._execute("0096_content_open_attachment_formats.up.sql")

    def down(self) -> None:
        """Disposable fixture only; files outside the previous formats or size block this down."""
        self._execute("0096_content_open_attachment_formats.down.sql")

    def is_applied(self) -> bool:
        with psycopg.connect(self._dsn) as connection:
            row = connection.execute(
                "SELECT EXISTS (SELECT 1 FROM pg_constraint WHERE "
                "conrelid='platform_content.file'::regclass "
                "AND conname='file_media_type_pattern_check')"
            ).fetchone()
        return bool(row and row[0])

    def _execute(self, name: str) -> None:
        with psycopg.connect(self._dsn) as connection:
            connection.execute((self._root / name).read_text(encoding="utf-8"))
