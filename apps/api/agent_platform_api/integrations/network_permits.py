"""Network permits an administrator pins in the page: the server resolves the host once, checks the
addresses with the same rules as operator settings and stores them (with an immutable event). The
effective permits of the runtime are the operator settings plus these."""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable
from typing import Any
from uuid import UUID, uuid4

from pydantic import Field, ValidationError

from agent_platform_api.capability.errors import CapabilityConflict, CapabilityNotFound
from agent_platform_api.capability.models import ContractModel
from agent_platform_api.persistence.connection import platform_connection

from .settings import NetworkPermitSetting

Resolver = Callable[[str, int], list[str]]


def resolve_addresses(host: str, port: int) -> list[str]:
    try:
        records = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError:
        raise CapabilityConflict("host_not_resolved") from None
    return sorted({str(record[4][0]) for record in records})


class PermitInput(ContractModel):
    host: str = Field(min_length=1, max_length=253, pattern="^[A-Za-z0-9.:-]+$")
    port: int = Field(ge=1, le=65535)
    database: str | None = Field(default=None, pattern="^[A-Za-z_][A-Za-z0-9_$]{0,63}$")


class PermitView(ContractModel):
    id: UUID
    source_id: UUID
    host: str
    port: int
    database: str | None
    addresses: tuple[str, ...]
    revision: int
    resolved_at: str


def checked_addresses(source_id: UUID, body: PermitInput, found: list[str]) -> list[str]:
    """The pinned set: the same unsafe-destination rules as operator permit settings."""
    if not found:
        raise CapabilityConflict("host_not_resolved")
    try:
        NetworkPermitSetting(
            source_id=source_id,
            environment="TEST",
            host=body.host,
            port=body.port,
            addresses=tuple(found),
            database=body.database,
        )
    except ValidationError:
        raise CapabilityConflict("destination_unsafe") from None
    return [str(ipaddress.ip_address(address)) for address in found][:20]


class NetworkPermitStore:
    def __init__(self, dsn: str, resolver: Resolver = resolve_addresses) -> None:
        self._dsn, self._resolver = dsn, resolver

    @staticmethod
    def _view(row: Any) -> PermitView:
        return PermitView(
            id=row["id"],
            source_id=row["source_id"],
            host=row["host"],
            port=row["port"],
            database=row["database"],
            addresses=tuple(row["addresses"]),
            revision=row["revision"],
            resolved_at=row["resolved_at"].isoformat(),
        )

    def pin(
        self, source_id: UUID, body: PermitInput, *, actor_id: UUID, trace_id: UUID
    ) -> PermitView:
        addresses = checked_addresses(source_id, body, self._resolver(body.host, body.port))
        from psycopg.rows import dict_row

        with platform_connection(self._dsn, row_factory=dict_row) as c:
            existing = c.execute(
                "SELECT id, revision FROM platform_integration.network_permits"
                " WHERE source_id = %s AND host = %s AND port = %s"
                " AND database IS NOT DISTINCT FROM %s FOR UPDATE",
                (source_id, body.host, body.port, body.database),
            ).fetchone()
            if existing is None:
                row = c.execute(
                    "INSERT INTO platform_integration.network_permits"
                    " (id, source_id, host, port, database, addresses, created_by)"
                    " VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING *",
                    (uuid4(), source_id, body.host, body.port, body.database, addresses, actor_id),
                ).fetchone()
                action = "pinned"
            else:
                row = c.execute(
                    "UPDATE platform_integration.network_permits SET addresses = %s,"
                    " revision = revision + 1, resolved_at = now() WHERE id = %s RETURNING *",
                    (addresses, existing["id"]),
                ).fetchone()
                action = "resolved_again"
            assert row is not None
            self._event(c, row, action, actor_id, trace_id)
        return self._view(row)

    def resolve_again(self, permit_id: UUID, *, actor_id: UUID, trace_id: UUID) -> PermitView:
        current = self.get(permit_id)
        return self.pin(
            current.source_id,
            PermitInput(host=current.host, port=current.port, database=current.database),
            actor_id=actor_id,
            trace_id=trace_id,
        )

    def get(self, permit_id: UUID) -> PermitView:
        from psycopg.rows import dict_row

        with platform_connection(self._dsn, row_factory=dict_row) as c:
            row = c.execute(
                "SELECT * FROM platform_integration.network_permits WHERE id = %s", (permit_id,)
            ).fetchone()
        if row is None:
            raise CapabilityNotFound("permit_not_found")
        return self._view(row)

    def for_source(self, source_id: UUID) -> tuple[PermitView, ...]:
        from psycopg.rows import dict_row

        with platform_connection(self._dsn, row_factory=dict_row) as c:
            rows = c.execute(
                "SELECT * FROM platform_integration.network_permits WHERE source_id = %s"
                " ORDER BY host, port, database NULLS FIRST",
                (source_id,),
            ).fetchall()
        return tuple(self._view(row) for row in rows)

    def all(self) -> tuple[PermitView, ...]:
        from psycopg.rows import dict_row

        with platform_connection(self._dsn, row_factory=dict_row) as c:
            present = c.execute(
                "SELECT to_regclass('platform_integration.network_permits') IS NOT NULL AS present"
            ).fetchone()
            if present is None or not present["present"]:
                return ()  # a database that has not been migrated to 0171 has no stored permits
            rows = c.execute("SELECT * FROM platform_integration.network_permits").fetchall()
        return tuple(self._view(row) for row in rows)

    @staticmethod
    def _event(c: Any, row: Any, action: str, actor_id: UUID, trace_id: UUID) -> None:
        c.execute(
            "INSERT INTO platform_integration.network_permit_events"
            " (permit_id, source_id, action, host, port, addresses, actor_id, trace_id)"
            " VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
            (row["id"], row["source_id"], action, row["host"], row["port"], row["addresses"],
             actor_id, trace_id),
        )  # fmt: skip

    def events(self, permit_id: UUID) -> list[dict[str, Any]]:
        from psycopg.rows import dict_row

        with platform_connection(self._dsn, row_factory=dict_row) as c:
            return list(
                c.execute(
                    "SELECT action, host, port, addresses, actor_id FROM"
                    " platform_integration.network_permit_events WHERE permit_id = %s"
                    " ORDER BY sequence",
                    (permit_id,),
                ).fetchall()
            )
