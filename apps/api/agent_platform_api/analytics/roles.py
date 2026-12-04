"""Analytics database roles; passwords come from the caller, never from a migration."""

from __future__ import annotations

import re

import psycopg
from psycopg import sql

_NAME = re.compile(r"^[a-z][a-z0-9_]{2,40}$")


def _check(*names: str) -> None:
    if not all(_NAME.fullmatch(name) for name in names):
        raise ValueError("analytics_role_name_invalid")


def apply_roles(
    admin_dsn: str,
    database_dsn: str,
    database: str,
    *,
    writer_password: str,
    reader_password: str,
    writer: str = "analytics_writer",
    reader: str = "analytics_reader",
    reader_statement_timeout: str = "15s",
) -> None:
    """Create or update the two roles and their grants; safe to repeat.

    `admin_dsn` is a role allowed to create roles; `database_dsn` is the analytics database as
    that administrator (the migration owner)."""
    _check(writer, reader)
    if not writer_password or not reader_password:
        raise ValueError("analytics_role_password_required")
    with psycopg.connect(admin_dsn, autocommit=True) as connection:
        for role, password in ((writer, writer_password), (reader, reader_password)):
            exists = connection.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,))
            verb = "ALTER" if exists.fetchone() else "CREATE"
            connection.execute(
                sql.SQL("{} ROLE {} LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB NOCREATEROLE").format(
                    sql.SQL(verb), sql.Identifier(role), sql.Literal(password)
                )
            )
        connection.execute(
            sql.SQL("ALTER ROLE {} SET statement_timeout = {}").format(
                sql.Identifier(reader), sql.Literal(reader_statement_timeout)
            )
        )
        connection.execute(
            sql.SQL("ALTER ROLE {} SET default_transaction_read_only = on").format(
                sql.Identifier(reader)
            )
        )
        connection.execute(
            sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(sql.Identifier(database))
        )
        connection.execute(
            sql.SQL("GRANT CONNECT ON DATABASE {} TO {}, {}").format(
                sql.Identifier(database), sql.Identifier(writer), sql.Identifier(reader)
            )
        )
        # live 问数 loads fetched source rows into session TEMP tables of the writer
        connection.execute(
            sql.SQL("GRANT TEMPORARY ON DATABASE {} TO {}").format(
                sql.Identifier(database), sql.Identifier(writer)
            )
        )
    w, r = sql.Identifier(writer), sql.Identifier(reader)
    with psycopg.connect(database_dsn, autocommit=True) as connection:
        for statement in (
            "REVOKE ALL ON ALL TABLES IN SCHEMA analytics FROM {r}",
            "REVOKE ALL ON SCHEMA analytics FROM {r}",
            "GRANT USAGE ON SCHEMA analytics TO {w}",
            "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA analytics TO {w}",
            "GRANT USAGE, CREATE ON SCHEMA analytics_views TO {w}",
            "GRANT USAGE ON SCHEMA analytics_views TO {r}",
            "GRANT SELECT ON ALL TABLES IN SCHEMA analytics_views TO {r}",
            "ALTER DEFAULT PRIVILEGES FOR ROLE {w} IN SCHEMA analytics_views"
            " GRANT SELECT ON TABLES TO {r}",
        ):
            connection.execute(sql.SQL(statement).format(w=w, r=r))
        if connection.execute(
            "SELECT to_regprocedure('analytics.create_ext_schema(text)')"
        ).fetchone()[0]:  # type: ignore[index]
            connection.execute(
                sql.SQL(
                    "GRANT EXECUTE ON FUNCTION analytics.create_ext_schema(text) TO {w}"
                ).format(w=w)
            )
        if connection.execute(
            "SELECT to_regprocedure('analytics.create_qa_schema(text,text)')"
        ).fetchone()[0]:  # type: ignore[index]
            connection.execute(
                sql.SQL(
                    "GRANT EXECUTE ON FUNCTION analytics.create_qa_schema(text, text) TO {w}"
                ).format(w=w)
            )
