"""Operator-only explicit V1 promotion/default setup. Never called by an HTTP route."""

from dataclasses import dataclass
from uuid import UUID, uuid4

from psycopg.rows import dict_row

from agent_platform_api.authorization.catalog import ADMIN_ACTIONS
from agent_platform_api.authorization.domain import (
    DataScope,
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.events.context import event_context
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.role.service import PlatformRoleService

from .access_repository import PostgresAccessRepository
from .connection import platform_connection
from .identity_repository import PostgresIdentityRepository
from .role_repository import PostgresPlatformRoleRepository


@dataclass(frozen=True)
class AdminSetup:
    id: UUID
    issuer: str
    environment: str
    username: str
    external_subject: str | None
    platform_user_id: UUID | None
    stage: str


class InstallationAdminRepository:
    def __init__(self, dsn: str) -> None:
        self.dsn = dsn

    def promote(
        self,
        user: UUID,
        actor: UUID,
        *,
        expected_version: int,
        issuer: str,
        environment: str,
        trace: UUID,
    ) -> UUID:
        with (
            event_context(actor_id=actor, actor_kind="human", trace_id=trace),
            platform_connection(self.dsn, exclusive=True) as c,
        ):
            access = PostgresAccessRepository(self.dsn)
            if access.trust_configuration() != (environment, issuer):
                raise ValueError("installation_boundary_mismatch")
            bound = c.execute(
                """SELECT 1 FROM platform_identity.platform_users u JOIN
                platform_identity.identity_bindings b ON b.platform_user_id=u.id JOIN
                platform_identity.identity_providers p ON p.id=b.identity_provider_id WHERE
                u.id=%s AND u.status='enabled' AND b.status='enabled' AND p.status='enabled'
                AND p.issuer=%s""",
                (user, issuer),
            ).fetchone()
            if not bound:
                raise ValueError("verified_enabled_human_required")
            previous = c.execute(
                """SELECT initial_user_id,initial_role_id FROM
                platform_access.installation_admin_activation"""
            ).fetchone()
            if previous:
                if previous[0] != user:
                    raise ValueError("existing_admin_activation_conflict")
                # Repeated initialization never restores a revoked assignment/grant.
                active = c.execute(
                    """SELECT 1 FROM platform_role.platform_role_assignments a JOIN
                platform_role.platform_roles r ON r.id=a.role_id JOIN
                platform_access.policy_revisions p ON p.platform_role_id=r.id WHERE
                a.platform_user_id=%s AND a.role_id=%s AND a.status='active' AND
                r.status='active' AND p.valid_until_version IS NULL AND
                p.resource_type='installation_admin' AND p.action='access' AND
                p.effect='allow'""",
                    (user, previous[1]),
                ).fetchone()
                if not active:
                    raise ValueError("recorded_admin_no_longer_active")
                return UUID(str(previous[1]))
            snapshot = access.policy_snapshot()
            if snapshot.version != expected_version or not snapshot.initialized:
                raise ValueError("admin_policy_version_conflict")
            roles = PlatformRoleService(PostgresPlatformRoleRepository(self.dsn))
            if any(r.code == "installation_super_admin" for r in roles.list_roles()):
                raise ValueError("reserved_admin_role_collision")
            role = roles.create_role(
                code="installation_super_admin",
                name="部署超级管理员",
                description=(
                    "All known functions in this installation; "
                    "DENY, Owner and execution safety remain mandatory."
                ),
            )
            actions = [(a.resource_type, a.action) for a in ADMIN_ACTIONS] + [
                ("installation_admin", "access"),
                ("runtime_test_instance", "terminate"),
            ]
            rules = tuple(
                PermissionPolicy(
                    uuid4(),
                    role.id,
                    PermissionDomain.PLATFORM,
                    action,
                    resource,
                    DecisionEffect.ALLOW,
                    DataScope.ALL,
                    environment,
                )
                for resource, action in actions
            )
            access.replace_role_policies(
                PermissionDomain.PLATFORM,
                role.id,
                rules,
                expected_version=expected_version,
                actor_id=actor,
            )
            roles.assign_user(role.id, user)
            c.execute(
                """INSERT INTO
                platform_access.installation_admin_activation(initial_user_id,initial_role_id,actor_id,trace_id)
                VALUES (%s,%s,%s,%s)""",
                (user, role.id, actor, trace),
            )
            return role.id

    def seed_super_admin(self, user: UUID) -> bool:
        """Records `user` as the installation's super administrator when none is recorded yet.

        A singleton, immutable table: an existing row is never replaced. True when added."""
        with platform_connection(self.dsn) as c:
            row = c.execute(
                """INSERT INTO platform_access.super_admin(platform_user_id) VALUES (%s)
                ON CONFLICT DO NOTHING RETURNING 1""",
                (user,),
            ).fetchone()
        return row is not None

    def ensure_super_admin(self) -> str:
        """Backfill for installations created before the super administrator was recorded.

        The built-in administrator is the user of the singleton `default_admin_setup`
        (stage complete). Returns "present" (nothing to do), "seeded", or "unidentified" (no row,
        or the user is not an enabled holder of the administrator role): nothing is written."""
        with platform_connection(self.dsn) as c:
            if c.execute("SELECT 1 FROM platform_access.super_admin").fetchone():
                return "present"
            rows = c.execute(
                """SELECT s.platform_user_id FROM platform_access.default_admin_setup s
                JOIN platform_identity.platform_users u ON u.id = s.platform_user_id
                WHERE s.stage = 'complete' AND u.status = 'enabled' AND EXISTS (
                    SELECT 1 FROM platform_role.platform_role_assignments a
                    JOIN platform_role.platform_roles r ON r.id = a.role_id
                    WHERE a.platform_user_id = s.platform_user_id
                      AND r.code = 'installation_super_admin' AND r.status = 'active'
                      AND a.status = 'active' AND a.revoked_at IS NULL)"""
            ).fetchall()
        if len(rows) != 1:
            return "unidentified"
        return "seeded" if self.seed_super_admin(UUID(str(rows[0][0]))) else "present"

    def reserve(self, issuer: str, environment: str) -> AdminSetup:
        with platform_connection(self.dsn, row_factory=dict_row) as c:
            previous = c.execute(
                """SELECT id,issuer,environment,username,external_subject,platform_user_id,stage
                FROM platform_access.default_admin_setup"""
            ).fetchone()
            if previous:
                record = AdminSetup(**previous)
                if (record.issuer, record.environment) != (issuer, environment):
                    raise ValueError("default_admin_boundary_conflict")
                return record
            version, initialized = PostgresAccessRepository(self.dsn).policy_state()
            if (
                initialized
                or version
                or c.execute("SELECT 1 FROM platform_access.policy_revisions LIMIT 1").fetchone()
            ):
                raise ValueError("existing_installation_requires_explicit_promotion")
            identity = uuid4()
            c.execute(
                """INSERT INTO
                platform_access.default_admin_setup(id,issuer,environment,username,stage)
                VALUES (%s,%s,%s,'admin','reserved')""",
                (identity, issuer, environment),
            )
            return AdminSetup(identity, issuer, environment, "admin", None, None, "reserved")

    def record_identity(self, setup: AdminSetup, subject: str) -> AdminSetup:
        with platform_connection(self.dsn) as c:
            c.execute(
                """UPDATE platform_access.default_admin_setup SET
                external_subject=%s,stage='identity_created' WHERE id=%s AND stage='reserved'""",
                (subject, setup.id),
            )
        return self.reserve(setup.issuer, setup.environment)

    def complete(self, setup: AdminSetup) -> AdminSetup:
        with platform_connection(self.dsn, exclusive=True):
            current = self.reserve(setup.issuer, setup.environment)
            if current.stage == "complete":
                assert current.platform_user_id
                self.promote(
                    current.platform_user_id,
                    current.platform_user_id,
                    expected_version=0,
                    issuer=current.issuer,
                    environment=current.environment,
                    trace=uuid4(),
                )
                return current
            if (
                current != setup
                or current.stage != "identity_created"
                or not current.external_subject
            ):
                raise ValueError("default_admin_setup_conflict")
            access = PostgresAccessRepository(self.dsn)
            if access.policy_state() != (0, False):
                raise ValueError("existing_installation_requires_explicit_promotion")
            repository = PostgresIdentityRepository(self.dsn)
            identity = IdentityService(repository)
            provider = repository.get_provider_by_issuer(current.issuer)
            if provider is None:
                identity.register_identity_provider(
                    name="Deployment identity provider", issuer=current.issuer
                )
            elif provider.status.value != "enabled":
                raise ValueError("identity_provider_disabled")
            user = identity.create_platform_user()
            with event_context(actor_id=user.id, actor_kind="human", trace_id=uuid4()):
                identity.bind_identity(
                    platform_user_id=user.id,
                    issuer=current.issuer,
                    subject=current.external_subject,
                )
                access.bootstrap(user.id, current.environment, trusted_issuer=current.issuer)
                self.promote(
                    user.id,
                    user.id,
                    expected_version=1,
                    issuer=current.issuer,
                    environment=current.environment,
                    trace=uuid4(),
                )
                with platform_connection(self.dsn) as c:
                    c.execute(
                        """UPDATE platform_access.default_admin_setup SET
                stage='complete',platform_user_id=%s WHERE id=%s AND stage='identity_created'""",
                        (user.id, current.id),
                    )
            return self.reserve(current.issuer, current.environment)
