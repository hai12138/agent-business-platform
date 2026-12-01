"""Create the platform_analytics database, its two roles and the pinned schema (local only).

Reads `.local/analytics/analytics-setup.json` (never committed):
  {"admin_dsn": "...", "database": "platform_analytics",
   "writer_password": "...", "reader_password": "..."}
`admin_dsn` is a role that may create databases and roles on the platform PostgreSQL service.
Prints the DSN environment variable names to set (no secrets).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from agent_platform_api.analytics.migrations import AnalyticsMigrationRunner
from agent_platform_api.analytics.roles import apply_roles

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = ROOT / ".local/analytics/analytics-setup.json"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    args = parser.parse_args(argv)
    config = json.loads(args.config.read_text(encoding="utf-8"))
    admin, database = config["admin_dsn"], config.get("database", "platform_analytics")
    with psycopg.connect(admin, autocommit=True) as connection:
        if not connection.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (database,)
        ).fetchone():
            connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    target = make_conninfo(**{**conninfo_to_dict(admin), "dbname": database})
    with psycopg.connect(target) as connection:
        present = connection.execute("SELECT to_regclass('analytics.process_instance')").fetchone()
    if present is None or present[0] is None:
        AnalyticsMigrationRunner(target).up()
    else:
        with psycopg.connect(target) as connection:
            results = connection.execute("SELECT to_regclass('analytics.query_result')").fetchone()
        if results is None or results[0] is None:
            AnalyticsMigrationRunner(target).up_query_results()
    apply_roles(
        admin,
        target,
        database,
        writer_password=config["writer_password"],
        reader_password=config["reader_password"],
    )
    print(
        "ready: set PLATFORM_ANALYTICS_WRITER_DSN and PLATFORM_ANALYTICS_READER_DSN "
        f"for database {database}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
