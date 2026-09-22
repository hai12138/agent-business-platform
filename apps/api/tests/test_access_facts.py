from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import psycopg
import pytest
from test_access_postgres import DSN
from test_access_postgres import database as database

from agent_platform_api.authorization.catalog import ADMIN_ACTIONS
from agent_platform_api.authorization.domain import PermissionDomain, Subject, SubjectKind
from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.organization.domain import (
    MembershipStatus,
    OrganizationMembership,
    OrganizationStatus,
)
from agent_platform_api.organization.service import OrganizationService
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_machine import PostgresMachineDirectory
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.organization_repository import PostgresOrganizationRepository
from agent_platform_api.persistence.role_repository import (
    PostgresBusinessRoleRepository,
    PostgresPlatformRoleRepository,
)
from agent_platform_api.role.domain import RoleStatus
from agent_platform_api.role.service import BusinessRoleService, PlatformRoleService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_verified_external_identity_resolves_to_platform_human_id(database: str) -> None:
    identities = IdentityService(PostgresIdentityRepository(database))
    user = identities.create_platform_user()
    identities.register_identity_provider(name="Synthetic", issuer="https://issuer.example.test")
    identities.bind_identity(
        platform_user_id=user.id, issuer="https://issuer.example.test", subject="external-human"
    )
    directory = PostgresPrincipalDirectory(database)

    assert directory.resolve("https://issuer.example.test", "external-human") == Subject(
        user.id, SubjectKind.HUMAN
    )
    assert directory.resolve("https://other.example.test", "external-human") is None
    assert directory.resolve("https://issuer.example.test", "missing") is None


def test_unbinding_and_disabling_subject_prevent_next_identity_resolution(database: str) -> None:
    identities = IdentityService(PostgresIdentityRepository(database))
    user = identities.create_platform_user()
    issuer = "https://issuer.example.test"
    identities.register_identity_provider(name="Synthetic", issuer=issuer)
    binding = identities.bind_identity(
        platform_user_id=user.id, issuer=issuer, subject="external-human"
    )
    directory = PostgresPrincipalDirectory(database)
    subject = Subject(user.id, SubjectKind.HUMAN)
    assert directory.principal(subject).enabled

    identities.set_platform_user_status(user.id, LifecycleStatus.DISABLED)
    assert directory.resolve(issuer, "external-human") is None
    assert not directory.principal(subject).enabled
    identities.set_platform_user_status(user.id, LifecycleStatus.ENABLED)
    assert directory.resolve(issuer, "external-human") == subject
    identities.unbind_identity(binding.id)
    assert directory.resolve(issuer, "external-human") is None


def test_role_facts_are_current_and_catalogs_remain_separate(database: str) -> None:
    identities = IdentityService(PostgresIdentityRepository(database))
    user = identities.create_platform_user()
    subject = Subject(user.id, SubjectKind.HUMAN)
    platform = PlatformRoleService(PostgresPlatformRoleRepository(database))
    business = BusinessRoleService(PostgresBusinessRoleRepository(database))
    platform_role = platform.create_role(code="same-code", name="Platform")
    business_role = business.create_role(code="same-code", name="Business")
    assignment = platform.assign_user(platform_role.id, user.id)
    business.assign_user(business_role.id, user.id)
    directory = PostgresPrincipalDirectory(database)

    facts = directory.principal(subject)
    assert facts.platform_roles == (platform_role.id,)
    assert facts.business_roles == (business_role.id,)
    platform.revoke_assignment(platform_role.id, assignment.id)
    assert directory.principal(subject).platform_roles == ()
    business.set_role_status(business_role.id, RoleStatus.DISABLED)
    assert directory.principal(subject).business_roles == ()
    business.set_role_status(business_role.id, RoleStatus.ACTIVE)
    assert directory.principal(subject).business_roles == (business_role.id,)
    identities.set_platform_user_status(user.id, LifecycleStatus.DISABLED)
    assert directory.principal(subject).business_roles == ()


