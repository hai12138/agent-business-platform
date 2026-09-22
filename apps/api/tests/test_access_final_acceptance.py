"""S1 final acceptance through public Application/Service/Repository contracts.

Only the external IdP verifier is a boundary double. Persistence, policy engine,
authorization, role/identity/organization services and transaction guards are real.
The dedicated PostgreSQL fixture owns setup/rollback; this module never issues SQL.

Human Task machine exclusion is additionally covered, without duplicating it here, by
test_authorization_decision.test_service_never_becomes_human_task_actor_for_any_cataloged_action.
These tests do not claim a real Business Runtime or a real external IdP deployment.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4

import pytest
from test_access_postgres import DSN
from test_access_postgres import database as database

from agent_platform_api.authentication import AuthenticatedExternalIdentity, AuthenticationError
from agent_platform_api.authorization.application import AccessApplication, Operation
from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import (
    AuthorizationContext,
    DataScope,
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    ResourceFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.repository import PolicySnapshot
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.identity.domain import LifecycleStatus, PlatformUser
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.organization.domain import (
    MembershipStatus,
    Organization,
    OrganizationMembership,
    OrganizationStatus,
    OrganizationUnit,
)
from agent_platform_api.organization.service import OrganizationService
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_machine import PostgresMachineDirectory
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.organization_repository import PostgresOrganizationRepository
from agent_platform_api.persistence.role_repository import (
    PostgresBusinessRoleRepository,
    PostgresPlatformRoleRepository,
)
from agent_platform_api.role.domain import AssignmentStatus, PlatformRole, RoleStatus
from agent_platform_api.role.service import BusinessRoleService, PlatformRoleService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]
ISSUER = "https://final-acceptance.example.test"
ADMIN_TOKEN = "synthetic-admin-token"
MEMBER_TOKEN = "synthetic-member-token"
MACHINE_TOKEN = "synthetic-machine-token"


class SyntheticVerifier:
    """Known synthetic IdP responses only, never an arbitrary platform-actor override."""

    def verify(self, token: str) -> AuthenticatedExternalIdentity:
        external_subjects = {
            ADMIN_TOKEN: "administrator",
            MEMBER_TOKEN: "member",
            MACHINE_TOKEN: "machine",
        }
        if token not in external_subjects:
            raise AuthenticationError()
        return AuthenticatedExternalIdentity(ISSUER, external_subjects[token])


@dataclass(frozen=True)
class Acceptance:
    store: PostgresAccessRepository
    identities: IdentityService
    roles: PlatformRoleService
    business_roles: BusinessRoleService
    organizations: OrganizationService
    organization_store: PostgresOrganizationRepository
    directory: PostgresPrincipalDirectory
    first: AccessApplication
    second: AccessApplication
    admin: PlatformUser
    member: PlatformUser
    other: PlatformUser

    def publish(
        self,
        role_id: UUID,
        *policies: PermissionPolicy,
        domain: PermissionDomain = PermissionDomain.PLATFORM,
    ) -> PolicySnapshot:
        version = self.store.policy_snapshot().version
        # Each replacement is a new immutable revision, including unchanged rule content.
        revisions = tuple(replace(policy, id=uuid4()) for policy in policies)
        with self.first.authenticated(ADMIN_TOKEN):
            return self.first.replace_role_policies(domain, role_id, revisions, version)


def installation(dsn: str) -> Acceptance:
    identities = IdentityService(PostgresIdentityRepository(dsn))
    identities.register_identity_provider(name="Synthetic acceptance provider", issuer=ISSUER)
    admin, member, other = (
        identities.create_platform_user(),
        identities.create_platform_user(),
        identities.create_platform_user(),
    )
    for user, external_subject in ((admin, "administrator"), (member, "member")):
        identities.bind_identity(platform_user_id=user.id, issuer=ISSUER, subject=external_subject)
    store = PostgresAccessRepository(dsn)
    store.bootstrap(admin.id, trusted_issuer=ISSUER)
    directory = PostgresPrincipalDirectory(dsn)

    def application() -> AccessApplication:
        return AccessApplication(
            PostgresAccessRepository(dsn),
            PostgresPrincipalDirectory(dsn),
            SyntheticVerifier(),
            AuthorizationService(CasbinAuthorizationEngine()),
        )

    organization_store = PostgresOrganizationRepository(dsn)
    return Acceptance(
        store,
        identities,
        PlatformRoleService(PostgresPlatformRoleRepository(dsn)),
        BusinessRoleService(PostgresBusinessRoleRepository(dsn)),
        OrganizationService(organization_store),
        organization_store,
        directory,
        application(),
        application(),
        admin,
        member,
        other,
    )


def member_role(acceptance: Acceptance) -> PlatformRole:
    role = acceptance.roles.create_role(code="bounded-member", name="Bounded member")
    acceptance.roles.assign_user(role.id, acceptance.member.id)
    return role


def rule(
    role_id: UUID,
    resource_type: str,
    action: str,
    scope: DataScope = DataScope.ALL,
    *,
    effect: DecisionEffect = DecisionEffect.ALLOW,
    resource_ids: tuple[UUID, ...] = (),
) -> PermissionPolicy:
    return PermissionPolicy(
        uuid4(),
        role_id,
        PermissionDomain.PLATFORM,
        action,
        resource_type,
        effect,
        scope=scope,
        resource_ids=resource_ids,
    )


def tree(
    acceptance: Acceptance,
) -> tuple[Organization, OrganizationUnit, OrganizationUnit, OrganizationUnit, OrganizationUnit]:
    organization = acceptance.organizations.create_organization(
        name="Enterprise", code="enterprise"
    )

    def unit(name: str, parent: OrganizationUnit | None) -> OrganizationUnit:
        return acceptance.organizations.create_organization_unit(
            organization_id=organization.id,
            parent_id=parent.id if parent else None,
            name=name,
            code=name,
            sort_order=0,
        )

    root = unit("root", None)
    anchor = unit("anchor", root)
    return organization, root, anchor, unit("descendant", anchor), unit("sibling", root)


def create_child(
    acceptance: Acceptance,
    parent: OrganizationUnit,
    code: str,
) -> OrganizationUnit:
    return acceptance.second.execute(
        MEMBER_TOKEN,
        Operation(
            "create",
            "organization_unit",
            target_resource_type="organization_unit",
            target_resource_id=parent.id,
            context_organization_id=parent.organization_id,
        ),
        lambda: acceptance.organizations.create_organization_unit(
            organization_id=parent.organization_id,
            parent_id=parent.id,
            name=code,
            code=code,
            sort_order=0,
        ),
    )


def test_unassigned_human_cannot_execute_a_real_command_and_denial_is_auditable(
    database: str,
) -> None:
    acceptance = installation(database)
    before = acceptance.store.users()
    with pytest.raises(AccessDeniedError):
        acceptance.second.execute(
            MEMBER_TOKEN,
            Operation("create", "platform_user"),
            acceptance.identities.create_platform_user,
        )
    assert acceptance.store.users() == before
    audit = acceptance.store.list_audits()[-1]
    assert audit.subject_id == acceptance.member.id
    assert audit.subject_type is SubjectKind.HUMAN
    assert (audit.resource_type, audit.action, audit.resource_id) == (
        "platform_user",
        "create",
        None,
    )
    assert audit.decision is DecisionEffect.DENY and audit.policy_version == 1
    assert audit.reason == "Access denied." and audit.timestamp.tzinfo is not None
    assert UUID(audit.trace_id)


def test_two_warm_applications_observe_remote_policy_replacement_without_reload(
    database: str,
) -> None:
    acceptance = installation(database)
    role = member_role(acceptance)
    allow = rule(role.id, "platform_user", "read")
    assert acceptance.publish(role.id, allow).version == 2
    for app in (acceptance.first, acceptance.second):
        with app.authenticated(MEMBER_TOKEN):
            assert app.get_user(acceptance.member.id) == acceptance.member

    deny = replace(allow, id=uuid4(), effect=DecisionEffect.DENY)
    assert acceptance.publish(role.id, allow, deny).version == 3
    for app in (acceptance.first, acceptance.second):
        with pytest.raises(AccessDeniedError):
            with app.authenticated(MEMBER_TOKEN):
                app.get_user(acceptance.member.id)
    latest = acceptance.store.list_audits()[-1]
    assert latest.policy_version == 3 and latest.decision_code == "explicit_deny"

    assert acceptance.publish(role.id).version == 4
    acceptance.second.reload()
    with pytest.raises(AccessDeniedError):
        with acceptance.second.authenticated(MEMBER_TOKEN):
            acceptance.second.get_user(acceptance.member.id)
    assert acceptance.store.list_audits()[-1].policy_version == 4
    assert acceptance.publish(role.id, allow).version == 5
    with acceptance.second.authenticated(MEMBER_TOKEN):
        assert acceptance.second.get_user(acceptance.member.id) == acceptance.member


@pytest.mark.parametrize("revocation", ["assignment", "role", "user"])
def test_current_revocation_blocks_the_next_real_command_and_retains_role_history(
    database: str,
    revocation: str,
) -> None:
    acceptance = installation(database)
    role = member_role(acceptance)
    assignment = acceptance.roles.list_assignments(role.id)[0]
    acceptance.publish(role.id, rule(role.id, "platform_user", "create"))
    created = acceptance.second.execute(
        MEMBER_TOKEN,
        Operation("create", "platform_user"),
        acceptance.identities.create_platform_user,
    )
    assert acceptance.identities.get_platform_user(created.id) == created

    if revocation == "assignment":
        acceptance.first.execute(
            ADMIN_TOKEN,
            Operation("revoke", "platform_role_assignment", role.id, child_id=assignment.id),
            lambda: acceptance.roles.revoke_assignment(role.id, assignment.id),
        )
    elif revocation == "role":
        acceptance.first.execute(
            ADMIN_TOKEN,
            Operation("update", "platform_role", role.id),
            lambda: acceptance.roles.set_role_status(role.id, RoleStatus.DISABLED),
        )
    else:
        acceptance.first.execute(
            ADMIN_TOKEN,
            Operation("update", "platform_user", acceptance.member.id),
            lambda: acceptance.identities.set_platform_user_status(
                acceptance.member.id, LifecycleStatus.DISABLED
            ),
        )
    before = acceptance.store.users()
    error_type = AuthenticationError if revocation == "user" else AccessDeniedError
    with pytest.raises(error_type):
        acceptance.second.execute(
            MEMBER_TOKEN,
            Operation("create", "platform_user"),
            acceptance.identities.create_platform_user,
        )
    assert acceptance.store.users() == before
    history = acceptance.roles.list_assignments(role.id)
    assert len(history) == 1 and history[0].id == assignment.id
    assert history[0].platform_user_id == acceptance.member.id
    if revocation == "assignment":
        assert history[0].status is AssignmentStatus.DISABLED
        assert history[0].revoked_at is not None
    else:
        assert history[0].status is AssignmentStatus.ACTIVE


@pytest.mark.parametrize(
    ("scope", "descendant_allowed", "sibling_allowed", "other_org_allowed"),
    [
        (DataScope.ALL, True, True, True),
        (DataScope.ORGANIZATION, True, True, False),
        (DataScope.ORGANIZATION_UNIT, False, False, False),
        (DataScope.ORGANIZATION_SUBTREE, True, False, False),
    ],
)
def test_scope_boundaries_enforce_actual_unit_creation_not_only_decision_hints(
    database: str,
    scope: DataScope,
    descendant_allowed: bool,
    sibling_allowed: bool,
    other_org_allowed: bool,
) -> None:
    acceptance = installation(database)
    _, _, anchor, descendant, sibling = tree(acceptance)
    other_org = acceptance.organizations.create_organization(name="Other", code="other")
    other_root = acceptance.organizations.create_organization_unit(
        organization_id=other_org.id,
        parent_id=None,
        name="Other root",
        code="other-root",
        sort_order=0,
    )
    acceptance.organizations.add_membership(
        platform_user_id=acceptance.member.id,
        organization_unit_id=anchor.id,
        membership_type="employee",
        is_primary=True,
    )
    role = member_role(acceptance)
    acceptance.publish(role.id, rule(role.id, "organization_unit", "create", scope))
    for name, parent, allowed in (
        ("direct", anchor, True),
        ("descendant", descendant, descendant_allowed),
        ("sibling", sibling, sibling_allowed),
        ("other", other_root, other_org_allowed),
    ):
        before = acceptance.organization_store.list_child_units(parent.id)
        if allowed:
            child = create_child(acceptance, parent, "created-" + name)
            assert acceptance.organization_store.get_unit(child.id) == child
            assert child.parent_id == parent.id and child.organization_id == parent.organization_id
        else:
            with pytest.raises(AccessDeniedError):
                create_child(acceptance, parent, "forbidden-" + name)
            assert acceptance.organization_store.list_child_units(parent.id) == before


@pytest.mark.parametrize("disabled_target", ["organization", "ancestor", "membership_unit"])
def test_disabled_path_invalidates_warm_scope_without_erasing_membership(
    database: str,
    disabled_target: str,
) -> None:
    acceptance = installation(database)
    organization, root, anchor, descendant, _ = tree(acceptance)
    membership = acceptance.organizations.add_membership(
        platform_user_id=acceptance.member.id,
        organization_unit_id=anchor.id,
        membership_type="employee",
        is_primary=True,
    )
    role = member_role(acceptance)
    acceptance.publish(
        role.id, rule(role.id, "organization_unit", "create", DataScope.ORGANIZATION_SUBTREE)
    )
    created = create_child(acceptance, descendant, "created-before-disable")
    if disabled_target == "organization":
        acceptance.first.execute(
            ADMIN_TOKEN,
            Operation("update", "organization", organization.id, administrative_lifecycle=True),
            lambda: acceptance.organizations.set_organization_status(
                organization.id, OrganizationStatus.DISABLED
            ),
        )
    else:
        target = root if disabled_target == "ancestor" else anchor
        acceptance.first.execute(
            ADMIN_TOKEN,
            Operation("update", "organization_unit", target.id, administrative_lifecycle=True),
            lambda: acceptance.organizations.set_organization_unit_status(
                target.id, OrganizationStatus.DISABLED
            ),
        )
    before = acceptance.organization_store.list_child_units(descendant.id)
    with pytest.raises(AccessDeniedError):
        create_child(acceptance, descendant, "forbidden-after-disable")
    assert acceptance.organization_store.list_child_units(descendant.id) == before
    assert acceptance.organization_store.get_unit(created.id) == created
    assert acceptance.organizations.list_memberships(acceptance.member.id) == (membership,)


@pytest.mark.parametrize("membership_state", ["inactive", "expired", "future"])
def test_ineffective_membership_never_authorizes_real_creation(
    database: str,
    membership_state: str,
) -> None:
    acceptance = installation(database)
    _, _, anchor, descendant, _ = tree(acceptance)
    now = datetime.now(UTC)
    membership = acceptance.organization_store.add_membership(
        OrganizationMembership(
            id=uuid4(),
            platform_user_id=acceptance.member.id,
            organization_unit_id=anchor.id,
            membership_type="employee",
            status=MembershipStatus.INACTIVE
            if membership_state == "inactive"
            else MembershipStatus.ACTIVE,
            is_primary=False,
            effective_from=now + timedelta(days=1)
            if membership_state == "future"
            else now - timedelta(days=2),
            effective_to=now - timedelta(days=1) if membership_state == "expired" else None,
            created_at=now,
            updated_at=now,
        )
    )
    role = member_role(acceptance)
    acceptance.publish(
        role.id, rule(role.id, "organization_unit", "create", DataScope.ORGANIZATION_SUBTREE)
    )
    before = acceptance.organization_store.list_child_units(descendant.id)
    with pytest.raises(AccessDeniedError):
        create_child(acceptance, descendant, "must-not-exist")
    assert acceptance.organization_store.list_child_units(descendant.id) == before
    assert acceptance.organizations.list_memberships(acceptance.member.id) == (membership,)


def test_secondary_membership_contributes_without_primary_becoming_a_privilege_selector(
    database: str,
) -> None:
    acceptance = installation(database)
    _, _, anchor, descendant, sibling = tree(acceptance)
    for unit, primary in ((anchor, True), (sibling, False)):
        acceptance.organizations.add_membership(
            platform_user_id=acceptance.member.id,
            organization_unit_id=unit.id,
            membership_type="employee",
            is_primary=primary,
        )
    role = member_role(acceptance)
    acceptance.publish(
        role.id, rule(role.id, "organization_unit", "create", DataScope.ORGANIZATION_UNIT)
    )
    assert create_child(acceptance, anchor, "primary-child").parent_id == anchor.id
    assert create_child(acceptance, sibling, "secondary-child").parent_id == sibling.id
    with pytest.raises(AccessDeniedError):
        create_child(acceptance, descendant, "outside-direct-membership")


@pytest.mark.parametrize("scope", [DataScope.SELF_OWNED, DataScope.EXPLICIT_RESOURCES])
def test_scoped_user_list_and_detail_have_the_same_authoritative_visibility(
    database: str,
    scope: DataScope,
) -> None:
    acceptance = installation(database)
    role = member_role(acceptance)
    target = acceptance.member if scope is DataScope.SELF_OWNED else acceptance.other
    excluded = acceptance.other if scope is DataScope.SELF_OWNED else acceptance.member
    acceptance.publish(
        role.id,
        rule(
            role.id,
            "platform_user",
            "read",
            scope,
            resource_ids=(target.id,) if scope is DataScope.EXPLICIT_RESOURCES else (),
        ),
    )
    for app in (acceptance.first, acceptance.second):
        with app.authenticated(MEMBER_TOKEN):
            assert app.list_users() == (target,)
            assert app.get_user(target.id) == target
        with pytest.raises(AccessDeniedError):
            with app.authenticated(MEMBER_TOKEN):
                app.get_user(excluded.id)


@pytest.mark.parametrize("principal_kind", ["human", "service"])
def test_business_role_never_authorizes_a_real_platform_command(
    database: str,
    principal_kind: Literal["human", "service"],
) -> None:
    acceptance = installation(database)
    role = acceptance.business_roles.create_role(code="runtime-reader", name="Runtime reader")
    if principal_kind == "human":
        acceptance.business_roles.assign_user(role.id, acceptance.member.id)
        token = MEMBER_TOKEN
    else:
        machine = acceptance.identities.create_service_identity(name="Synthetic worker")
        machines = PostgresMachineDirectory(database)
        machines.bind(machine.id, ISSUER, "machine", acceptance.admin.id)
        machines.assign_role(machine.id, role.id, acceptance.admin.id)
        token = MACHINE_TOKEN
    policy = PermissionPolicy(
        uuid4(),
        role.id,
        PermissionDomain.BUSINESS,
        "read",
        "business_resource",
        DecisionEffect.ALLOW,
        business_id=uuid4(),
        business_version_id=uuid4(),
    )
    acceptance.publish(role.id, policy, domain=PermissionDomain.BUSINESS)
    before = acceptance.store.users()
    with pytest.raises(AccessDeniedError):
        acceptance.second.execute(
            token, Operation("create", "platform_user"), acceptance.identities.create_platform_user
        )
    assert acceptance.store.users() == before


def test_platform_assignment_does_not_replace_an_explicit_business_assignment(
    database: str,
) -> None:
    acceptance = installation(database)
    platform_role = member_role(acceptance)
    acceptance.publish(platform_role.id, rule(platform_role.id, "platform_user", "read"))
    business_role = acceptance.business_roles.create_role(
        code="runtime-reader", name="Runtime reader"
    )
    business_id, version_id, resource_id = uuid4(), uuid4(), uuid4()
    policy = PermissionPolicy(
        uuid4(),
        business_role.id,
        PermissionDomain.BUSINESS,
        "read",
        "business_resource",
        DecisionEffect.ALLOW,
        business_id=business_id,
        business_version_id=version_id,
    )
    acceptance.publish(business_role.id, policy, domain=PermissionDomain.BUSINESS)
    # Typed future-runtime primitive only: real persisted principal/policy facts, no
    # invented HTTP runtime directory, Business CRUD, workflow or permission bypass.
    resource = ResourceFacts(
        "business_resource",
        PermissionDomain.BUSINESS,
        resource_id,
        business_id=business_id,
        business_version_id=version_id,
    )
    service = AuthorizationService(CasbinAuthorizationEngine())

    def current_decision() -> bool:
        snapshot = acceptance.store.policy_snapshot()
        principal = acceptance.directory.principal(Subject(acceptance.member.id, SubjectKind.HUMAN))
        return service.authorize(
            AuthorizationContext(principal, "read", resource),
            snapshot.policies,
            policy_version=snapshot.version,
        ).allowed

    assert not current_decision()
    acceptance.business_roles.assign_user(business_role.id, acceptance.member.id)
    assert current_decision()
    acceptance.business_roles.set_role_status(business_role.id, RoleStatus.DISABLED)
    assert not current_decision()
    with acceptance.second.authenticated(MEMBER_TOKEN):
        assert acceptance.second.get_user(acceptance.member.id) == acceptance.member


def test_write_only_policy_administrator_receives_only_the_policy_set_just_written(
    database: str,
) -> None:
    acceptance = installation(database)
    writer = member_role(acceptance)
    target = acceptance.roles.create_role(code="target-reader", name="Target reader")
    acceptance.publish(
        writer.id,
        rule(
            writer.id,
            "permission_policy",
            "update",
            DataScope.EXPLICIT_RESOURCES,
            resource_ids=(target.id,),
        ),
    )
    replacement = rule(target.id, "platform_user", "read", DataScope.SELF_OWNED)
    with acceptance.second.authenticated(MEMBER_TOKEN):
        written = acceptance.second.replace_role_policies(
            PermissionDomain.PLATFORM,
            target.id,
            (replacement,),
            expected_version=2,
        )
    assert written.version == 3 and written.policies == (replacement,)
    assert replacement in acceptance.store.policy_snapshot().policies
    with pytest.raises(AccessDeniedError):
        with acceptance.second.authenticated(MEMBER_TOKEN):
            acceptance.second.policies_for_role(PermissionDomain.PLATFORM, target.id)


def test_policy_administrator_can_remove_own_read_when_another_administrator_remains(
    database: str,
) -> None:
    acceptance = installation(database)
    writer = member_role(acceptance)
    acceptance.publish(
        writer.id,
        rule(writer.id, "permission_policy", "read"),
        rule(writer.id, "permission_policy", "update"),
    )
    with acceptance.second.authenticated(MEMBER_TOKEN):
        before = acceptance.second.policies_for_role(PermissionDomain.PLATFORM, writer.id)
        assert len(before.policies) == 2
        write_only = rule(writer.id, "permission_policy", "update")
        written = acceptance.second.replace_role_policies(
            PermissionDomain.PLATFORM,
            writer.id,
            (write_only,),
            expected_version=before.version,
        )
    assert written.version == 3 and written.policies == (write_only,)
    with acceptance.first.authenticated(ADMIN_TOKEN):
        assert acceptance.first.policies_for_role(
            PermissionDomain.PLATFORM, writer.id
        ).policies == (write_only,)
    with pytest.raises(AccessDeniedError):
        with acceptance.second.authenticated(MEMBER_TOKEN):
            acceptance.second.policies_for_role(PermissionDomain.PLATFORM, writer.id)


def test_matching_all_deny_rejects_query_instead_of_returning_a_successful_empty_list(
    database: str,
) -> None:
    acceptance = installation(database)
    role = member_role(acceptance)
    acceptance.publish(
        role.id,
        rule(role.id, "platform_user", "read"),
        rule(role.id, "platform_user", "read", effect=DecisionEffect.DENY),
    )
    with pytest.raises(AccessDeniedError):
        with acceptance.second.authenticated(MEMBER_TOKEN):
            acceptance.second.list_users()


def test_admitted_empty_query_has_durable_authorization_audit(database: str) -> None:
    acceptance = installation(database)
    role = member_role(acceptance)
    empty_role = acceptance.roles.create_role(code="empty-role", name="Empty role")
    acceptance.publish(role.id, rule(role.id, "platform_role_assignment", "read"))
    count = len(acceptance.store.list_audits())
    with acceptance.second.authenticated(MEMBER_TOKEN):
        acceptance.second.require_query(
            Operation("read", "platform_role_assignment", empty_role.id)
        )
        assert acceptance.roles.list_assignments(empty_role.id) == ()
    audits = acceptance.store.list_audits()
    assert len(audits) == count + 1
    decision = audits[-1]
    assert decision.allowed and decision.subject_id == acceptance.member.id
    assert (decision.action, decision.resource_type, decision.resource_id) == (
        "read",
        "platform_role_assignment",
        empty_role.id,
    )
    assert decision.policy_version == 2 and UUID(decision.trace_id)
