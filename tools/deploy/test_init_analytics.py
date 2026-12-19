"""init_analytics: the analytics database, roles and DSN files, created once and safe to repeat."""

from __future__ import annotations

import os
import stat
import uuid
from pathlib import Path

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from tools.deploy import init_analytics

ADMIN = os.getenv("S1_TEST_DATABASE_URL")
ROOT = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.skipif(not ADMIN, reason="S1_TEST_DATABASE_URL not set")


def test_the_analytics_database_is_created_migrated_and_repeatable(
    tmp_path: Path,
) -> None:
    assert ADMIN is not None
    suffix = uuid.uuid4().hex[:8]
    database, writer, reader = f"abp_an_{suffix}", f"an_w_{suffix}", f"an_r_{suffix}"
    secrets_dir = tmp_path / "secrets"
    secrets_dir.mkdir(mode=0o700)
    env = {
        "PLATFORM_ADMIN_DSN": ADMIN,
        "ABP_SECRETS_DIR": str(secrets_dir),
        "ABP_APP_ROOT": str(ROOT),
        "ABP_ANALYTICS_DATABASE": database,
        "ABP_ANALYTICS_WRITER_ROLE": writer,
        "ABP_ANALYTICS_READER_ROLE": reader,
    }
    try:
        init_analytics.initialise(env)
        files = {
            name: secrets_dir / name
            for name in (init_analytics.WRITER_FILE, init_analytics.READER_FILE)
        }
        first = {name: path.read_text() for name, path in files.items()}
        for path in files.values():
            assert stat.S_IMODE(path.stat().st_mode) == 0o600
        writer_dsn, reader_dsn = (
            first[init_analytics.WRITER_FILE],
            first[init_analytics.READER_FILE],
        )
        assert (
            conninfo_to_dict(writer_dsn)["user"] == writer
            and conninfo_to_dict(reader_dsn)["dbname"] == database
        )
        with psycopg.connect(writer_dsn) as c:
            assert (
                c.execute("SELECT to_regclass('analytics.query_result')").fetchone()[0]
                is not None
            )
            assert (
                c.execute("SELECT to_regclass('analytics.ext_tables')").fetchone()[0]
                is not None
            )
            c.execute("SELECT analytics.create_ext_schema('ext_probe1')")
        with psycopg.connect(reader_dsn) as c:
            assert c.execute("SELECT 1").fetchone() == (1,)
            with pytest.raises(psycopg.Error):
                c.execute("CREATE TABLE analytics.x (a int)")
        init_analytics.initialise(
            env
        )  # a second run changes nothing and keeps the passwords
        assert {name: path.read_text() for name, path in files.items()} == first
        with psycopg.connect(writer_dsn) as c:
            assert (
                c.execute(
                    "SELECT count(*) FROM pg_namespace WHERE nspname = 'ext_probe1'"
                ).fetchone()[0]
                == 1
            )
    finally:
        with psycopg.connect(ADMIN, autocommit=True) as admin:
            admin.execute(
                sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(
                    sql.Identifier(database)
                )
            )
            for role in (writer, reader):
                admin.execute(
                    sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(role))
                )
        _ = make_conninfo


def test_the_compose_file_enables_the_runtime_and_points_at_the_private_files() -> None:
    compose = (ROOT / "infra/deploy/compose.yaml").read_text()
    for line in (
        "PLATFORM_CAPABILITY_RUNTIME: enabled",
        'PLATFORM_INTEGRATION_SETTINGS: "{}"',
        "PLATFORM_SOURCE_CREDENTIAL_KEY_FILE: /run/abp/secrets/source-credentials.key",
        "PLATFORM_ANALYTICS_WRITER_DSN_FILE: /run/abp/secrets/analytics-writer.dsn",
        "PLATFORM_ANALYTICS_READER_DSN_FILE: /run/abp/secrets/analytics-reader.dsn",
        "python -m tools.deploy.init_analytics",
    ):
        assert line in compose, line
    assert (
        "ensure_source_key(secrets_dir)"
        in (ROOT / "tools/deploy/prepare_container.py").read_text()
    )


def test_the_source_key_is_created_for_the_platform_user_and_never_overwritten(
    tmp_path: Path,
) -> None:
    from agent_platform_api.integrations import source_key

    from tools.deploy.prepare_container import ensure_source_key

    secrets_dir = tmp_path / "secrets"
    path = ensure_source_key(secrets_dir)
    assert (
        path.name == "source-credentials.key"
        and stat.S_IMODE(path.stat().st_mode) == 0o600
    )
    assert (
        stat.S_IMODE(secrets_dir.stat().st_mode) == 0o700
        and path.stat().st_uid == os.getuid()
    )
    first = source_key.read(path)
    assert ensure_source_key(secrets_dir) == path and source_key.read(path) == first
