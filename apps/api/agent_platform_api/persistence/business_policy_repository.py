"""Parent-qualified immutable reads; caller owns authorization, never inferred here."""
from typing import Any
from uuid import UUID

import psycopg
from psycopg.rows import dict_row

from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.business.policy_definition import PolicyHead, PolicyVersion
from agent_platform_api.business.policy_repository import PolicyReadUnavailable

from .connection import platform_connection

_SELECT = """SELECT h.id,h.business_id,h.current_version,h.enabled,h.etag,
    v.version,v.definition,v.created_by,v.created_at,
    COALESCE((SELECT jsonb_agg(jsonb_build_object('resource_id',d.role_id,
        'version',d.role_version) ORDER BY d.role_id)
        FROM platform_business_policy.role_dependencies d WHERE
        (d.policy_id,d.business_id,d.version)=(v.policy_id,v.business_id,v.version)),
        '[]'::jsonb) AS dependencies
    FROM platform_business_policy.heads h JOIN platform_business_policy.versions v
        ON v.policy_id=h.id AND v.business_id=h.business_id
        AND v.version=COALESCE(%s::numeric,h.current_version) AND v.version<=h.current_version
    WHERE h.business_id=%s AND h.id=%s"""
Record = tuple[PolicyHead, PolicyVersion, tuple[ResourceReference, ...]]


def _decode(row: dict[str, Any]) -> Record:
    try:
        head = PolicyHead(**{k: row[k] for k in (
            "id", "business_id", "current_version", "enabled", "etag")})
        selected = PolicyVersion(policy_id=head.id, business_id=head.business_id,
            version=row["version"], definition=row["definition"],
            created_by=row["created_by"], created_at=row["created_at"])
        dependencies = tuple(ResourceReference.model_validate(v) for v in row["dependencies"])
        expected = selected.definition.any_of_roles
        if (selected.definition.model_dump(mode="json", exclude_none=True) != row["definition"]
            or len(dependencies) != len(expected)
            or {(r.resource_id, r.version) for r in dependencies}
                != {(r.resource_id, r.version) for r in expected}):
            raise ValueError("inconsistent_policy_projection")
        return head, selected, dependencies
    except (ValueError, KeyError, TypeError):
        raise PolicyReadUnavailable("policy_store_unavailable") from None


def _exact(version: int) -> int:
    if type(version) is not int or version <= 0:
        raise ValueError("policy_version_invalid")
    return version


class PostgresBusinessPolicyRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def _read(self, business_id: UUID, policy_id: UUID, version: int | None) -> Record | None:
        try:
            # Reuses the existing shared security transaction; one statement snapshot.
            with platform_connection(self._dsn, row_factory=dict_row) as connection:
                row = connection.execute(_SELECT, (version, business_id, policy_id)).fetchone()
                return None if row is None else _decode(row)
        except psycopg.Error:
            raise PolicyReadUnavailable("policy_store_unavailable") from None

    def head(self, business_id: UUID, policy_id: UUID) -> PolicyHead | None:
        result = self._read(business_id, policy_id, None)
        return result[0] if result else None

    def version(self, business_id: UUID, policy_id: UUID, version: int) -> PolicyVersion | None:
        result = self._read(business_id, policy_id, _exact(version))
        return result[1] if result else None

    def role_dependencies(
        self, business_id: UUID, policy_id: UUID, version: int
    ) -> tuple[ResourceReference, ...] | None:
        result = self._read(business_id, policy_id, _exact(version))
        return result[2] if result else None