def test_membership_paths_include_self_and_disabled_branch_does_not_poison_other_branch(
    database: str,
) -> None:
    identities = IdentityService(PostgresIdentityRepository(database))
    user = identities.create_platform_user()
    organizations = OrganizationService(PostgresOrganizationRepository(database))
    organization = organizations.create_organization(name="Synthetic", code="synthetic")
    root = organizations.create_organization_unit(
        organization_id=organization.id, parent_id=None, name="Root", code="root", sort_order=0
    )
    branch = organizations.create_organization_unit(
        organization_id=organization.id,
        parent_id=root.id,
        name="Branch",
        code="branch",
        sort_order=0,
    )
    leaf = organizations.create_organization_unit(
        organization_id=organization.id, parent_id=branch.id, name="Leaf", code="leaf", sort_order=0
    )
    other = organizations.create_organization_unit(
        organization_id=organization.id, parent_id=root.id, name="Other", code="other", sort_order=1
    )
    for unit in (leaf, other):
        organizations.add_membership(
            platform_user_id=user.id,
            organization_unit_id=unit.id,
            membership_type="employee",
            is_primary=unit.id == leaf.id,
        )
    directory = PostgresPrincipalDirectory(database)
    subject = Subject(user.id, SubjectKind.HUMAN)
    facts = directory.principal(subject)
    paths = {member.unit_id: member for member in facts.memberships}
    assert paths[leaf.id].ancestor_ids == (root.id, branch.id, leaf.id)
    assert paths[other.id].ancestor_ids == (root.id, other.id)

    organizations.set_organization_unit_status(branch.id, OrganizationStatus.DISABLED)
    facts = directory.principal(subject)
    paths = {member.unit_id: member for member in facts.memberships}
    assert facts.enabled and facts.facts_complete
    assert not paths[leaf.id].enabled and paths[other.id].enabled
    assert len(organizations.list_memberships(user.id)) == 2
    organizations.set_organization_status(organization.id, OrganizationStatus.DISABLED)
    assert all(not member.enabled for member in directory.principal(subject).memberships)


def test_membership_period_and_inactive_facts_are_preserved_without_promoting_them(
    database: str,
) -> None:
    identities = IdentityService(PostgresIdentityRepository(database))
    user = identities.create_platform_user()
    repository = PostgresOrganizationRepository(database)
    organizations = OrganizationService(repository)
    organization = organizations.create_organization(name="Synthetic", code="synthetic")
    now = datetime.now(UTC)
    expected: dict[str, OrganizationMembership] = {}
    for code, status, start, end in (
        ("past", MembershipStatus.ACTIVE, now - timedelta(days=2), now - timedelta(days=1)),
        ("future", MembershipStatus.ACTIVE, now + timedelta(days=1), None),
        ("inactive", MembershipStatus.INACTIVE, now - timedelta(days=1), None),
    ):
        unit = organizations.create_organization_unit(
            organization_id=organization.id, parent_id=None, name=code, code=code, sort_order=0
        )
        membership = OrganizationMembership(
            uuid4(), user.id, unit.id, "employee", status, False, start, end, now, now
        )
        expected[code] = repository.add_membership(membership)

    facts = PostgresPrincipalDirectory(database).principal(Subject(user.id, SubjectKind.HUMAN))
    records = {member.unit_id: member for member in facts.memberships}
    assert records[expected["past"].organization_unit_id].effective_to == now - timedelta(days=1)
    assert records[expected["future"].organization_unit_id].effective_from == now + timedelta(
        days=1
    )
    assert not records[expected["inactive"].organization_unit_id].active
    assert facts.facts_complete and facts.enabled


