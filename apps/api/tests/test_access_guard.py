# ruff: noqa: F811 -- pytest imports the shared public database fixture
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Barrier
from uuid import uuid4

import psycopg
import pytest
from test_access_postgres import database  # noqa: F401

from agent_platform_api.authorization.domain import DecisionEffect, PermissionDomain
from agent_platform_api.authorization.errors import LastAdministratorError
from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.role_repository import PostgresPlatformRoleRepository
from agent_platform_api.role.domain import RoleStatus
from agent_platform_api.role.service import PlatformRoleService

ISSUER = "https://issuer.example.test"


def test_untrusted_provider_cannot_supply_the_last_recoverable_administrator(database: str) -> None:  # noqa: F811
    identities = IdentityService(PostgresIdentityRepository(database))
    roles = PlatformRoleService(PostgresPlatformRoleRepository(database))
    first, second = identities.create_platform_user(), identities.create_platform_user()
    for issuer, user in ((ISSUER, first), ("https://untrusted.example.test", second)):
        identities.register_identity_provider(name="Test", issuer=issuer)
        identities.bind_identity(platform_user_id=user.id, issuer=issuer, subject="admin")
    role = PostgresAccessRepository(database).bootstrap(first.id, trusted_issuer=ISSUER)
    roles.assign_user(role, second.id)
    with pytest.raises(LastAdministratorError):
        identities.set_platform_user_status(first.id, LifecycleStatus.DISABLED)
    assert identities.get_platform_user(first.id).status is LifecycleStatus.ENABLED


def test_concurrent_removal_preserves_one_effective_administrator(database: str) -> None:  # noqa: F811
    identities = IdentityService(PostgresIdentityRepository(database))
    roles = PlatformRoleService(PostgresPlatformRoleRepository(database))
    first, second = identities.create_platform_user(), identities.create_platform_user()
    identities.register_identity_provider(name="Test", issuer=ISSUER)
    for index, user in enumerate((first, second)):
        identities.bind_identity(platform_user_id=user.id, issuer=ISSUER, subject=str(index))
    role = PostgresAccessRepository(database).bootstrap(first.id, trusted_issuer=ISSUER)
    roles.assign_user(role, second.id)
    barrier = Barrier(2)

    def disable(index: int) -> str:
        barrier.wait(timeout=5)
        try:
            identities.set_platform_user_status((first, second)[index].id, LifecycleStatus.DISABLED)
            return "disabled"
        except LastAdministratorError:
            return "preserved"

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(disable, (0, 1))) == ["disabled", "preserved"]
    assert (
        sum(
            identities.get_platform_user(user.id).status is LifecycleStatus.ENABLED
            for user in (first, second)
        )
        == 1
    )


@pytest.mark.parametrize(
    "mutation",
    [
        "unbind",
        "role_disable",
        "revoke",
        "remove_policy",
        "deny_policy",
        "provider_disable",
        "issuer_change",
    ],
)
def test_every_administrator_removal_vector_is_atomic(database: str, mutation: str) -> None:  # noqa: F811
    identities = IdentityService(PostgresIdentityRepository(database))
    roles = PlatformRoleService(PostgresPlatformRoleRepository(database))
    user = identities.create_platform_user()
    provider = identities.register_identity_provider(name="Test", issuer=ISSUER)
    binding = identities.bind_identity(platform_user_id=user.id, issuer=ISSUER, subject="admin")
    store = PostgresAccessRepository(database)
    role = store.bootstrap(user.id, trusted_issuer=ISSUER)
    assignment = roles.list_assignments(role)[0]
    before, events = store.policy_snapshot(), store.list_events()
    if mutation in ("provider_disable", "issuer_change"):
        with (
            pytest.raises(psycopg.DatabaseError) as failure,
            psycopg.connect(database) as connection,
        ):
            if mutation == "provider_disable":
                connection.execute(
                    "UPDATE platform_identity.identity_providers SET status = %s WHERE id = %s",
                    ("disabled", provider.id),
                )
            else:
                connection.execute(
                    "UPDATE platform_identity.identity_providers SET issuer = %s WHERE id = %s",
                    ("https://other.example.test", provider.id),
                )
        assert failure.value.sqlstate == "P1002"
    else:
        with pytest.raises(LastAdministratorError):
            if mutation == "unbind":
                identities.unbind_identity(binding.id)
            elif mutation == "role_disable":
                roles.set_role_status(role, RoleStatus.DISABLED)
            elif mutation == "revoke":
                roles.revoke_assignment(role, assignment.id)
            else:
                rules = (
                    ()
                    if mutation == "remove_policy"
                    else tuple(
                        replace(rule, id=uuid4(), effect=DecisionEffect.DENY)
                        for rule in before.policies
                    )
                )
                store.replace_role_policies(
                    PermissionDomain.PLATFORM,
                    role,
                    rules,
                    expected_version=before.version,
                    actor_id=user.id,
                )
    assert identities.resolve_identity(issuer=ISSUER, subject="admin") == user.id
    assert roles.get_role(role).status is RoleStatus.ACTIVE
    assert roles.list_assignments(role)[0] == assignment
    assert store.policy_snapshot() == before
    assert store.list_events() == events


@pytest.mark.parametrize("environment", ["", " surrounding ", "x" * 65, "bad\x00env"])
def test_bootstrap_rejects_invalid_environment_before_writing(
    database: str, environment: str
) -> None:  # noqa: F811
    store = PostgresAccessRepository(database)
    with pytest.raises(ValueError):
        store.bootstrap(uuid4(), environment, trusted_issuer=ISSUER)
    assert store.policy_state() == (0, False)
    assert store.list_events() == ()
