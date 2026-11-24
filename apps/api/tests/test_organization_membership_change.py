from __future__ import annotations

import json
from uuid import uuid4

import pytest

from agent_platform_api.authorization.application import Operation
from agent_platform_api.authorization.http import _route
from agent_platform_api.organization.domain import (
    MembershipStatus,
    OrganizationStatus,
    OrganizationUnit,
)
from agent_platform_api.organization.errors import (
    MembershipNotActiveError,
    OrganizationConflictError,
    OrganizationNotFoundError,
    PrimaryMembershipChangedError,
)
from agent_platform_api.organization.in_memory import InMemoryOrganizationRepository
from agent_platform_api.organization.service import OrganizationService


def make() -> tuple[OrganizationService, OrganizationUnit, OrganizationUnit, OrganizationUnit]:
    service = OrganizationService(InMemoryOrganizationRepository())
    company = service.create_organization(name="Example", code="EX")
    units = [
        service.create_organization_unit(
            organization_id=company.id,
            parent_id=None,
            name=name,
            code=name.upper(),
            sort_order=index,
        )
        for index, name in enumerate(("sales", "east", "ops"))
    ]
    return service, units[0], units[1], units[2]


def test_end_marks_the_membership_inactive_and_keeps_history() -> None:
    service, sales, _east, _ops = make()
    user = uuid4()
    membership = service.add_membership(
        platform_user_id=user,
        organization_unit_id=sales.id,
        membership_type="employee",
        is_primary=True,
    )
    ended = service.end_membership(membership.id)
    assert ended.status is MembershipStatus.INACTIVE and ended.effective_to is not None
    assert service.list_memberships(user)[0].status is MembershipStatus.INACTIVE
    with pytest.raises(MembershipNotActiveError):
        service.end_membership(membership.id)
    with pytest.raises(OrganizationNotFoundError):
        service.end_membership(uuid4())
    service.add_membership(
        platform_user_id=user,
        organization_unit_id=sales.id,
        membership_type="employee",
        is_primary=True,
    )


def test_transfer_ends_the_old_membership_and_carries_type_and_primary() -> None:
    service, sales, east, ops = make()
    user = uuid4()
    old = service.add_membership(
        platform_user_id=user,
        organization_unit_id=sales.id,
        membership_type="contractor",
        is_primary=True,
    )
    moved = service.transfer_membership(old.id, east.id)
    assert moved.organization_unit_id == east.id
    assert (moved.membership_type, moved.is_primary, moved.status) == (
        "contractor",
        True,
        MembershipStatus.ACTIVE,
    )
    rows = {row.id: row for row in service.list_memberships(user)}
    assert rows[old.id].status is MembershipStatus.INACTIVE
    with pytest.raises(OrganizationConflictError):
        service.transfer_membership(moved.id, east.id)
    other = service.add_membership(
        platform_user_id=user,
        organization_unit_id=ops.id,
        membership_type="employee",
        is_primary=False,
    )
    with pytest.raises(OrganizationConflictError):
        service.transfer_membership(other.id, east.id)
    with pytest.raises(MembershipNotActiveError):
        service.transfer_membership(old.id, ops.id)


def test_transfer_rejects_a_disabled_target() -> None:
    service, sales, east, _ops = make()
    membership = service.add_membership(
        platform_user_id=uuid4(),
        organization_unit_id=sales.id,
        membership_type="employee",
        is_primary=False,
    )
    service.set_organization_unit_status(east.id, OrganizationStatus.DISABLED)
    with pytest.raises(OrganizationConflictError):
        service.transfer_membership(membership.id, east.id)


def test_primary_switch_demotes_the_current_primary_and_rejects_stale_input() -> None:
    service, sales, east, ops = make()
    user = uuid4()
    first = service.add_membership(
        platform_user_id=user,
        organization_unit_id=sales.id,
        membership_type="employee",
        is_primary=True,
    )
    second = service.add_membership(
        platform_user_id=user,
        organization_unit_id=east.id,
        membership_type="employee",
        is_primary=False,
    )
    with pytest.raises(PrimaryMembershipChangedError):
        service.set_primary_membership(second.id, None)
    with pytest.raises(PrimaryMembershipChangedError):
        service.set_primary_membership(second.id, uuid4())
    promoted = service.set_primary_membership(second.id, first.id)
    assert promoted.is_primary
    rows = {row.id: row for row in service.list_memberships(user)}
    assert not rows[first.id].is_primary and rows[second.id].is_primary
    with pytest.raises(OrganizationConflictError):
        service.set_primary_membership(second.id, first.id)
    service.end_membership(second.id)
    third = service.add_membership(
        platform_user_id=user,
        organization_unit_id=ops.id,
        membership_type="employee",
        is_primary=False,
    )
    assert service.set_primary_membership(third.id, None).is_primary
    with pytest.raises(MembershipNotActiveError):
        service.set_primary_membership(second.id, None)


MEMBERSHIP, UNIT, REPLACED = (str(uuid4()) for _ in range(3))


def operations(path: str, body: object) -> tuple[Operation, tuple[Operation, ...]]:
    route = _route("POST", path, json.dumps(body).encode())
    assert route.operation is not None
    return route.operation, route.extra


def test_membership_write_routes_map_to_update_and_create_operations() -> None:
    operation, extra = operations(f"/v1/organization-memberships/{MEMBERSHIP}/end", {})
    assert (operation.action, operation.resource_type, str(operation.resource_id)) == (
        "update",
        "organization_membership",
        MEMBERSHIP,
    )
    assert extra == ()
    operation, extra = operations(
        f"/v1/organization-memberships/{MEMBERSHIP}/transfer", {"organization_unit_id": UNIT}
    )
    assert operation.action == "update"
    assert [(item.action, item.resource_type, str(item.target_resource_id)) for item in extra] == [
        ("create", "organization_membership", UNIT)
    ]
    operation, extra = operations(
        f"/v1/organization-memberships/{MEMBERSHIP}/primary",
        {"replaces_primary_membership_id": REPLACED},
    )
    assert [(item.action, item.resource_type, str(item.resource_id)) for item in extra] == [
        ("update", "organization_membership", REPLACED)
    ]
    _operation, extra = operations(
        f"/v1/organization-memberships/{MEMBERSHIP}/primary",
        {"replaces_primary_membership_id": None},
    )
    assert extra == ()
