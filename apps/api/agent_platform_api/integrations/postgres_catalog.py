"""Read-only PostgreSQL catalog reads for dataset structure: never a SELECT from a user table.

Same connection rules as `postgres.py` / `postgres_metadata.py`: credential resolved through the
port, destination pinned to an approved address, read-only transaction, 5 s connect and statement
timeouts, `search_path=pg_catalog`. Statistics come from `pg_stats` (no table scan) and only for the
columns not in the caller's withheld set (a column is withheld once it is not Public)."""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable, Sequence
from typing import Any

import psycopg

from agent_platform_api.capability.errors import CapabilityConflict
from agent_platform_api.persistence.connection import require_standalone_dispatch

from .configuration import PgBinding
from .credentials import CredentialPort, CredentialUnavailable
from .db_errors import pg_code


def sslmode_of(binding: PgBinding, address: str) -> str:
    """verify-full by default; loopback needs no TLS; plaintext modes only on private networks."""
    if binding.tls != "verify-full":
        return binding.tls
    return "disable" if ipaddress.ip_address(address).is_loopback else "verify-full"


MAX_RELATIONS = 500
MAX_COLUMNS = 300
MAX_COMMON_VALUES = 20
MAX_VALUE_CHARS = 50
MAX_COMMENT_CHARS = 500
KINDS = {
    "r": "table",
    "v": "view",
    "m": "materialized_view",
    "p": "partitioned_table",
    "f": "foreign_table",
}

_LIST_SQL = """
SELECT n.nspname, c.relname, c.relkind::text, obj_description(c.oid, 'pg_class'),
       c.reltuples::bigint
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE c.relkind IN ('r', 'v', 'm', 'p', 'f')
  AND n.nspname NOT LIKE 'pg\\_%%' AND n.nspname <> 'information_schema'
  AND n.nspname NOT LIKE 'platform\\_%%' AND n.nspname NOT IN ('keycloak', 'flowable')
ORDER BY n.nspname, c.relname
LIMIT %s
"""
_RELATION_SQL = """
SELECT c.oid, c.relkind::text, obj_description(c.oid, 'pg_class'), c.reltuples::bigint,
       has_table_privilege(c.oid, 'SELECT') OR has_any_column_privilege(c.oid, 'SELECT')
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = %s AND c.relname = %s AND c.relkind IN ('r', 'v', 'm', 'p', 'f')
  AND n.nspname NOT LIKE 'pg\\_%%' AND n.nspname <> 'information_schema'
  AND n.nspname NOT LIKE 'platform\\_%%' AND n.nspname NOT IN ('keycloak', 'flowable')
"""
_COLUMNS_SQL = """
SELECT a.attname, format_type(a.atttypid, a.atttypmod), a.attnotnull,
       col_description(a.attrelid, a.attnum)
FROM pg_attribute a
WHERE a.attrelid = %s AND a.attnum > 0 AND NOT a.attisdropped
ORDER BY a.attnum LIMIT %s
"""
_ENUM_SQL = """
SELECT a.attname, e.enumlabel
FROM pg_attribute a JOIN pg_enum e ON e.enumtypid = a.atttypid
WHERE a.attrelid = %s AND a.attnum > 0 AND NOT a.attisdropped
ORDER BY a.attnum, e.enumsortorder
"""
_PRIMARY_KEY_SQL = """
SELECT a.attname FROM pg_index i
JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = ANY (i.indkey)
WHERE i.indrelid = %s AND i.indisprimary
ORDER BY array_position(i.indkey::int2[], a.attnum)
"""
_STATS_SQL = """
SELECT attname, null_frac, n_distinct, most_common_vals::text
FROM pg_stats WHERE schemaname = %s AND tablename = %s AND attname = ANY (%s)
"""


def parse_array_text(text: str | None) -> list[str]:
    """A PostgreSQL array literal ({a,"b c",NULL}) into its elements; unparsable input gives []."""
    if not text or not text.startswith("{") or not text.endswith("}"):
        return []
    body, items, current, quoted, index = text[1:-1], [], "", False, 0
    started = False
    while index < len(body):
        char = body[index]
        if quoted:
            if char == "\\" and index + 1 < len(body):
                index += 1
                current += body[index]
            elif char == '"':
                quoted = False
            else:
                current += char
        elif char == '"':
            quoted, started = True, True
        elif char == ",":
            items.append(current)
            current, started = "", False
        elif char == "{" or char == "}":
            return []
        else:
            current += char
            started = True
        index += 1
    if quoted:
        return []
    if started or current or items:
        items.append(current)
    return [item for item in items if item != "NULL"]


