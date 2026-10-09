"""Exact new local database target, with no libpq environment indirection."""

from typing import Any

from psycopg.conninfo import conninfo_to_dict


def validate_database(
    dsn: str, profile: dict[str, Any], environment: dict[str, str]
) -> None:
    target = conninfo_to_dict(dsn)
    if (
        any(key.startswith("PG") for key in environment)
        or set(target)
        - {"host", "port", "dbname", "user", "password", "connect_timeout"}
        or target.get("host") != "127.0.0.1"
        or target.get("port") != "55434"
        or target.get("dbname") != profile["resources"]["platform_database"]
        or target.get("user") != "local_platform"
        or not target.get("password")
    ):
        raise ValueError("isolated_database_target_required")
