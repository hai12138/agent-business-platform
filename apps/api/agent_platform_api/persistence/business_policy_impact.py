"""Trusted single-version read after parent/source/version/publication authorization.

The caller owns current permission checks in the shared transaction. No discovery API.
"""
from uuid import UUID

import psycopg
from pydantic import ValidationError

from agent_platform_api.business.domain import ResourceKind
from agent_platform_api.business.errors import BusinessNotFound, ModelingError
from agent_platform_api.business.policy_definition import PolicyReference
from agent_platform_api.business.policy_impact import PolicyImpactItem
from agent_platform_api.business.policy_repository import PolicyReadUnavailable

from .business_policy_repository import PostgresBusinessPolicyRepository
from .business_repository import PostgresBusinessRepository
from .connection import platform_connection


class PostgresBusinessPolicyImpact:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def for_version(self, business_id: UUID, policy_id: UUID, business_version_id: UUID
                    ) -> tuple[PolicyImpactItem, ...] | None:
        try:
            with platform_connection(self._dsn) as c, c.transaction():
                latch = c.execute(
                    "SELECT singleton FROM platform_access.state FOR UPDATE").fetchone()
                if latch is None:
                    raise PolicyReadUnavailable("policy_store_unavailable")
                policies = PostgresBusinessPolicyRepository(self._dsn)
                if policies.head(business_id, policy_id) is None:
                    return None
                source = PostgresBusinessRepository(self._dsn).version(
                    business_id, business_version_id)
                if (source.business_id, source.id) != (business_id, business_version_id):
                    raise PolicyReadUnavailable("policy_store_unavailable")
                versions = {int(PolicyReference(resource_id=policy_id, version=d.version).version)
                            for d in source.dependencies
                            if d.kind == ResourceKind.POLICY and d.resource_id == policy_id}
                for version in versions:
                    if policies.version(business_id, policy_id, version) is None:
                        raise PolicyReadUnavailable("policy_store_unavailable")
                # Publication existence is a retained fact, independent of lifecycle enabled.
                published = c.execute(
                    "SELECT EXISTS(SELECT 1 FROM platform_publication.publications p "
                    "JOIN platform_publication.candidates c ON c.id=p.candidate_id "
                    "WHERE c.business_id=%s AND p.business_version_id=%s)",
                    (business_id, business_version_id)).fetchone()
                if published is None:
                    raise PolicyReadUnavailable("policy_store_unavailable")
                return tuple(PolicyImpactItem(business_version_id=business_version_id,
                    policy_version=v, release_state="published" if published[0] else "frozen")
                    for v in sorted(versions))
        except BusinessNotFound:
            return None
        except (psycopg.Error, ModelingError, ValidationError, ValueError):
            raise PolicyReadUnavailable("policy_store_unavailable") from None