class PostgresCatalogReader:
    dialect = "postgres"

    """Catalog metadata of the database one reviewed PostgreSQL binding connects to."""

    def __init__(
        self,
        binding: PgBinding,
        credentials: CredentialPort,
        connect: Callable[..., psycopg.Connection[Any]] | None = None,
    ) -> None:
        self.binding, self.credentials = binding, credentials
        self._connect = connect or psycopg.connect

    def _open(self) -> psycopg.Connection[Any]:
        require_standalone_dispatch()
        binding = PgBinding.model_validate(self.binding.model_dump(mode="json"))
        if binding.environment != "TEST" or not binding.enabled:
            raise CapabilityConflict("catalog_environment_unavailable")
        try:
            material = self.credentials.resolve(binding.credential_ref, binding.environment)
            if not material.database_password:
                raise CredentialUnavailable()
            addresses = {
                str(row[4][0])
                for row in socket.getaddrinfo(binding.host, binding.port, type=socket.SOCK_STREAM)
            }
            approved = sorted(addresses.intersection(binding.approved_addresses))
            if not approved:
                raise CapabilityConflict("destination_not_approved")
            return self._connect(
                host=binding.host,
                hostaddr=approved[0],
                port=binding.port,
                dbname=binding.database,
                user=binding.username,
                password=material.database_password,
                connect_timeout=5,
                sslmode=sslmode_of(binding, approved[0]),
                options="-c search_path=pg_catalog",
            )
        except CredentialUnavailable:
            raise CapabilityConflict("credential_unavailable") from None
        except (psycopg.Error, OSError) as error:
            raise CapabilityConflict(pg_code(error, "catalog_unavailable")) from None

    def _session(self, timeout_ms: int = 5000) -> psycopg.Connection[Any]:
        connection = self._open()
        try:
            connection.execute("SET TRANSACTION READ ONLY")
            connection.execute(
                "SELECT set_config(%s, %s, true)", ("statement_timeout", str(timeout_ms))
            )
        except psycopg.Error as error:
            connection.close()
            raise CapabilityConflict(pg_code(error, "catalog_unavailable")) from None
        return connection

    def list_relations(self) -> list[dict[str, Any]]:
        try:
            with self._session() as connection:
                rows = connection.execute(_LIST_SQL, (MAX_RELATIONS + 1,)).fetchall()
        except CapabilityConflict:
            raise
        except (psycopg.Error, OSError) as error:
            raise CapabilityConflict(pg_code(error, "catalog_unavailable")) from None
        if len(rows) > MAX_RELATIONS:
            raise CapabilityConflict("catalog_too_large")
        return [
            {
                "schema": row[0],
                "name": row[1],
                "kind": KINDS[row[2]],
                "comment": (row[3] or "")[:MAX_COMMENT_CHARS],
                "estimated_rows": max(-1, int(row[4])),
            }
            for row in rows
        ]

    def read_structure(
        self, schema: str, relation: str, withheld_columns: Sequence[str] = ()
    ) -> dict[str, Any]:
        try:
            with self._session() as connection:
                found = connection.execute(_RELATION_SQL, (schema, relation)).fetchone()
                if found is None:
                    raise CapabilityConflict("relation_not_found")
                oid, kind, comment, estimated, readable = found
                if not readable:
                    raise CapabilityConflict("permission_denied")
                columns = connection.execute(_COLUMNS_SQL, (oid, MAX_COLUMNS + 1)).fetchall()
                if len(columns) > MAX_COLUMNS:
                    raise CapabilityConflict("relation_too_wide")
                keys = [row[0] for row in connection.execute(_PRIMARY_KEY_SQL, (oid,)).fetchall()]
                enums: dict[str, list[str]] = {}
                for name, label in connection.execute(_ENUM_SQL, (oid,)).fetchall():
                    enums.setdefault(name, []).append(str(label)[:MAX_VALUE_CHARS])
                wanted = sorted({col[0] for col in columns} - set(withheld_columns))
                stats = (
                    connection.execute(_STATS_SQL, (schema, relation, wanted)).fetchall()
                    if wanted
                    else []
                )
        except CapabilityConflict:
            raise
        except (psycopg.Error, OSError) as error:
            raise CapabilityConflict(pg_code(error, "catalog_unavailable")) from None
        by_name = {
            row[0]: {
                "null_fraction": float(row[1]) if row[1] is not None else None,
                "distinct": float(row[2]) if row[2] is not None else None,
                "common_values": [
                    value[:MAX_VALUE_CHARS]
                    for value in parse_array_text(row[3])[:MAX_COMMON_VALUES]
                ],
            }
            for row in stats
        }
        return {
            "schema": schema,
            "relation": relation,
            "kind": KINDS[kind],
            "comment": (comment or "")[:MAX_COMMENT_CHARS],
            "estimated_rows": max(-1, int(estimated)),
            "primary_key": keys,
            "columns": [
                {
                    "name": row[0],
                    "type": row[1],
                    "not_null": bool(row[2]),
                    "comment": (row[3] or "")[:MAX_COMMENT_CHARS],
                    **({"enum_values": enums[row[0]][:100]} if row[0] in enums else {}),
                    **({"stats": by_name[row[0]]} if row[0] in by_name else {}),
                }
                for row in columns
            ],
        }
