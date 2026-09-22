import pytest

from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.identity.errors import IdentityNotFoundError, PrincipalDisabledError
from agent_platform_api.identity.in_memory import InMemoryIdentityRepository
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.role.domain import (
    BusinessRole,
    BusinessRoleAssignment,
    PlatformRole,
    PlatformRoleAssignment,
    RoleStatus,
)
from agent_platform_api.role.errors import RoleConflictError, RoleNotFoundError, RoleValidationError
from agent_platform_api.role.in_memory import (
    InMemoryBusinessRoleRepository,
    InMemoryPlatformRoleRepository,
)
from agent_platform_api.role.repository import RoleRepository
from agent_platform_api.role.service import BusinessRoleService, PlatformRoleService

type CatalogService = PlatformRoleService | BusinessRoleService

type CatalogRepository = (
    RoleRepository[PlatformRole, PlatformRoleAssignment]
    | RoleRepository[BusinessRole, BusinessRoleAssignment]
)


@pytest.fixture(params=["platform", "business"])
def catalog(
    request: pytest.FixtureRequest,
) -> tuple[CatalogService, CatalogRepository, IdentityService]:
    identities = InMemoryIdentityRepository()
    repository: CatalogRepository
    service: CatalogService
    if request.param == "platform":
        repository = InMemoryPlatformRoleRepository(identities)
        service = PlatformRoleService(repository)
    else:
        repository = InMemoryBusinessRoleRepository(identities)
        service = BusinessRoleService(repository)
    return service, repository, IdentityService(identities)


def test_create_platform_role_has_stable_id_and_catalog_readback() -> None:
    roles = PlatformRoleService(InMemoryPlatformRoleRepository(InMemoryIdentityRepository()))
    role = roles.create_role(code="platform-support", name="Platform support", description="Help")
    assert isinstance(role, PlatformRole)
    assert role.status is RoleStatus.ACTIVE
    assert role.code == "platform-support"
    assert roles.get_role(role.id) == role
    assert roles.list_roles() == (role,)


def test_business_catalog_is_separate_and_creation_is_unique_with_atomic_event() -> None:
    identities = InMemoryIdentityRepository()
    repository = InMemoryBusinessRoleRepository(identities)
    business = BusinessRoleService(repository)
    platform = PlatformRoleService(InMemoryPlatformRoleRepository(identities))
    first = business.create_role(code="support", name="Support")
    other = platform.create_role(code="support", name="Support")
    assert isinstance(first, BusinessRole)
    assert not isinstance(first, PlatformRole)
    assert first.id != other.id
    assert business.list_roles() == (first,)
    with pytest.raises(RoleNotFoundError):
        platform.get_role(first.id)
    with pytest.raises(RoleConflictError):
        business.create_role(code="support", name="Duplicate")
    with pytest.raises(RoleValidationError):
        business.create_role(code="  ", name="Invalid")
    events = repository.list_outbox_events()
    assert len(events) == 1
    assert events[0].event_type == "created"
    assert events[0].aggregate_type == "business_role"
    assert events[0].role_id == first.id
    assert events[0].status is RoleStatus.ACTIVE


def test_assignment_revoke_and_reassign_preserve_history(
    catalog: tuple[CatalogService, CatalogRepository, IdentityService],
) -> None:
    roles, repository, identities = catalog
    user = identities.create_platform_user()
    first = roles.create_role(code="support", name="Support")
    second = roles.create_role(code="operator", name="Operator")
    assignment = roles.assign_user(first.id, user.id)
    roles.assign_user(second.id, user.id)
    assert {r.id for r in roles.list_user_roles(user.id)} == {first.id, second.id}
    with pytest.raises(RoleConflictError):
        roles.assign_user(first.id, user.id)
    revoked = roles.revoke_assignment(first.id, assignment.id)
    assert revoked.status.value == "disabled"
    assert revoked.revoked_at is not None
    assert revoked.platform_user_id == user.id
    assert roles.list_assignments(first.id) == (revoked,)
    assert roles.list_user_roles(user.id) == (second,)
    assert roles.revoke_assignment(first.id, assignment.id) == revoked
    replacement = roles.assign_user(first.id, user.id)
    assert replacement.id != revoked.id
    assert roles.list_assignments(first.id) == (revoked, replacement)
    assert len(repository.list_outbox_events()) == 6


def test_lifecycle_gates_new_assignments_without_erasing_history(
    catalog: tuple[CatalogService, CatalogRepository, IdentityService],
) -> None:
    roles, repository, identities = catalog
    user = identities.create_platform_user()
    other = identities.create_platform_user()
    role = roles.create_role(code="operator", name="Operator")
    original = roles.assign_user(role.id, user.id)
    disabled = roles.set_role_status(role.id, RoleStatus.DISABLED)
    assert disabled.created_at == role.created_at
    assert roles.list_assignments(role.id) == (original,)
    assert roles.list_user_roles(user.id) == (disabled,)
    with pytest.raises(RoleConflictError):
        roles.assign_user(role.id, other.id)
    assert roles.set_role_status(role.id, RoleStatus.DISABLED) == disabled
    roles.set_role_status(role.id, RoleStatus.ACTIVE)
    identities.set_platform_user_status(other.id, LifecycleStatus.DISABLED)
    with pytest.raises(PrincipalDisabledError):
        roles.assign_user(role.id, other.id)
    machine = identities.create_service_identity(name="catalog-worker")
    with pytest.raises(IdentityNotFoundError):
        roles.assign_user(role.id, machine.id)
    with pytest.raises(RoleConflictError):
        roles.delete_role(role.id)
    roles.revoke_assignment(role.id, original.id)
    with pytest.raises(RoleConflictError):
        roles.delete_role(role.id)
    assert len(roles.list_assignments(role.id)) == 1
    assert len(repository.list_outbox_events()) == 5


def test_multiple_users_can_share_a_role_and_inactive_history_survives_user_disable(
    catalog: tuple[CatalogService, CatalogRepository, IdentityService],
) -> None:
    roles, _, identities = catalog
    first_user = identities.create_platform_user()
    second_user = identities.create_platform_user()
    role = roles.create_role(code="reviewer", name="Reviewer")
    first = roles.assign_user(role.id, first_user.id)
    second = roles.assign_user(role.id, second_user.id)
    identities.set_platform_user_status(first_user.id, LifecycleStatus.DISABLED)
    revoked = roles.revoke_assignment(role.id, first.id)
    assert roles.list_assignments(role.id) == (revoked, second)
    assert roles.list_user_assignments(first_user.id) == (revoked,)
    assert identities.get_platform_user(first_user.id).id == first.platform_user_id


@pytest.mark.parametrize(
    "code,name", [("", "Name"), ("x" * 129, "Name"), ("valid", " "), ("nul\x00", "Name")]
)
def test_invalid_catalog_metadata_leaves_no_role_or_event(
    catalog: tuple[CatalogService, CatalogRepository, IdentityService],
    code: str,
    name: str,
) -> None:
    roles, repository, _ = catalog
    with pytest.raises(RoleValidationError):
        roles.create_role(code=code, name=name)
    assert roles.list_roles() == ()
    assert repository.list_outbox_events() == ()