def test_platform_resource_metadata_comes_from_real_owner_and_organization_facts(
    database: str,
) -> None:
    identities = IdentityService(PostgresIdentityRepository(database))
    user = identities.create_platform_user()
    identities.register_identity_provider(name="Synthetic", issuer="https://issuer.example.test")
    binding = identities.bind_identity(
        platform_user_id=user.id, issuer="https://issuer.example.test", subject="external-human"
    )
    organizations = OrganizationService(PostgresOrganizationRepository(database))
    organization = organizations.create_organization(name="Synthetic", code="synthetic")
    root = organizations.create_organization_unit(
        organization_id=organization.id, parent_id=None, name="Root", code="root", sort_order=0
    )
    unit = organizations.create_organization_unit(
        organization_id=organization.id, parent_id=root.id, name="Unit", code="unit", sort_order=0
    )
    membership = organizations.add_membership(
        platform_user_id=user.id,
        organization_unit_id=unit.id,
        membership_type="employee",
        is_primary=True,
    )
    external = organizations.bind_external_reference(
        source="synthetic", external_id="unit", organization_unit_id=unit.id
    )
    organization_external = organizations.bind_external_reference(
        source="synthetic", external_id="organization", organization_id=organization.id
    )
    directory = PostgresPrincipalDirectory(database)
    assert directory.resource("platform_user", user.id).owner == Subject(user.id, SubjectKind.HUMAN)
    assert directory.resource("identity_binding", binding.id).owner == Subject(
        user.id, SubjectKind.HUMAN
    )
    for resource_type, resource_id in (
        ("organization_unit", unit.id),
        ("organization_membership", membership.id),
        ("external_organization_binding", external.id),
    ):
        facts = directory.resource(resource_type, resource_id)
        assert facts.organization_id == organization.id
        assert facts.unit_id == unit.id and facts.ancestor_ids == (root.id, unit.id)
        assert facts.facts_complete and facts.organization_enabled
    assert (
        directory.resource("external_organization_binding", organization_external.id).unit_id
        is None
    )

    organizations.set_organization_unit_status(root.id, OrganizationStatus.DISABLED)
    ordinary = directory.resource("organization_unit", unit.id)
    administrative = directory.resource("organization_unit", unit.id, administrative=True)
    assert not ordinary.organization_enabled and ordinary.facts_complete
    assert administrative == replace(ordinary, administrative_lifecycle=True)


def test_only_known_platform_collections_have_complete_resource_facts(database: str) -> None:
    directory = PostgresPrincipalDirectory(database)
    for resource_type in {action.resource_type for action in ADMIN_ACTIONS}:
        facts = directory.resource(resource_type, None)
        assert facts.facts_complete and facts.domain is PermissionDomain.PLATFORM
        assert not directory.resource(resource_type, uuid4()).facts_complete
    for resource_type in ("unknown", "human_task", "business_resource", "x'; SELECT 1; --"):
        assert not directory.resource(resource_type, None).facts_complete
        assert not directory.resource(resource_type, uuid4()).facts_complete


def test_unknown_and_separately_typed_service_principals_do_not_become_humans(
    database: str,
) -> None:
    identities = IdentityService(PostgresIdentityRepository(database))
    service = identities.create_service_identity(name="Synthetic worker")
    directory = PostgresPrincipalDirectory(database)
    service_subject = Subject(service.id, SubjectKind.SERVICE)
    facts = directory.principal(service_subject)
    assert facts.enabled and facts.facts_complete
    assert facts.platform_roles == () and facts.memberships == ()
    assert directory.resource("service_identity", service.id).owner == service_subject
    mistaken_human = directory.principal(Subject(service.id, SubjectKind.HUMAN))
    assert not mistaken_human.enabled and not mistaken_human.facts_complete
    missing = directory.principal(Subject(uuid4(), SubjectKind.SERVICE))
    assert not missing.enabled and not missing.facts_complete
    identities.set_service_identity_status(service.id, LifecycleStatus.DISABLED)
    assert not directory.principal(service_subject).enabled


@pytest.mark.parametrize("fault", ["cycle", "missing_parent", "cross_organization"])
def test_corrupt_hierarchy_fails_closed_at_public_fact_boundaries(
    database: str, fault: str
) -> None:
    identities = IdentityService(PostgresIdentityRepository(database))
    user = identities.create_platform_user()
    organizations = OrganizationService(PostgresOrganizationRepository(database))
    organization = organizations.create_organization(name="Synthetic", code="synthetic")
    root = organizations.create_organization_unit(
        organization_id=organization.id, parent_id=None, name="Root", code="root", sort_order=0
    )
    leaf = organizations.create_organization_unit(
        organization_id=organization.id, parent_id=root.id, name="Leaf", code="leaf", sort_order=0
    )
    organizations.add_membership(
        platform_user_id=user.id,
        organization_unit_id=leaf.id,
        membership_type="employee",
        is_primary=True,
    )
    broken_parent = leaf.id if fault == "cycle" else uuid4()
    if fault == "cross_organization":
        other_organization = organizations.create_organization(name="Other", code="other")
        other_root = organizations.create_organization_unit(
            organization_id=other_organization.id,
            parent_id=None,
            name="Other",
            code="other",
            sort_order=0,
        )
        broken_parent = other_root.id

    # External persistence fault only, inside the fixture's validated disposable database.
    # No private directory methods or collaborators are mocked.
    with psycopg.connect(database) as connection:
        connection.execute(
            "ALTER TABLE platform_organization.organization_units DISABLE TRIGGER ALL"
        )
        connection.execute(
            "UPDATE platform_organization.organization_units SET parent_id = %s WHERE id = %s",
            (broken_parent, root.id),
        )
        connection.execute(
            "ALTER TABLE platform_organization.organization_units ENABLE TRIGGER ALL"
        )

    directory = PostgresPrincipalDirectory(database)
    assert not directory.principal(Subject(user.id, SubjectKind.HUMAN)).facts_complete
    resource = directory.resource("organization_unit", leaf.id)
    assert not resource.facts_complete and not resource.organization_enabled
    assert not directory.resource("organization_unit", leaf.id, administrative=True).facts_complete


