from __future__ import annotations

from uuid import uuid4

import pytest

from agent_platform_api.organization.domain import OrganizationStatus
from agent_platform_api.organization.errors import (
    OrganizationConflictError,
    OrganizationHierarchyError,
    OrganizationNotFoundError,
)
from agent_platform_api.organization.in_memory import InMemoryOrganizationRepository
from agent_platform_api.organization.service import OrganizationService


def test_create_organization_tree_and_query_path_ancestors_descendants() -> None:
    organizations = OrganizationService(InMemoryOrganizationRepository())
    company = organizations.create_organization(name="Example Company", code="EXAMPLE")
    root = organizations.create_organization_unit(
        organization_id=company.id,
        parent_id=None,
        name="Company",
        code="ROOT",
        sort_order=0,
    )
    department = organizations.create_organization_unit(
        organization_id=company.id,
        parent_id=root.id,
        name="Engineering",
        code="ENG",
        sort_order=10,
    )
    team = organizations.create_organization_unit(
        organization_id=company.id,
        parent_id=department.id,
        name="Platform",
        code="PLATFORM",
        sort_order=20,
    )

    assert company.id != root.id
    assert [unit.code for unit in organizations.get_unit_path(team.id)] == [
        "ROOT",
        "ENG",
        "PLATFORM",
    ]
    assert [unit.id for unit in organizations.list_ancestors(team.id)] == [
        root.id,
        department.id,
    ]
    assert [unit.id for unit in organizations.list_descendants(root.id)] == [
        department.id,
        team.id,
    ]


def test_reject_self_parent_and_hierarchy_cycle() -> None:
    organizations = OrganizationService(InMemoryOrganizationRepository())
    company = organizations.create_organization(name="Example Company", code="EXAMPLE")
    root = organizations.create_organization_unit(
        organization_id=company.id,
        parent_id=None,
        name="Company",
        code="ROOT",
        sort_order=0,
    )
    department = organizations.create_organization_unit(
        organization_id=company.id,
        parent_id=root.id,
        name="Engineering",
        code="ENG",
        sort_order=10,
    )
    team = organizations.create_organization_unit(
        organization_id=company.id,
        parent_id=department.id,
        name="Platform",
        code="PLATFORM",
        sort_order=20,
    )

    with pytest.raises(OrganizationHierarchyError):
        organizations.move_organization_unit(department.id, department.id)
    with pytest.raises(OrganizationHierarchyError):
        organizations.move_organization_unit(root.id, team.id)

    assert [unit.code for unit in organizations.get_unit_path(team.id)] == [
        "ROOT",
        "ENG",
        "PLATFORM",
    ]


def test_platform_user_can_join_multiple_units_with_one_primary_membership() -> None:
    organizations = OrganizationService(InMemoryOrganizationRepository())
    company = organizations.create_organization(name="Example Company", code="EXAMPLE")
    root = organizations.create_organization_unit(
        organization_id=company.id,
        parent_id=None,
        name="Company",
        code="ROOT",
        sort_order=0,
    )
    engineering = organizations.create_organization_unit(
        organization_id=company.id,
        parent_id=root.id,
        name="Engineering",
        code="ENG",
        sort_order=10,
    )
    operations = organizations.create_organization_unit(
        organization_id=company.id,
        parent_id=root.id,
        name="Operations",
        code="OPS",
        sort_order=20,
    )
    platform_user_id = uuid4()

    primary = organizations.add_membership(
        platform_user_id=platform_user_id,
        organization_unit_id=engineering.id,
        membership_type="member",
        is_primary=True,
    )
    secondary = organizations.add_membership(
        platform_user_id=platform_user_id,
        organization_unit_id=operations.id,
        membership_type="member",
        is_primary=False,
    )

    assert primary.is_primary
    assert not secondary.is_primary
    assert {membership.organization_unit_id for membership in organizations.list_memberships(
        platform_user_id
    )} == {engineering.id, operations.id}
    with pytest.raises(OrganizationConflictError):
        organizations.add_membership(
            platform_user_id=platform_user_id,
            organization_unit_id=root.id,
            membership_type="member",
            is_primary=True,
        )


