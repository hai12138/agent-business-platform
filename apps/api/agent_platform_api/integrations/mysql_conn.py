"""One pinned, read-only MySQL connection: credential from the port, destination pinned to an
approved address, TLS by the binding's mode (the hostname is still verified against the name)."""

from __future__ import annotations

import ipaddress
import socket
import ssl
from collections.abc import Callable
from typing import Any

import pymysql  # type: ignore[import-untyped]

from agent_platform_api.capability.errors import CapabilityConflict
from agent_platform_api.persistence.connection import require_standalone_dispatch

from .configuration import MysqlBinding
from .credentials import CredentialPort, CredentialUnavailable
from .db_errors import mysql_code

Connector = Callable[..., Any]


def tls_context(binding: MysqlBinding, address: str) -> ssl.SSLContext | None:
    if binding.tls == "disable" or (
        binding.tls == "verify-full" and ipaddress.ip_address(address).is_loopback
    ):
        return None
    context = ssl.create_default_context()
    if binding.tls == "require":
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
    return context


def open_mysql(
    binding: MysqlBinding,
    credentials: CredentialPort,
    *,
    connect_timeout: int = 5,
    read_timeout: int = 30,
    default_code: str = "catalog_unavailable",
    connector: Connector | None = None,
) -> Any:
    require_standalone_dispatch()
    binding = MysqlBinding.model_validate(binding.model_dump(mode="json"))
    if binding.environment != "TEST" or not binding.enabled:
        raise CapabilityConflict("catalog_environment_unavailable")
    try:
        material = credentials.resolve(binding.credential_ref, binding.environment)
        if not material.database_password:
            raise CredentialUnavailable()
        addresses = {
            str(row[4][0])
            for row in socket.getaddrinfo(binding.host, binding.port, type=socket.SOCK_STREAM)
        }
        approved = sorted(addresses.intersection(binding.approved_addresses))
        if not approved:
            raise CapabilityConflict("destination_not_approved")
        context = tls_context(binding, approved[0])
        connection = (connector or pymysql.connect)(
            host=binding.host,
            port=binding.port,
            user=binding.username,
            password=material.database_password,
            database=binding.database,
            charset="utf8mb4",
            connect_timeout=connect_timeout,
            read_timeout=read_timeout,
            write_timeout=read_timeout,
            ssl=context,
            ssl_disabled=context is None,
            defer_connect=True,
            autocommit=False,
        )
        connection.connect(socket.create_connection((approved[0], binding.port), connect_timeout))
        return connection
    except CredentialUnavailable:
        raise CapabilityConflict("credential_unavailable") from None
    except CapabilityConflict:
        raise
    except (pymysql.Error, OSError) as error:
        raise CapabilityConflict(mysql_code(error, default_code)) from None


def read_only_session(connection: Any, timeout_ms: int) -> None:
    """START TRANSACTION READ ONLY with a statement time limit (milliseconds)."""
    cursor = connection.cursor()
    try:
        cursor.execute("SET SESSION time_zone = '+00:00'")
        try:
            cursor.execute("SET SESSION MAX_EXECUTION_TIME = %s", (int(timeout_ms),))
        except pymysql.Error:  # MariaDB: seconds, other variable
            cursor.execute("SET SESSION max_statement_time = %s", (max(1, timeout_ms // 1000),))
        cursor.execute("START TRANSACTION READ ONLY")
    finally:
        cursor.close()


def quote(name: str) -> str:
    """A backtick-quoted identifier; names are validated so a backtick can never appear."""
    if not name or "`" in name or "\x00" in name or len(name) > 64:
        raise CapabilityConflict("identifier_invalid")
    return "`" + name + "`"
