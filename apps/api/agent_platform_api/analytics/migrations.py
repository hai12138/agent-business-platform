from __future__ import annotations

import hashlib
import json
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[4]
MIGRATION_ROOT = ROOT / "migrations" / "analytics"
MANIFEST = ROOT / "infra" / "local-acceptance" / "analytics-migrations.json"


class AnalyticsMigrationRunner:
    """Checksum-pinned analytics migrations; never run at API startup."""

    def __init__(
        self,
        dsn: str,
        migration_root: Path = MIGRATION_ROOT,
        manifest: Path = MANIFEST,
    ) -> None:
        self._dsn, self._root, self._manifest = dsn, migration_root, manifest

    def up(self) -> None:
        self._execute("0001_process_analytics.up.sql")
        self.up_query_results()
        self.up_time_limits()
        self.up_external_storage()
        self.up_qa_views()

    def down(self) -> None:
        """Disposable fixture only; retained projected rows block this down."""
        self._execute("0001_process_analytics.down.sql", pinned=False)

    def up_query_results(self) -> None:
        self._execute("0002_query_results.up.sql")

    def down_query_results(self) -> None:
        self._execute("0002_query_results.down.sql", pinned=False)

    def up_time_limits(self) -> None:
        self._execute("0003_time_limits.up.sql")

    def up_external_storage(self) -> None:
        self._execute("0004_external_storage.up.sql")

    def up_qa_views(self) -> None:
        self._execute("0005_qa_views.up.sql")

    def down_qa_views(self) -> None:
        self._execute("0005_qa_views.down.sql", pinned=False)

    def down_external_storage(self) -> None:
        self._execute("0004_external_storage.down.sql", pinned=False)

    def down_time_limits(self) -> None:
        self._execute("0003_time_limits.down.sql", pinned=False)

    def _execute(self, name: str, *, pinned: bool = True) -> None:
        text = (self._root / name).read_text(encoding="utf-8")
        if pinned:
            self._verify(name, text)
        with psycopg.connect(self._dsn, autocommit=False) as connection:
            connection.execute("SELECT pg_advisory_xact_lock(19443, 55435)")
            connection.execute(text)

    def _verify(self, name: str, text: str) -> None:
        rows = json.loads(self._manifest.read_text(encoding="utf-8"))["migrations"]
        expected = next((r["sha256"] for r in rows if Path(r["path"]).name == name), None)
        if expected != hashlib.sha256(text.encode()).hexdigest():
            raise ValueError("analytics_migration_checksum_mismatch")