def test_disabled_unit_rejects_new_membership_and_preserves_history() -> None:
    organizations = OrganizationService(InMemoryOrganizationRepository())
    company = organizations.create_organization(name="Example Company", code="EXAMPLE")
    unit = organizations.create_organization_unit(
        organization_id=company.id,
        parent_id=None,
        name="Engineering",
        code="ENG",
        sort_order=0,
    )
    existing_user_id = uuid4()
    membership = organizations.add_membership(
        platform_user_id=existing_user_id,
        organization_unit_id=unit.id,
        membership_type="member",
        is_primary=True,
    )

    disabled = organizations.set_organization_unit_status(
        unit.id,
        OrganizationStatus.DISABLED,
    )

    assert disabled.status is OrganizationStatus.DISABLED
    assert organizations.list_memberships(existing_user_id) == (membership,)
    with pytest.raises(OrganizationConflictError):
        organizations.add_membership(
            platform_user_id=uuid4(),
            organization_unit_id=unit.id,
            membership_type="member",
            is_primary=False,
        )


def test_disabled_organization_rejects_new_units_and_memberships() -> None:
    organizations = OrganizationService(InMemoryOrganizationRepository())
    company = organizations.create_organization(name="Example Company", code="EXAMPLE")
    unit = organizations.create_organization_unit(
        organization_id=company.id,
        parent_id=None,
        name="Engineering",
        code="ENG",
        sort_order=0,
    )
    existing_user_id = uuid4()
    existing = organizations.add_membership(
        platform_user_id=existing_user_id,
        organization_unit_id=unit.id,
        membership_type="member",
        is_primary=True,
    )

    disabled = organizations.set_organization_status(
        company.id,
        OrganizationStatus.DISABLED,
    )

    assert disabled.status is OrganizationStatus.DISABLED
    assert organizations.list_memberships(existing_user_id) == (existing,)
    with pytest.raises(OrganizationConflictError):
        organizations.create_organization_unit(
            organization_id=company.id,
            parent_id=None,
            name="Operations",
            code="OPS",
            sort_order=10,
        )
    with pytest.raises(OrganizationConflictError):
        organizations.add_membership(
            platform_user_id=uuid4(),
            organization_unit_id=unit.id,
            membership_type="member",
            is_primary=False,
        )


def test_external_ids_are_scoped_by_source_and_duplicate_binding_is_rejected() -> None:
    organizations = OrganizationService(InMemoryOrganizationRepository())
    company = organizations.create_organization(name="Example Company", code="EXAMPLE")
    unit = organizations.create_organization_unit(
        organization_id=company.id,
        parent_id=None,
        name="Company",
        code="ROOT",
        sort_order=0,
    )

    hr_binding = organizations.bind_external_reference(
        source="hr",
        external_id="shared-id",
        organization_id=company.id,
    )
    ldap_binding = organizations.bind_external_reference(
        source="ldap",
        external_id="shared-id",
        organization_unit_id=unit.id,
    )

    assert hr_binding.id != ldap_binding.id
    with pytest.raises(OrganizationConflictError):
        organizations.bind_external_reference(
            source="hr",
            external_id="shared-id",
            organization_unit_id=unit.id,
        )


def test_physical_delete_fails_closed_for_referenced_units() -> None:
    organizations = OrganizationService(InMemoryOrganizationRepository())
    company = organizations.create_organization(name="Example Company", code="EXAMPLE")
    root = organizations.create_organization_unit(
        organization_id=company.id,
        parent_id=None,
        name="Company",
        code="ROOT",
        sort_order=0,
    )
    child = organizations.create_organization_unit(
        organization_id=company.id,
        parent_id=root.id,
        name="Engineering",
        code="ENG",
        sort_order=10,
    )
    member_unit = organizations.create_organization_unit(
        organization_id=company.id,
        parent_id=None,
        name="Membership",
        code="MEMBER",
        sort_order=20,
    )
    external_unit = organizations.create_organization_unit(
        organization_id=company.id,
        parent_id=None,
        name="External",
        code="EXTERNAL",
        sort_order=30,
    )
    empty_unit = organizations.create_organization_unit(
        organization_id=company.id,
        parent_id=None,
        name="Empty",
        code="EMPTY",
        sort_order=40,
    )
    organizations.add_membership(
        platform_user_id=uuid4(),
        organization_unit_id=member_unit.id,
        membership_type="member",
        is_primary=False,
    )
    organizations.bind_external_reference(
        source="hr",
        external_id="external-unit",
        organization_unit_id=external_unit.id,
    )

    with pytest.raises(OrganizationConflictError):
        organizations.delete_organization_unit(root.id)
    with pytest.raises(OrganizationConflictError):
        organizations.delete_organization_unit(member_unit.id)
    with pytest.raises(OrganizationConflictError):
        organizations.delete_organization_unit(external_unit.id)

    organizations.delete_organization_unit(empty_unit.id)
    with pytest.raises(OrganizationNotFoundError):
        organizations.get_unit_path(empty_unit.id)
    assert organizations.get_unit_path(child.id)[0].id == root.id
