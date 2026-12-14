# ruff: noqa: E501
"""The built-in administrator is recorded as the super administrator (fresh installs and the backfill)."""

from __future__ import annotations

import os
from collections.abc import Iterator
from uuid import UUID, uuid4

import psycopg
import pytest

from agent_platform_api.accounts.types import AccountType, AccountTypes
from agent_platform_api.persistence.enterprise_action_migrations import (
    EnterpriseActionMigrationRunner,
)
from agent_platform_api.persistence.installation_admin import InstallationAdminRepository

DSN = os.getenv("S1_TEST_DATABASE_URL")
STUBS = """
CREATE SCHEMA platform_access; CREATE SCHEMA platform_identity; CREATE SCHEMA platform_role;
CREATE TABLE platform_identity.platform_users (id uuid PRIMARY KEY, status text NOT NULL);
CREATE TABLE platform_role.platform_roles (id uuid PRIMARY KEY, code text NOT NULL, status text NOT NULL DEFAULT 'active');
CREATE TABLE platform_role.platform_role_assignments (id uuid PRIMARY KEY, platform_user_id uuid, role_id uuid, status text NOT NULL, revoked_at timestamptz);
CREATE TABLE platform_access.default_admin_setup (singleton boolean PRIMARY KEY DEFAULT true, platform_user_id uuid, stage text NOT NULL);
"""
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="S1_TEST_DATABASE_URL is not set"),
]
ADMIN, OTHER = uuid4(), uuid4()


def schemas(drop_only: bool = False) -> None:
    assert DSN is not None
    with psycopg.connect(DSN, autocommit=True) as connection:
        for schema in ("platform_access", "platform_identity", "platform_role"):
            connection.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
        if drop_only:
            return
        connection.execute(STUBS)
    EnterpriseActionMigrationRunner(DSN).up_super_admin()


@pytest.fixture
def database() -> Iterator[str]:
    assert DSN is not None
    schemas()
    try:
        yield DSN
    finally:
        schemas(drop_only=True)


def setup_admin(
    dsn: str, *, stage: str = "complete", status: str = "enabled", admin_role: bool = True
) -> UUID:
    role, assignment = uuid4(), uuid4()
    with psycopg.connect(dsn, autocommit=True) as connection:
        connection.execute(
            "INSERT INTO platform_identity.platform_users VALUES (%s,%s),(%s,'enabled')",
            (ADMIN, status, OTHER),
        )
        connection.execute(
            "INSERT INTO platform_role.platform_roles(id,code) VALUES (%s,'installation_super_admin')",
            (role,),
        )
        if admin_role:
            connection.execute(
                "INSERT INTO platform_role.platform_role_assignments VALUES (%s,%s,%s,'active',NULL)",
                (assignment, ADMIN, role),
            )
        connection.execute(
            "INSERT INTO platform_access.default_admin_setup(platform_user_id,stage) VALUES (%s,%s)",
            (ADMIN, stage),
        )
    return role


def rows(dsn: str) -> list[tuple[UUID]]:
    with psycopg.connect(dsn) as connection:
        return connection.execute(
            "SELECT platform_user_id FROM platform_access.super_admin"
        ).fetchall()


def test_the_backfill_records_the_builtin_admin_once_and_is_idempotent(database: str) -> None:
    setup_admin(database)
    repository = InstallationAdminRepository(database)
    assert AccountTypes(database).classify(ADMIN) is AccountType.ADMIN
    assert repository.ensure_super_admin() == "seeded"
    assert rows(database) == [(ADMIN,)]
    assert repository.ensure_super_admin() == "present"
    assert rows(database) == [(ADMIN,)]
    assert AccountTypes(database).classify(ADMIN) is AccountType.SUPER_ADMIN
    AccountTypes(database).check_lifecycle(ADMIN, OTHER)


def test_an_existing_super_admin_is_never_replaced(database: str) -> None:
    setup_admin(database)
    with psycopg.connect(database, autocommit=True) as connection:
        connection.execute(
            "INSERT INTO platform_access.super_admin(platform_user_id) VALUES (%s)", (OTHER,)
        )
    assert InstallationAdminRepository(database).ensure_super_admin() == "present"
    assert rows(database) == [(OTHER,)]


@pytest.mark.parametrize(
    "case", ["no_setup_row", "setup_incomplete", "user_disabled", "admin_role_missing"]
)
def test_an_unidentifiable_builtin_admin_writes_nothing(database: str, case: str) -> None:
    if case != "no_setup_row":
        setup_admin(
            database,
            stage="identity_created" if case == "setup_incomplete" else "complete",
            status="disabled" if case == "user_disabled" else "enabled",
            admin_role=case != "admin_role_missing",
        )
    assert InstallationAdminRepository(database).ensure_super_admin() == "unidentified"
    assert rows(database) == []


def test_the_bootstrap_path_seeds_and_a_plain_admin_still_cannot_delete_an_admin(
    database: str,
) -> None:
    setup_admin(database)
    repository = InstallationAdminRepository(database)
    assert repository.seed_super_admin(ADMIN) is True
    assert (
        repository.seed_super_admin(ADMIN) is False and repository.seed_super_admin(OTHER) is False
    )
    assert rows(database) == [(ADMIN,)]
    types = AccountTypes(database)
    third = uuid4()
    types.check_lifecycle(ADMIN, OTHER)

    # a plain administrator (not the super admin) cannot remove another administrator
    class Plain(AccountTypes):
        def admin_ids(self) -> frozenset[UUID]:
            return frozenset({ADMIN, OTHER, third})

    from agent_platform_api.accounts.errors import AccountTypeError

    with pytest.raises(AccountTypeError) as denied:
        Plain(database).check_lifecycle(third, OTHER)
    assert denied.value.code == "super_admin_required"
