# ruff: noqa: E501
from __future__ import annotations

import os
from uuid import UUID, uuid4

import psycopg
import pytest

from agent_platform_api.accounts.errors import AccountTypeError
from agent_platform_api.accounts.types import AccountType, AccountTypes
from agent_platform_api.persistence.enterprise_action_migrations import (
    EnterpriseActionMigrationRunner,
)

SUPER, ADMIN, OTHER_ADMIN, MEMBER = (uuid4() for _ in range(4))


class Fixed(AccountTypes):
    def __init__(self) -> None:
        super().__init__("unused")

    def super_admin_id(self) -> UUID | None:
        return SUPER

    def admin_ids(self) -> frozenset[UUID]:
        return frozenset({SUPER, ADMIN, OTHER_ADMIN})


def code(call: object) -> str:
    with pytest.raises(AccountTypeError) as error:
        call()  # type: ignore[operator]
    return error.value.code


def test_classification_is_super_admin_then_admin_then_member() -> None:
    rules = Fixed()
    assert rules.classify(SUPER) is AccountType.SUPER_ADMIN
    assert rules.classify(ADMIN) is AccountType.ADMIN
    assert rules.classify(MEMBER) is AccountType.MEMBER
    assert rules.classify_many([SUPER, ADMIN, MEMBER]) == {
        SUPER: AccountType.SUPER_ADMIN,
        ADMIN: AccountType.ADMIN,
        MEMBER: AccountType.MEMBER,
    }


def test_disable_and_delete_rules() -> None:
    rules = Fixed()
    rules.check_lifecycle(SUPER, ADMIN)
    rules.check_lifecycle(SUPER, MEMBER)
    rules.check_lifecycle(ADMIN, MEMBER)
    assert code(lambda: rules.check_lifecycle(ADMIN, ADMIN)) == "cannot_operate_on_self"
    assert code(lambda: rules.check_lifecycle(SUPER, SUPER)) == "cannot_operate_on_self"
    assert code(lambda: rules.check_lifecycle(ADMIN, SUPER)) == "super_admin_protected"
    assert code(lambda: rules.check_lifecycle(MEMBER, SUPER)) == "super_admin_protected"
    assert code(lambda: rules.check_lifecycle(ADMIN, OTHER_ADMIN)) == "super_admin_required"


def test_promote_and_demote_rules() -> None:
    rules = Fixed()
    rules.check_change(ADMIN, MEMBER, AccountType.ADMIN)
    rules.check_change(SUPER, MEMBER, AccountType.ADMIN)
    rules.check_change(SUPER, ADMIN, AccountType.MEMBER)
    assert code(lambda: rules.check_change(SUPER, MEMBER, AccountType.SUPER_ADMIN)) == "super_admin_unique"
    assert code(lambda: rules.check_change(ADMIN, ADMIN, AccountType.MEMBER)) == "cannot_operate_on_self"
    assert code(lambda: rules.check_change(SUPER, SUPER, AccountType.ADMIN)) == "cannot_operate_on_self"
    assert code(lambda: rules.check_change(ADMIN, SUPER, AccountType.MEMBER)) == "super_admin_protected"
    assert code(lambda: rules.check_change(ADMIN, OTHER_ADMIN, AccountType.MEMBER)) == "super_admin_required"
    assert code(lambda: rules.check_change(MEMBER, MEMBER, AccountType.ADMIN)) == "cannot_operate_on_self"
    other = uuid4()
    assert code(lambda: rules.check_change(MEMBER, other, AccountType.ADMIN)) == "administrator_required"


TEST_DATABASE_URL = os.getenv("S1_TEST_DATABASE_URL")
STUBS = """
CREATE SCHEMA platform_access; CREATE SCHEMA platform_identity; CREATE SCHEMA platform_role;
CREATE TABLE platform_identity.platform_users (id uuid PRIMARY KEY, status text NOT NULL);
CREATE TABLE platform_role.platform_roles (id uuid PRIMARY KEY, code text NOT NULL);
CREATE TABLE platform_role.platform_role_assignments (id uuid PRIMARY KEY, platform_user_id uuid, role_id uuid, status text NOT NULL, revoked_at timestamptz);
"""


@pytest.mark.integration
@pytest.mark.skipif(TEST_DATABASE_URL is None, reason="S1_TEST_DATABASE_URL is not set")
def test_0107_up_down_up_and_the_super_admin_cannot_be_changed() -> None:
    assert TEST_DATABASE_URL is not None
    runner = EnterpriseActionMigrationRunner(TEST_DATABASE_URL)
    with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as connection:
        for schema in ("platform_access", "platform_identity", "platform_role"):
            connection.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
        connection.execute(STUBS)
        role, assignment = uuid4(), uuid4()
        connection.execute("INSERT INTO platform_identity.platform_users VALUES (%s,'enabled'),(%s,'enabled')", (SUPER, ADMIN))
        connection.execute("INSERT INTO platform_role.platform_roles VALUES (%s,'installation_super_admin')", (role,))
        connection.execute("INSERT INTO platform_role.platform_role_assignments VALUES (%s,%s,%s,'active',NULL)", (assignment, SUPER, role))
    try:
        runner.up_super_admin()
        runner.down_super_admin()
        runner.up_super_admin()
        with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as connection:
            connection.execute("INSERT INTO platform_access.super_admin (platform_user_id) VALUES (%s)", (SUPER,))
            for statement, params in (
                ("INSERT INTO platform_access.super_admin (platform_user_id) VALUES (%s)", (ADMIN,)),
                ("UPDATE platform_access.super_admin SET platform_user_id=%s", (ADMIN,)),
                ("DELETE FROM platform_access.super_admin", ()),
                ("UPDATE platform_identity.platform_users SET status='disabled' WHERE id=%s", (SUPER,)),
                ("UPDATE platform_identity.platform_users SET status='deleted' WHERE id=%s", (SUPER,)),
                ("UPDATE platform_role.platform_role_assignments SET status='revoked', revoked_at=now() WHERE id=%s", (assignment,)),
            ):
                with pytest.raises(psycopg.Error):
                    connection.execute(statement, params)
            connection.execute("UPDATE platform_identity.platform_users SET status='disabled' WHERE id=%s", (ADMIN,))
    finally:
        with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as connection:
            for schema in ("platform_access", "platform_identity", "platform_role"):
                connection.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
