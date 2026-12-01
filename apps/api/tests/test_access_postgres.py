from __future__ import annotations

import os
from collections.abc import Iterator
from urllib.parse import urlparse

import psycopg
import pytest
from psycopg import Error
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from agent_platform_api.persistence.access_migrations import AccessMigrationRunner
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.migrations import MigrationRunner, OrganizationMigrationRunner
from agent_platform_api.persistence.role_migrations import RoleMigrationRunner

DSN = os.getenv("S1_TEST_DATABASE_URL")
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def validated_test_dsn(dsn: str) -> str:
    """Pure fail-closed target validation shared with the disposable browser harness."""
    failure = "refusing changes outside the dedicated disposable S1 test database"
    development = os.environ.get("S1_TEST_ARM64_DEV")
    localhost = os.environ.get("S1_TEST_LOCALHOST")
    if development not in (None, "1") or localhost not in (None, "1"):
        raise ValueError(failure)
    port = 55433 if development == "1" else 55432
    host = "localhost" if localhost == "1" else "127.0.0.1"
    if any(name.upper().startswith("PG") and value for name, value in os.environ.items()):
        raise ValueError(failure)
    try:
        target = urlparse(dsn)
        if (
            target.scheme not in ("postgres", "postgresql")
            or target.query
            or target.fragment
            or (target.hostname, target.port, target.path, target.username)
            != (host, port, "/s1_identity_test", "s1_identity_test")
        ):
            raise ValueError(failure)
        effective = conninfo_to_dict(dsn)
        if tuple(effective.get(key) for key in ("host", "port", "dbname", "user")) != (
            host,
            str(port),
            "s1_identity_test",
            "s1_identity_test",
        ) or set(effective) - {"host", "port", "dbname", "user", "password"}:
            raise ValueError(failure)
        effective["hostaddr"] = "127.0.0.1"
        return make_conninfo("", **effective)
    except (Error, ValueError):
        raise ValueError(failure) from None


@pytest.fixture
def database() -> Iterator[str]:
    assert DSN is not None
    safe_dsn = validated_test_dsn(DSN)
    runners: tuple[
        MigrationRunner | OrganizationMigrationRunner | RoleMigrationRunner | AccessMigrationRunner,
        ...,
    ] = (
        MigrationRunner(safe_dsn),
        OrganizationMigrationRunner(safe_dsn),
        RoleMigrationRunner(safe_dsn),
        AccessMigrationRunner(safe_dsn),
    )
    for runner in reversed(runners):
        runner.down()
    for runner in runners:
        runner.up()
    # Migration 0110 column; the principal directory reads it for service identities.
    with psycopg.connect(safe_dsn, autocommit=True) as connection:
        connection.execute(
            "ALTER TABLE platform_identity.service_identities "
            "ADD COLUMN IF NOT EXISTS tenant_id uuid"
        )
    try:
        yield safe_dsn
    finally:
        for runner in reversed(runners):
            runner.down()


def test_new_policy_store_is_empty_and_uninitialized(database: str) -> None:
    snapshot = PostgresAccessRepository(database).policy_snapshot()
    assert snapshot.version == 0
    assert snapshot.policies == ()
    assert not snapshot.initialized


def test_local_bootstrap_creates_explicit_bounded_authority_once(database: str) -> None:
    from agent_platform_api.authorization.catalog import ADMIN_ACTIONS
    from agent_platform_api.identity.service import IdentityService
    from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository

    identities = IdentityService(PostgresIdentityRepository(database))
    user = identities.create_platform_user()
    identities.register_identity_provider(name="Synthetic", issuer="https://issuer.example.test")
    identities.bind_identity(
        platform_user_id=user.id, issuer="https://issuer.example.test", subject="administrator"
    )
    repository = PostgresAccessRepository(database)
    role_id = repository.bootstrap(user.id, trusted_issuer="https://issuer.example.test")
    snapshot = repository.policy_snapshot()
    assert snapshot.initialized and snapshot.version == 1
    assert {(p.resource_type, p.action) for p in snapshot.policies} == {
        (a.resource_type, a.action) for a in ADMIN_ACTIONS
    }
    assert all(
        p.role_id == role_id
        and p.domain.value == "platform"
        and p.effect.value == "allow"
        and p.scope.value == "all"
        for p in snapshot.policies
    )
    assert [event.event_type for event in repository.list_events()] == ["bootstrap"]
    with pytest.raises(ValueError, match="initialized"):
        repository.bootstrap(user.id, trusted_issuer="https://issuer.example.test")
    assert repository.policy_snapshot() == snapshot


def test_last_administrator_cannot_be_disabled(database: str) -> None:
    from agent_platform_api.authorization.errors import LastAdministratorError
    from agent_platform_api.identity.domain import LifecycleStatus
    from agent_platform_api.identity.service import IdentityService
    from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository

    identities = IdentityService(PostgresIdentityRepository(database))
    user = identities.create_platform_user()
    identities.register_identity_provider(name="Synthetic", issuer="https://issuer.example.test")
    identities.bind_identity(
        platform_user_id=user.id, issuer="https://issuer.example.test", subject="a"
    )
    PostgresAccessRepository(database).bootstrap(
        user.id, trusted_issuer="https://issuer.example.test"
    )
    with pytest.raises(LastAdministratorError):
        identities.set_platform_user_status(user.id, LifecycleStatus.DISABLED)
    assert identities.get_platform_user(user.id).status == LifecycleStatus.ENABLED


def test_policy_replacement_has_monotonic_version_and_rejects_stale_write(database: str) -> None:
    from uuid import uuid4

    from agent_platform_api.authorization.domain import (
        DecisionEffect,
        PermissionDomain,
        PermissionPolicy,
    )
    from agent_platform_api.authorization.errors import AccessConflictError
    from agent_platform_api.persistence.role_repository import PostgresPlatformRoleRepository
    from agent_platform_api.role.service import PlatformRoleService

    role = PlatformRoleService(PostgresPlatformRoleRepository(database)).create_role(
        code="reader", name="Reader"
    )
    repository = PostgresAccessRepository(database)
    rule = PermissionPolicy(
        uuid4(), role.id, PermissionDomain.PLATFORM, "read", "organization", DecisionEffect.ALLOW
    )
    snapshot = repository.replace_role_policies(
        PermissionDomain.PLATFORM, role.id, (rule,), expected_version=0, actor_id=uuid4()
    )
    assert snapshot.version == 1 and snapshot.policies == (rule,)
    with pytest.raises(AccessConflictError):
        repository.replace_role_policies(
            PermissionDomain.PLATFORM, role.id, (), expected_version=0, actor_id=uuid4()
        )
    assert repository.policy_snapshot() == snapshot
    empty = repository.replace_role_policies(
        PermissionDomain.PLATFORM, role.id, (), expected_version=1, actor_id=uuid4()
    )
    assert empty.version == 2 and empty.policies == ()
    assert repository.policy_history(PermissionDomain.PLATFORM, role.id) == (rule,)
    assert [e.event_type for e in repository.list_events()] == [
        "policy_replaced",
        "policy_replaced",
    ]
