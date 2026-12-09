"""Idempotent migrate on a scratch PostgreSQL (S1_TEST_DATABASE_URL)."""

from __future__ import annotations

import json
import os
import shutil
import uuid
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest

from tools.deploy.migrate import migrate
from tools.local_runtime.install import LEDGER, InstallError

ROOT = Path(__file__).resolve().parents[2]
DSN = os.environ.get("S1_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(DSN is None, reason="isolated DB required")


@pytest.fixture
def scratch() -> Iterator[str]:
    assert DSN is not None
    name = "migrate_" + uuid.uuid4().hex[:10]
    with psycopg.connect(DSN, autocommit=True) as connection:
        connection.execute(f'CREATE DATABASE "{name}"')
    try:
        yield DSN.rsplit("/", 1)[0] + "/" + name
    finally:
        with psycopg.connect(DSN, autocommit=True) as connection:
            connection.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def ledger(dsn: str) -> dict[str, str]:
    with psycopg.connect(dsn) as connection:
        rows = connection.execute(
            f"SELECT path, sha256 FROM {LEDGER} WHERE database = 'platform'"
        ).fetchall()
    return {str(p): str(s) for p, s in rows}


def test_fresh_then_rerun_is_a_noop_then_one_pending_is_applied_then_a_changed_hash_is_refused(
    scratch: str, tmp_path: Path
) -> None:
    messages: list[str] = []
    first = migrate(scratch, out=messages.append)
    assert first > 100 and len(ledger(scratch)) >= 100
    recorded = ledger(scratch)
    assert (
        migrate(scratch, out=messages.append) == 0 and messages[-1] == "nothing pending"
    )
    assert ledger(scratch) == recorded
    # one pending step: forget the newest ledger row and apply it again in its own transaction
    newest = "migrations/platform/0149_single_environment.up.sql"
    with psycopg.connect(scratch, autocommit=True) as connection:
        connection.execute(
            "ALTER TABLE platform_release.channel DROP CONSTRAINT channel_environment_check"
        )
        connection.execute(
            "ALTER TABLE platform_release.channel ADD CONSTRAINT channel_environment_check CHECK (environment IN ('TEST','PROD'))"
        )
        connection.execute(
            f"DELETE FROM {LEDGER} WHERE database = 'platform' AND path = %s", (newest,)
        )
    assert migrate(scratch, out=messages.append) == 1
    assert newest in ledger(scratch)
    # a hash mismatch of an applied migration refuses and changes nothing
    root = tmp_path / "tree"
    for part in ("migrations", "infra"):
        shutil.copytree(ROOT / part, root / part)
    manifest = root / "infra/local-acceptance/migrations.json"
    raw = json.loads(manifest.read_text())
    victim = next(
        e
        for e in raw["chain"]
        if e.get("path", "").endswith("0001_identity.up.sql") or "path" in e
    )
    (root / victim["path"]).write_text(
        (root / victim["path"]).read_text() + "\n-- changed\n"
    )
    before = ledger(scratch)
    with pytest.raises(InstallError, match="migration_checksum_mismatch"):
        migrate(scratch, root=root, out=messages.append)
    assert ledger(scratch) == before
