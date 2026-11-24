"""Person deletion service rules, organization removal outcomes and route mappings."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest
from test_account_service import (
    ISSUER,
    SUBJECT,
    USER_ID,
    FakeAccess,
    FakeBindings,
    FakeIdentity,
    FakeKeycloak,
    FakeProfiles,
    FakeRoles,
    make_binding,
)

from agent_platform_api.accounts.errors import IdentityAdminUnavailableError, PersonRemovalError
from agent_platform_api.accounts.service import AccountService
from agent_platform_api.authorization.errors import LastAdministratorError
from agent_platform_api.authorization.http import _route
from agent_platform_api.identity.domain import LifecycleStatus, PlatformUser
from agent_platform_api.identity.errors import PrincipalDisabledError
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.organization.domain import MembershipStatus, OrganizationStatus
from agent_platform_api.organization.errors import (
    OrganizationHasUnitsError,
    UnitHasActiveMembersError,
    UnitHasChildrenError,
)
from agent_platform_api.organization.in_memory import InMemoryOrganizationRepository
from agent_platform_api.organization.service import OrganizationService

ACTOR = uuid4()


class RemovalAccess(FakeAccess):
    def current_subject(self):
        return SimpleNamespace(id=ACTOR)


class FakeRemoval:
    def __init__(self, open_tasks=0):
        self.open_tasks = open_tasks
        self.calls = []

    def open_task_count(self, user_id):
        return self.open_tasks

    def end_memberships(self, user_id, now):
        self.calls.append("memberships")
        return 2

    def revoke_roles(self, user_id):
        self.calls.append("roles")
        return 3, 1


class DeleteIdentity(FakeIdentity):
    def get_platform_user(self, user_id):
        return self.users[user_id]


def build(open_tasks=0, status=LifecycleStatus.ENABLED, fail=None, actor=ACTOR):
    access = RemovalAccess()
    identity = DeleteIdentity(fail_status=fail)
    identity.users[USER_ID] = PlatformUser(USER_ID, status, datetime.now(UTC), datetime.now(UTC))
    access.current_subject = lambda: SimpleNamespace(id=actor)  # type: ignore[method-assign]
    removal = FakeRemoval(open_tasks)
    keycloak = FakeKeycloak()
    service = AccountService(
        access,
        identity,
        FakeProfiles(),
        FakeBindings(make_binding()),
        keycloak,
        ISSUER,
        __import__("contextlib").nullcontext,
        FakeRoles(),
        removal,
    )
    return service, identity, removal, keycloak, access


def test_delete_person_cleans_up_and_disables_the_login() -> None:
    service, identity, removal, keycloak, access = build()
    result = service.delete_person(USER_ID)
    assert result == {
        "status": "deleted",
        "keycloak_synced": True,
        "ended_memberships": 2,
        "revoked_business_roles": 3,
        "revoked_platform_roles": 1,
    }
    assert identity.users[USER_ID].status is LifecycleStatus.DELETED
    assert removal.calls == ["memberships", "roles"]
    assert keycloak.enabled == [(SUBJECT, False)]
    operation = access.required[0]
    assert (operation.action, operation.resource_type, operation.administrative_lifecycle) == (
        "update",
        "platform_user",
        True,
    )


def test_delete_person_reports_unsynced_keycloak_without_failing() -> None:
    service, _identity, _removal, keycloak, _access = build()
    keycloak.fail = IdentityAdminUnavailableError("down")
    assert service.delete_person(USER_ID)["keycloak_synced"] is False


@pytest.mark.parametrize(
    ("kwargs", "code"),
    [
        ({"actor": USER_ID}, "cannot_delete_self"),
        ({"status": LifecycleStatus.DELETED}, "person_already_deleted"),
        ({"open_tasks": 4}, "person_has_open_tasks"),
        ({"fail": LastAdministratorError("last")}, "last_installation_admin"),
    ],
)
def test_delete_person_conflicts_do_not_touch_keycloak(kwargs, code) -> None:
    service, identity, removal, keycloak, _access = build(**kwargs)
    with pytest.raises(PersonRemovalError) as raised:
        service.delete_person(USER_ID)
    assert raised.value.code == code
    assert keycloak.enabled == []
    if code == "person_has_open_tasks":
        assert raised.value.open_tasks == 4 and removal.calls == []


def test_a_deleted_person_is_not_an_enabled_principal() -> None:
    class Repository:
        def get_provider_by_issuer(self, issuer):
            return SimpleNamespace(id=uuid4())

        def resolve_platform_user_id(self, provider, subject):
            return USER_ID

        def get_platform_user(self, user_id):
            return PlatformUser(
                user_id, LifecycleStatus.DELETED, datetime.now(UTC), datetime.now(UTC)
            )

    with pytest.raises(PrincipalDisabledError):
        IdentityService(Repository()).resolve_identity(issuer="i", subject="s")  # type: ignore[arg-type]


def organization() -> tuple[OrganizationService, object]:
    service = OrganizationService(InMemoryOrganizationRepository())
    return service, service.create_organization(name="Example", code="EX")


def test_unit_remove_deletes_empty_archives_used_and_blocks_active() -> None:
    service, company = organization()
    empty = service.create_organization_unit(
        organization_id=company.id, parent_id=None, name="a", code="A", sort_order=0
    )  # type: ignore[attr-defined]
    assert service.remove_organization_unit(empty.id) == "deleted"
    used = service.create_organization_unit(
        organization_id=company.id, parent_id=None, name="b", code="B", sort_order=0
    )  # type: ignore[attr-defined]
    member = uuid4()
    membership = service.add_membership(
        platform_user_id=member,
        organization_unit_id=used.id,
        membership_type="employee",
        is_primary=False,
    )
    with pytest.raises(UnitHasActiveMembersError):
        service.remove_organization_unit(used.id)
    service.end_membership(membership.id)
    assert service.remove_organization_unit(used.id) == "archived"
    assert service.list_memberships(member)[0].status is MembershipStatus.INACTIVE
    assert service.remove_organization_unit(used.id) == "archived"


def test_unit_remove_blocks_unarchived_children_and_archives_with_archived_children() -> None:
    service, company = organization()
    parent = service.create_organization_unit(
        organization_id=company.id, parent_id=None, name="p", code="P", sort_order=0
    )  # type: ignore[attr-defined]
    child = service.create_organization_unit(
        organization_id=company.id, parent_id=parent.id, name="c", code="C", sort_order=0
    )  # type: ignore[attr-defined]
    with pytest.raises(UnitHasChildrenError):
        service.remove_organization_unit(parent.id)
    assert service.remove_organization_unit(child.id) == "deleted"
    assert service.remove_organization_unit(parent.id) == "deleted"


def test_organization_remove_outcomes() -> None:
    service, company = organization()
    unit = service.create_organization_unit(
        organization_id=company.id, parent_id=None, name="a", code="A", sort_order=0
    )  # type: ignore[attr-defined]
    with pytest.raises(OrganizationHasUnitsError):
        service.remove_organization(company.id)  # type: ignore[attr-defined]
    service.set_organization_unit_status(unit.id, OrganizationStatus.ARCHIVED)
    assert service.remove_organization(company.id) == "archived"  # type: ignore[attr-defined]
    empty = service.create_organization(name="Empty", code="E")
    assert service.remove_organization(empty.id) == "deleted"


def test_removal_routes_map_to_the_approved_operations() -> None:
    target = uuid4()
    route = _route("DELETE", f"/v1/platform-users/{target}", b"")
    assert route.operation is not None
    assert (
        route.operation.action,
        route.operation.resource_type,
        route.operation.administrative_lifecycle,
    ) == ("update", "platform_user", True)
    route = _route("POST", f"/v1/organization-units/{target}/remove", json.dumps({}).encode())
    assert route.operation is not None
    assert (route.operation.action, route.operation.resource_type) == (
        "delete",
        "organization_unit",
    )
    route = _route("POST", f"/v1/organizations/{target}/remove", b"{}")
    assert route.operation is not None
    assert (route.operation.action, route.operation.resource_type) == ("update", "organization")
