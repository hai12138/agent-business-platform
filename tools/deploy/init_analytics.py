"""One-shot, idempotent analytics database for a container installation (data sets and 问数).

Creates, when absent: the `platform_analytics` database, its checksum-pinned schema, the writer and
reader roles, and the two DSN files the platform reads (`PLATFORM_ANALYTICS_*_DSN_FILE`, 0600).
Existing role passwords are kept (read back from the DSN files); the grants are re-applied each time.

Environment: PLATFORM_ADMIN_DSN (a role that may create databases and roles), ABP_SECRETS_DIR
(default /run/abp/secrets), ABP_APP_ROOT (default /opt/abp/app), ABP_ANALYTICS_DATABASE
(default platform_analytics), ABP_ANALYTICS_WRITER_ROLE / ABP_ANALYTICS_READER_ROLE
(default analytics_writer / analytics_reader), ABP_ANALYTICS_HOST (default: the host of PLATFORM_ADMIN_DSN)."""

from __future__ import annotations

import os
import secrets
import sys
from pathlib import Path

import psycopg
from agent_platform_api.analytics.migrations import AnalyticsMigrationRunner
from agent_platform_api.analytics.roles import apply_roles
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

WRITER_FILE = "analytics-writer.dsn"
READER_FILE = "analytics-reader.dsn"


def _password_of(path: Path) -> str | None:
    if not path.is_file():
        return None
    value = conninfo_to_dict(path.read_text(encoding="utf-8").strip()).get("password")
    return str(value) if value else None


def _write_private(path: Path, text: str) -> None:
    temporary = path.with_suffix(".new")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as handle:
        handle.write(text)
    os.replace(temporary, path)


def initialise(env: dict[str, str]) -> None:
    admin = env["PLATFORM_ADMIN_DSN"]
    secrets_dir = Path(env.get("ABP_SECRETS_DIR", "/run/abp/secrets"))
    app_root = Path(env.get("ABP_APP_ROOT", "/opt/abp/app"))
    database = env.get("ABP_ANALYTICS_DATABASE", "platform_analytics")
    writer_name = env.get("ABP_ANALYTICS_WRITER_ROLE", "analytics_writer")
    reader_name = env.get("ABP_ANALYTICS_READER_ROLE", "analytics_reader")
    with psycopg.connect(admin, autocommit=True) as connection:
        if not connection.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (database,)
        ).fetchone():
            connection.execute(
                sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database))
            )
    target = make_conninfo(**{**conninfo_to_dict(admin), "dbname": database})
    runner = AnalyticsMigrationRunner(
        target,
        migration_root=app_root / "migrations" / "analytics",
        manifest=app_root / "infra" / "local-acceptance" / "analytics-migrations.json",
    )
    with psycopg.connect(target) as connection:
        present = connection.execute(
            "SELECT to_regclass('analytics.process_instance')"
        ).fetchone()
        stored = connection.execute(
            "SELECT to_regclass('analytics.query_result')"
        ).fetchone()
        external = connection.execute(
            "SELECT to_regclass('analytics.ext_tables')"
        ).fetchone()
        views = connection.execute(
            "SELECT 1 FROM pg_namespace WHERE nspname = 'analytics_views'"
        ).fetchone()
    if present is None or present[0] is None:
        runner.up()
    else:
        if stored is None or stored[0] is None:
            runner.up_query_results()
        if external is None or external[0] is None:
            runner.up_time_limits()
            runner.up_external_storage()
        if views is None:
            runner.up_qa_views()
    writer_password = _password_of(secrets_dir / WRITER_FILE) or secrets.token_urlsafe(
        24
    )
    reader_password = _password_of(secrets_dir / READER_FILE) or secrets.token_urlsafe(
        24
    )
    apply_roles(
        admin,
        target,
        database,
        writer_password=writer_password,
        reader_password=reader_password,
        writer=writer_name,
        reader=reader_name,
    )
    base = conninfo_to_dict(admin)
    host = env.get("ABP_ANALYTICS_HOST") or str(base.get("host", "platform-db"))
    for name, role, password in (
        (WRITER_FILE, writer_name, writer_password),
        (READER_FILE, reader_name, reader_password),
    ):
        _write_private(
            secrets_dir / name,
            make_conninfo(
                host=host,
                port=str(base.get("port", "5432")),
                dbname=database,
                user=role,
                password=password,
            ),
        )


def main() -> int:
    try:
        initialise(dict(os.environ))
    except Exception as error:  # noqa: BLE001 -- finite diagnostic, no secrets
        print(
            f"init_analytics failed: {type(error).__name__}: {error}", file=sys.stderr
        )
        return 1
    print("analytics database ready")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
