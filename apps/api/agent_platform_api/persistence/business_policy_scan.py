"""Bounded fixed-query scans. Callers own authorization before reading each projection."""
from collections.abc import Iterator
from typing import Any
from uuid import UUID

import psycopg

from agent_platform_api.business.policy_repository import PolicyReadUnavailable

from .connection import platform_connection

_POLICIES = """SELECT h.id FROM platform_business_policy.heads h
 JOIN platform_business_policy.versions v ON (v.policy_id,v.business_id,v.version)=
 (h.id,h.business_id,h.current_version) WHERE h.business_id=%s
 AND (strpos(lower(v.definition->>'name'),lower(%s))>0 OR h.id::text=%s)
 AND (%s::uuid IS NULL OR h.id>%s::uuid) ORDER BY h.id LIMIT 64"""
_VERSIONS = """SELECT v.version FROM platform_business_policy.versions v
 JOIN platform_business_policy.heads h ON (h.id,h.business_id)=(v.policy_id,v.business_id)
 WHERE v.business_id=%s AND v.policy_id=%s AND v.version<=h.current_version
 AND (%s::numeric IS NULL OR v.version<%s::numeric) ORDER BY v.version DESC LIMIT 64"""
_SNAPSHOTS = """SELECT id FROM platform_business.versions WHERE business_id=%s
 AND (%s::uuid IS NULL OR id>%s::uuid) ORDER BY id LIMIT 64"""


class PostgresBusinessPolicyScan:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def _scan(self, statement: str, parameters: tuple[object, ...]) -> Iterator[Any]:
        after = None
        try:
            while True:
                with platform_connection(self._dsn) as c:
                    rows = c.execute(statement, (*parameters, after, after)).fetchall()
                for row in rows:
                    yield row[0]
                if len(rows) < 64:
                    return
                after = rows[-1][0]
        except psycopg.Error:
            raise PolicyReadUnavailable("policy_store_unavailable") from None

    def policies(self, business_id: UUID, query: str = "") -> Iterator[UUID]:
        yield from self._scan(_POLICIES, (business_id, query, query))

    def versions(self, business_id: UUID, policy_id: UUID) -> Iterator[int]:
        yield from self._scan(_VERSIONS, (business_id, policy_id))

    def snapshots(self, business_id: UUID) -> Iterator[UUID]:
        yield from self._scan(_SNAPSHOTS, (business_id,))
