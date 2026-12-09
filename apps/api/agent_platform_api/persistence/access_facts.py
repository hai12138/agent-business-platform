from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import psycopg
from psycopg.rows import dict_row

from agent_platform_api.authorization.catalog import ACTION_CATALOG
from agent_platform_api.authorization.domain import (
    MembershipFacts,
    ModelAdvisoryFacts,
    PermissionDomain,
    PrincipalFacts,
    ResourceFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.request_scope import memoized

from .connection import platform_connection
from .visitor_filter import visitor_schema_present

_PLATFORM_TYPES = frozenset(
    action.resource_type for action in ACTION_CATALOG if action.domain is PermissionDomain.PLATFORM
)
_BUSINESS_TYPES = frozenset(
    action.resource_type for action in ACTION_CATALOG if action.domain is PermissionDomain.BUSINESS
)

# Fixed statement selection is not interpolation: every caller value is a bound parameter.
_RESOURCE_QUERIES = {
    "business_definition": """SELECT id, owner_id AS platform_user_id
        FROM platform_business.businesses WHERE id = %s""",
    # S3 deploy selectors are stored Business IDs, not deployment IDs. Match
    # RuntimeAuthorization's ownerless facts: Business ownership grants no deploy action.
    "workflow_deployment": "SELECT id FROM platform_business.businesses WHERE id = %s",
    "platform_user": "SELECT id, status FROM platform_identity.platform_users WHERE id = %s",
    # Profile ownership is the existing typed Human, including before a profile exists.
    "platform_user_profile": """SELECT id, id AS platform_user_id
        FROM platform_identity.platform_users WHERE id = %s""",
    "identity_provider": "SELECT id FROM platform_identity.identity_providers WHERE id = %s",
    "identity_binding": """SELECT id, platform_user_id FROM platform_identity.identity_bindings
        WHERE id = %s""",
    "service_identity": "SELECT id FROM platform_identity.service_identities WHERE id = %s",
    "service_identity_binding": """SELECT id, service_identity_id
        FROM platform_access.service_identity_bindings WHERE id = %s""",
    "organization": """SELECT id, status FROM platform_organization.organizations
        WHERE id = %s""",
    "organization_unit": """SELECT id, organization_id FROM platform_organization.organization_units
        WHERE id = %s""",
    "organization_membership": """SELECT id, platform_user_id, organization_unit_id
        FROM platform_organization.organization_memberships WHERE id = %s""",
    "external_organization_binding": """SELECT id, organization_id, organization_unit_id
        FROM platform_organization.external_organization_bindings WHERE id = %s""",
    "platform_role": "SELECT id FROM platform_role.platform_roles WHERE id = %s",
    "business_role": "SELECT id FROM platform_role.business_roles WHERE id = %s",
    "platform_role_assignment": """SELECT id, platform_user_id
        FROM platform_role.platform_role_assignments WHERE id = %s""",
    "business_role_assignment": """SELECT id, platform_user_id
        FROM platform_role.business_role_assignments WHERE id = %s""",
    "service_role_assignment": """SELECT id, service_identity_id
        FROM platform_access.service_role_assignments WHERE id = %s""",
    "permission_policy": "SELECT id FROM platform_access.policy_revisions WHERE id = %s",
}

_PATH_SQL = """WITH RECURSIVE path AS (
    SELECT id, organization_id, parent_id, status, ARRAY[id] AS seen, false AS cycle
    FROM platform_organization.organization_units WHERE id = %s
    UNION ALL
    SELECT parent.id, parent.organization_id, parent.parent_id, parent.status,
           path.seen || parent.id, parent.id = ANY(path.seen)
    FROM platform_organization.organization_units parent
    JOIN path ON parent.id = path.parent_id WHERE NOT path.cycle
)
SELECT path.*, organization.status AS organization_status
FROM path LEFT JOIN platform_organization.organizations organization
ON organization.id = path.organization_id
ORDER BY cardinality(path.seen) DESC"""


@dataclass(frozen=True, slots=True)
class _UnitPath:
    organization_id: UUID | None = None
    ids: tuple[UUID, ...] = ()
    enabled: bool = False
    complete: bool = False


class PostgresPrincipalDirectory:
    """Current authoritative platform facts; no provider claims, caches or runtime fixtures."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def resolve(self, issuer: str, subject: str) -> Subject | None:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            rows = connection.execute(
                """SELECT binding.platform_user_id AS id, 'human' AS kind, human.status
                   FROM platform_identity.identity_bindings binding
                   JOIN platform_identity.identity_providers provider
                        ON provider.id = binding.identity_provider_id
                   LEFT JOIN platform_identity.platform_users human
                        ON human.id = binding.platform_user_id
                   WHERE provider.issuer = %s AND binding.subject = %s
                     AND provider.status = 'enabled' AND binding.status = 'enabled'
                   UNION ALL
                   SELECT binding.service_identity_id AS id, 'service' AS kind, service.status
                   FROM platform_access.service_identity_bindings binding
                   JOIN platform_identity.identity_providers provider
                        ON provider.id = binding.identity_provider_id
                   LEFT JOIN platform_identity.service_identities service
                        ON service.id = binding.service_identity_id
                   WHERE provider.issuer = %s AND binding.subject = %s
                     AND provider.status = 'enabled' AND binding.status = 'enabled'""",
                (issuer, subject, issuer, subject),
            ).fetchall()
            if len(rows) != 1 or rows[0]["status"] != "enabled":
                return None
            return Subject(rows[0]["id"], SubjectKind(rows[0]["kind"]))

    def agent_tenant(self, agent_id: UUID) -> UUID | None:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                "SELECT tenant_id FROM platform_agent.agents WHERE id = %s", (agent_id,)
            ).fetchone()
        return None if row is None else row["tenant_id"]

    def tenant_names(self, ids: tuple[UUID, ...] | None) -> list[tuple[UUID, str]]:
        """Enabled root organizations (all, or only `ids`), for the tenant selector."""
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            rows = connection.execute(
                "SELECT id, name FROM platform_organization.organizations "
                "WHERE status = 'enabled' AND (%s::uuid[] IS NULL OR id = ANY(%s::uuid[])) "
                "ORDER BY name, id",
                (list(ids) if ids is not None else None, list(ids) if ids is not None else None),
            ).fetchall()
        return [(row["id"], row["name"]) for row in rows]

    def principal(self, subject: Subject) -> PrincipalFacts:
        return memoized(("principal", id(self), subject), lambda: self._principal(subject))

    def _principal(self, subject: Subject) -> PrincipalFacts:
        if subject.kind not in (SubjectKind.HUMAN, SubjectKind.SERVICE):
            return PrincipalFacts(subject, enabled=False, facts_complete=False)
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            if subject.kind is SubjectKind.HUMAN:
                row = connection.execute(
                    "SELECT status FROM platform_identity.platform_users WHERE id = %s",
                    (subject.id,),
                ).fetchone()
            else:
                row = connection.execute(
                    "SELECT status, tenant_id AS tenant "
                    "FROM platform_identity.service_identities WHERE id = %s",
                    (subject.id,),
                ).fetchone()
            if row is None:
                return PrincipalFacts(subject, enabled=False, facts_complete=False)
            if row["status"] != "enabled":
                return PrincipalFacts(subject, enabled=False)
            if subject.kind is SubjectKind.SERVICE:
                roles = connection.execute(
                    """SELECT role.id FROM platform_access.service_role_assignments assignment
                       JOIN platform_role.business_roles role ON role.id = assignment.role_id
                       WHERE assignment.service_identity_id = %s AND assignment.status = 'active'
                         AND assignment.revoked_at IS NULL AND role.status = 'active'
                       ORDER BY role.id""",
                    (subject.id,),
                ).fetchall()
                return PrincipalFacts(
                    subject,
                    enabled=True,
                    business_roles=tuple(role["id"] for role in roles),
                    tenant_ids=(row["tenant"],) if row.get("tenant") else (),
                )
            platform_roles = connection.execute(
                """SELECT role.id FROM platform_role.platform_role_assignments assignment
                   JOIN platform_role.platform_roles role ON role.id = assignment.role_id
                   WHERE assignment.platform_user_id = %s AND assignment.status = 'active'
                     AND assignment.revoked_at IS NULL AND role.status = 'active'
                   ORDER BY role.id""",
                (subject.id,),
            ).fetchall()
            business_roles = connection.execute(
                """SELECT role.id FROM platform_role.business_role_assignments assignment
                   JOIN platform_role.business_roles role ON role.id = assignment.role_id
                   WHERE assignment.platform_user_id = %s AND assignment.status = 'active'
                     AND assignment.revoked_at IS NULL AND role.status = 'active'
                   ORDER BY role.id""",
                (subject.id,),
            ).fetchall()
            records = connection.execute(
                """SELECT organization_unit_id, status, effective_from, effective_to
                   FROM platform_organization.organization_memberships
                   WHERE platform_user_id = %s ORDER BY created_at, id""",
                (subject.id,),
            ).fetchall()
            memberships: list[MembershipFacts] = []
            complete = True
            for record in records:
                path = _unit_path(connection, record["organization_unit_id"])
                complete = complete and path.complete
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
            led = connection.execute(
                "SELECT id FROM platform_organization.organization_units "
                "WHERE leader_user_id = %s AND status = 'enabled' ORDER BY id",
                (subject.id,),
            ).fetchall() if _has_leader_column(connection) else []
            tenants = _tenant_ids(memberships, datetime.now(UTC))
            if not tenants and visitor_schema_present(connection):
                # The tenant's system visitor user belongs to exactly that tenant, without a
                # membership row (it appears in no organization listing).
                owned = connection.execute(
                    "SELECT tenant_id FROM platform_visitor.system_users "
                    "WHERE platform_user_id = %s",
                    (subject.id,),
                ).fetchone()
                if owned is not None:
                    tenants = (owned["tenant_id"],)
            return PrincipalFacts(
                subject,
                enabled=True,
                platform_roles=tuple(role["id"] for role in platform_roles),
                business_roles=tuple(role["id"] for role in business_roles),
                memberships=tuple(memberships),
                facts_complete=complete,
                leader_of=tuple(unit["id"] for unit in led),
                tenant_ids=tenants,
            )

    def resource(
        self,
        resource_type: str,
        resource_id: UUID | None,
        environment: str = "default",
        administrative: bool = False,
    ) -> ResourceFacts:
        from agent_platform_api.authorization.menus import MENU_ACTIONS

        if resource_type in {kind for kind, _ in MENU_ACTIONS}:
            return ResourceFacts(
                resource_type,
                PermissionDomain.PLATFORM,
                environment=environment,
                facts_complete=resource_id is None,
            )
        domain = (
            PermissionDomain.BUSINESS
            if resource_type in _BUSINESS_TYPES
            else PermissionDomain.PLATFORM
        )
        missing = ResourceFacts(
            resource_type,
            domain,
            resource_id,
            environment,
            administrative_lifecycle=administrative,
            facts_complete=False,
        )
        if resource_type == "workflow_deployment" and environment != "TEST":
            return missing
        if resource_type in ("model_registry", "model_policy", "model_credential"):
            return self._model_resource(resource_type, resource_id, environment, missing)
        if resource_type not in _PLATFORM_TYPES:
            # Runtime resources require their future authoritative directory, never invented facts.
            return missing
        if resource_id is None:
            # No profile collection authority: only exact, persisted Human targets are valid.
            if resource_type == "platform_user_profile":
                return missing
            return ResourceFacts(
                resource_type,
                domain,
                environment=environment,
                administrative_lifecycle=administrative,
            )
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            statement = _RESOURCE_QUERIES.get(resource_type)
            if statement is None:
                return missing
            row = connection.execute(statement, (resource_id,)).fetchone()
            if row is None:
                return missing
            owner = None
            if resource_type == "platform_user":
                owner = Subject(resource_id, SubjectKind.HUMAN)
            elif resource_type == "service_identity":
                owner = Subject(resource_id, SubjectKind.SERVICE)
            elif row.get("platform_user_id") is not None:
                owner = Subject(row["platform_user_id"], SubjectKind.HUMAN)
            elif row.get("service_identity_id") is not None:
                owner = Subject(row["service_identity_id"], SubjectKind.SERVICE)
            unit_id = (
                resource_id
                if resource_type == "organization_unit"
                else (row.get("organization_unit_id"))
            )
            organization_id = row.get("organization_id")
            organization_enabled = None
            ancestors: tuple[UUID, ...] = ()
            complete = True
            if unit_id is not None:
                path = _unit_path(connection, unit_id)
                organization_id, ancestors = path.organization_id, path.ids
                organization_enabled, complete = path.enabled, path.complete
            elif resource_type == "organization":
                organization_id = resource_id
                organization_enabled = row["status"] == "enabled"
            elif organization_id is not None:
                organization = connection.execute(
                    "SELECT status FROM platform_organization.organizations WHERE id = %s",
                    (organization_id,),
                ).fetchone()
                complete = organization is not None
                organization_enabled = (
                    organization is not None and organization["status"] == "enabled"
                )
            return ResourceFacts(
                resource_type,
                domain,
                resource_id,
                environment,
                organization_id=organization_id,
                unit_id=unit_id,
                ancestor_ids=ancestors,
                organization_enabled=organization_enabled,
                owner=owner,
                administrative_lifecycle=administrative,
                facts_complete=complete,
            )

    def _model_resource(
        self, kind: str, identity: UUID | None, environment: str, missing: ResourceFacts
    ) -> ResourceFacts:
        if identity is None:
            return (
                missing
                if kind == "model_credential"
                else ResourceFacts(kind, PermissionDomain.PLATFORM, environment=environment)
            )
        table = (
            "platform_model_governance.policy"
            if kind == "model_policy"
            else "platform_model_governance.registry"
        )
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            available = connection.execute("SELECT to_regclass(%s) AS name", (table,)).fetchone()
            if available is None or available["name"] is None:
                return missing
            # Selection is closed above; every external identifier is bound.
            row = connection.execute(
                "SELECT id,environment,disabled FROM " + table + " WHERE id=%s", (identity,)
            ).fetchone()
            if row is None:
                return missing
            child_exists: bool | None = None
            owner = None
            if kind != "model_policy":
                available = connection.execute(
                    "SELECT to_regclass('platform_model_credentials.owner') AS name"
                ).fetchone()
                if available is not None and available["name"] is not None:
                    child = connection.execute(
                        "SELECT owner_id FROM platform_model_credentials.owner "
                        "WHERE registry_id=%s",
                        (identity,),
                    ).fetchone()
                    child_exists = child is not None
                    if child is not None:
                        owner = Subject(child["owner_id"], SubjectKind.HUMAN)
            return ResourceFacts(
                kind,
                PermissionDomain.PLATFORM,
                identity,
                row["environment"],
                owner=owner if kind == "model_credential" else None,
                facts_complete=kind != "model_credential" or child_exists is not None,
                model_advisory=ModelAdvisoryFacts(row["disabled"], child_exists, owner),
            )


def _unit_path(connection: psycopg.Connection[dict[str, Any]], unit_id: UUID) -> _UnitPath:
    rows = connection.execute(_PATH_SQL, (unit_id,)).fetchall()
    if not rows:
        return _UnitPath()
    organization_id = rows[-1]["organization_id"]
    complete = rows[0]["parent_id"] is None and all(
        not row["cycle"]
        and row["organization_id"] == organization_id
        and row["organization_status"] is not None
        for row in rows
    )
    return _UnitPath(
        organization_id,
        tuple(row["id"] for row in rows),
        enabled=complete
        and all(
            row["status"] == "enabled" and row["organization_status"] == "enabled" for row in rows
        ),
        complete=complete,
    )


def _has_leader_column(connection: Any) -> bool:
    row = connection.execute(
        "SELECT EXISTS (SELECT 1 FROM pg_attribute WHERE "
        "attrelid = 'platform_organization.organization_units'::regclass "
        "AND attname = 'leader_user_id' AND NOT attisdropped) AS present"
    ).fetchone()
    return bool(row and row["present"])


def _tenant_ids(memberships: list[MembershipFacts], at: datetime) -> tuple[UUID, ...]:
    """Root organizations of active, enabled, currently effective memberships."""
    return tuple(
        sorted(
            {
                m.organization_id
                for m in memberships
                if m.active
                and m.enabled
                and (m.effective_from is None or m.effective_from <= at)
                and (m.effective_to is None or at < m.effective_to)
            }
        )
    )
