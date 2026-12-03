from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid5

from psycopg.rows import dict_row, tuple_row

from agent_platform_api.authorization.domain import MembershipFacts, ResourceFacts
from agent_platform_api.authorization.tenancy import PLATFORM_SHARED, UNRESOLVED, Unresolved
from agent_platform_api.request_scope import memoized

from .access_facts import _tenant_ids, _unit_path
from .connection import platform_connection

# One id -> tenant statement per resource type. Every statement takes the resource id once and
# returns zero or one row of (tenant_id); platform-scoped egress policies return a NULL tenant.
_BY_ID = {
    "business_definition": "SELECT tenant_id FROM platform_business.businesses WHERE id = %s",
    "workflow_deployment": "SELECT tenant_id FROM platform_business.businesses WHERE id = %s",
    "business_publication": (
        "SELECT b.tenant_id FROM platform_business.versions v "
        "JOIN platform_business.businesses b ON b.id = v.business_id WHERE v.id = %s"
    ),
    "runtime_test_instance": (
        "SELECT b.tenant_id FROM platform_runtime.instances i "
        "JOIN platform_business.businesses b ON b.id = i.business_id WHERE i.id = %s"
    ),
    "agent_definition": "SELECT tenant_id FROM platform_agent.agents WHERE id = %s",
    "agent_test_runtime": (
        "SELECT a.tenant_id FROM platform_agent.versions v "
        "JOIN platform_agent.agents a ON a.id = v.agent_id WHERE v.id = %s"
    ),
    "knowledge_asset": "SELECT tenant_id FROM platform_content.asset WHERE id = %s",
    "data_source": "SELECT tenant_id FROM platform_integration.sources WHERE id = %s",
    "dataset": "SELECT tenant_id FROM platform_dataset.datasets WHERE id = %s",
    "data_egress_policy": (
        "SELECT CASE WHEN payload->>'scope' = 'platform' THEN NULL ELSE tenant_id END "
        "FROM platform_egress.policies WHERE id = %s ORDER BY revision DESC LIMIT 1"
    ),
    "plugin_manifest": "SELECT tenant_id FROM platform_plugins.manifest WHERE id = %s",
    "notification_channel": "SELECT tenant_id FROM platform_channel.channel WHERE id = %s",
    "service_identity": "SELECT tenant_id FROM platform_identity.service_identities WHERE id = %s",
    "service_identity_binding": (
        "SELECT s.tenant_id FROM platform_access.service_identity_bindings x "
        "JOIN platform_identity.service_identities s ON s.id = x.service_identity_id "
        "WHERE x.id = %s"
    ),
    "service_role_assignment": (
        "SELECT s.tenant_id FROM platform_access.service_role_assignments x "
        "JOIN platform_identity.service_identities s ON s.id = x.service_identity_id "
        "WHERE x.id = %s"
    ),
}

# agent_release / conversation_channel_binding ids are release candidate, deployment or
# channel rows, each of which belongs to one agent.
_RELEASE = (
    "SELECT a.tenant_id FROM platform_agent.agents a WHERE a.id = ("
    "SELECT v.agent_id FROM platform_release.candidate c "
    "JOIN platform_agent.versions v ON v.id = c.agent_version_id WHERE c.id = %(id)s "
    "UNION ALL SELECT agent_id FROM platform_release.deployment WHERE id = %(id)s "
    "UNION ALL SELECT agent_id FROM platform_release.channel WHERE id = %(id)s LIMIT 1)"
)

_ORGANIZATION_TYPES = frozenset(
    {
        "organization",
        "organization_unit",
        "organization_membership",
        "external_organization_binding",
    }
)


class PostgresTenantResolver:
    """Maps a resource to its tenant (root organization) from authoritative rows."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def tenant_of(self, resource: ResourceFacts) -> UUID | None | Unresolved:
        kind, identity = resource.resource_type, resource.id
        if kind in PLATFORM_SHARED:
            return None
        if resource.business_id is not None:
            return self._cached(
                "business_definition", resource.business_id, _BY_ID["business_definition"]
            )
        if kind in _ORGANIZATION_TYPES:
            return resource.organization_id
        if kind == "file":
            # platform_content.file rows are owned by one person (owner_id) and have no asset or
            # tenant column; they are not tenant resources.
            return None
        if identity is None:
            return None
        if kind == "enterprise_capability":
            return self._capability(identity)
        if kind in ("agent_release", "conversation_channel_binding"):
            return self._lookup(("release", identity), _RELEASE, {"id": identity})
        statement = _BY_ID.get(kind)
        if statement is None:
            return UNRESOLVED
        return self._cached(kind, identity, statement)

    def person_tenants(self, user_id: UUID) -> tuple[UUID, ...]:
        """Same rule as `PrincipalFacts.tenant_ids`: active, in-window, enabled-path memberships."""

        def load() -> tuple[UUID, ...]:
            with platform_connection(self._dsn, row_factory=dict_row) as connection:
                records = connection.execute(
                    """SELECT organization_unit_id, status, effective_from, effective_to
                       FROM platform_organization.organization_memberships
                       WHERE platform_user_id = %s""",
                    (user_id,),
                ).fetchall()
                memberships = []
                for record in records:
                    path = _unit_path(connection, record["organization_unit_id"])
                    if path.organization_id is not None:
                        memberships.append(
                            MembershipFacts(
                                path.organization_id,
                                record["organization_unit_id"],
                                path.ids,
                                enabled=path.enabled,
                                active=record["status"] == "active",
                                effective_from=record["effective_from"],
                                effective_to=record["effective_to"],
                            )
                        )
            return _tenant_ids(memberships, datetime.now(UTC))

        return memoized(("person_tenants", self._dsn, user_id), load)

    def _cached(self, kind: str, identity: UUID, statement: str) -> UUID | None | Unresolved:
        return self._lookup((kind, identity), statement, (identity,))

    def _lookup(
        self, key: object, statement: str, parameters: Sequence[Any] | Mapping[str, Any]
    ) -> UUID | None | Unresolved:
        def load() -> UUID | None | Unresolved:
            with platform_connection(self._dsn, row_factory=tuple_row) as connection:
                row = connection.execute(statement, parameters).fetchone()
            if row is None:
                return UNRESOLVED
            value: UUID | None = row[0]
            return value

        return memoized(("tenant_of", self._dsn, key), load)

    def _capability(self, identity: UUID) -> UUID | None | Unresolved:
        """The id is uuid5(capability id, 'enterprise-capability-version:<version>')."""

        def load() -> UUID | None | Unresolved:
            with platform_connection(self._dsn, row_factory=tuple_row) as connection:
                rows = connection.execute(
                    "SELECT id, version, tenant_id FROM platform_capability.catalog"
                ).fetchall()
            for capability_id, version, tenant in rows:
                if uuid5(capability_id, f"enterprise-capability-version:{version}") == identity:
                    value: UUID | None = tenant
                    return value
            return UNRESOLVED

        return memoized(("tenant_of", self._dsn, "capability", identity), load)
