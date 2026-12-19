"""Driver errors of external databases as stable platform codes (never the driver's message).

auth_failed, database_not_found, relation_not_found, permission_denied, network_unreachable,
tls_failed, timeout; anything else stays the caller's generic code."""

from __future__ import annotations

import socket
import ssl
from typing import Any

import psycopg

_PG_STATE = {
    "28P01": "auth_failed",
    "28000": "auth_failed",
    "3D000": "database_not_found",
    "42P01": "relation_not_found",
    "42501": "permission_denied",
    "57014": "timeout",
    "08001": "network_unreachable",
    "08006": "network_unreachable",
}
_MYSQL_NUMBER = {
    1045: "auth_failed",
    1044: "permission_denied",
    1142: "permission_denied",
    1143: "permission_denied",
    1049: "database_not_found",
    1146: "relation_not_found",
    1051: "relation_not_found",
    3024: "timeout",
    1317: "timeout",
    1969: "timeout",
    1205: "timeout",
    2003: "network_unreachable",
    2005: "network_unreachable",
    2013: "network_unreachable",
    2006: "network_unreachable",
}


def _os_code(error: BaseException) -> str | None:
    if isinstance(error, ssl.SSLError):
        return "tls_failed"
    if isinstance(error, TimeoutError | socket.timeout):
        return "timeout"
    if isinstance(error, OSError):
        return "network_unreachable"
    return None


def pg_code(error: BaseException, default: str) -> str:
    if isinstance(error, psycopg.Error):
        state = getattr(error, "sqlstate", None)
        if state in _PG_STATE:
            return _PG_STATE[state]
        text = str(error).lower()
        if "password authentication failed" in text or "authentication failed" in text:
            return "auth_failed"
        if "does not exist" in text and "database" in text:
            return "database_not_found"
        if "ssl" in text or "certificate" in text or "tls" in text:
            return "tls_failed"
        if "timeout" in text or "timed out" in text:
            return "timeout"
        if isinstance(error, psycopg.OperationalError) and state is None:
            return "network_unreachable"
        return default
    return _os_code(error) or default


def mysql_code(error: BaseException, default: str) -> str:
    args: Any = getattr(error, "args", ())
    if args and isinstance(args[0], int) and args[0] in _MYSQL_NUMBER:
        code = _MYSQL_NUMBER[args[0]]
        if code == "network_unreachable" and "timed out" in str(error).lower():
            return "timeout"
        return code
    text = str(error).lower()
    if "ssl" in text or "certificate" in text:
        return "tls_failed"
    if "timed out" in text:
        return "timeout"
    return _os_code(error) or default