def test_service_binding_and_role_facts_are_current_without_human_membership_or_roles(
    database: str,
) -> None:
    identities = IdentityService(PostgresIdentityRepository(database))
    actor = identities.create_platform_user()
    service = identities.create_service_identity(name="Synthetic worker")
    issuer = "https://issuer.example.test"
    identities.register_identity_provider(name="Synthetic", issuer=issuer)
    machines = PostgresMachineDirectory(database)
    binding = machines.bind(service.id, issuer, "human-looking-subject", actor.id)
    business = BusinessRoleService(PostgresBusinessRoleRepository(database))
    role = business.create_role(code="machine-business", name="Machine Business")
    assignment = machines.assign_role(service.id, role.id, actor.id)
    directory = PostgresPrincipalDirectory(database)
    subject = Subject(service.id, SubjectKind.SERVICE)

    assert directory.resolve(issuer, "human-looking-subject") == subject
    facts = directory.principal(subject)
    assert facts.business_roles == (role.id,)
    assert facts.platform_roles == () and facts.memberships == ()
    business.set_role_status(role.id, RoleStatus.DISABLED)
    assert directory.principal(subject).business_roles == ()
    business.set_role_status(role.id, RoleStatus.ACTIVE)
    assert directory.principal(subject).business_roles == (role.id,)
    machines.revoke_assignment(assignment.id, actor.id)
    assert directory.principal(subject).business_roles == ()
    assert machines.list_assignments(service.id)[0].id == assignment.id
    identities.set_service_identity_status(service.id, LifecycleStatus.DISABLED)
    assert directory.resolve(issuer, "human-looking-subject") is None
    identities.set_service_identity_status(service.id, LifecycleStatus.ENABLED)
    assert directory.resolve(issuer, "human-looking-subject") == subject
    machines.unbind(binding.id, actor.id)
    assert directory.resolve(issuer, "human-looking-subject") is None
    assert machines.list_bindings(service.id)[0].id == binding.id


@pytest.mark.parametrize("disable_human", [False, True])
def test_corrupt_cross_kind_active_binding_collision_never_selects_one_subject(
    database: str,
    disable_human: bool,
) -> None:
    identities = IdentityService(PostgresIdentityRepository(database))
    human = identities.create_platform_user()
    service = identities.create_service_identity(name="Synthetic worker")
    issuer = "https://issuer.example.test"
    identities.register_identity_provider(name="Synthetic", issuer=issuer)
    identities.bind_identity(platform_user_id=human.id, issuer=issuer, subject="human")
    binding = PostgresMachineDirectory(database).bind(service.id, issuer, "machine", human.id)

    # Only the validated disposable fixture database is intentionally corrupted. Both real
    # public bind methods normally enforce cross-kind uniqueness through the database guard.
    with psycopg.connect(database) as connection:
        connection.execute(
            "ALTER TABLE platform_access.service_identity_bindings DISABLE TRIGGER ALL"
        )
        connection.execute(
            "UPDATE platform_access.service_identity_bindings SET subject = %s WHERE id = %s",
            ("human", binding.id),
        )
        connection.execute(
            "ALTER TABLE platform_access.service_identity_bindings ENABLE TRIGGER ALL"
        )
    if disable_human:
        identities.set_platform_user_status(human.id, LifecycleStatus.DISABLED)

    assert PostgresPrincipalDirectory(database).resolve(issuer, "human") is None
