from uuid import uuid4

import psycopg
import pytest
from test_access_application import bootstrapped
from test_access_postgres import database  # noqa: F401

from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.authorization.errors import AccessConflictError
from agent_platform_api.persistence.access_migrations import AccessMigrationRunner
from agent_platform_api.persistence.role_repository import PostgresPlatformRoleRepository
from agent_platform_api.role.service import PlatformRoleService


def test_access_up_down_up_preserves_prior_platform_facts(database: str) -> None:  # noqa: F811
    _, store = bootstrapped(database)
    users = store.users()
    roles = PlatformRoleService(PostgresPlatformRoleRepository(database))
    prior_roles = roles.list_roles()
    prior_assignments = roles.list_assignments(prior_roles[0].id)
    runner = AccessMigrationRunner(database)
    runner.down()
    assert not runner.is_applied()
    assert store.users() == users
    assert roles.list_roles() == prior_roles
    assert roles.list_assignments(prior_roles[0].id) == prior_assignments
    runner.up()
    assert runner.is_applied()
    assert store.policy_state() == (0, False)
    assert store.users() == users
    # This destructive reset is not a production recovery/bootstrap shortcut.
    with pytest.raises(ValueError, match="collision"):
        store.bootstrap(users[0].id, trusted_issuer="https://issuer.example.test")


def test_future_reference_blocks_down_atomically(database: str) -> None:  # noqa: F811
    _, store = bootstrapped(database)
    before = store.policy_snapshot()
    with psycopg.connect(database) as connection:
        connection.execute(
            "CREATE TABLE platform_identity.access_rollback_probe "
            "(state BOOLEAN REFERENCES platform_access.state(singleton))"
        )
    try:
        with pytest.raises(psycopg.errors.DependentObjectsStillExist):
            AccessMigrationRunner(database).down()
        assert store.policy_snapshot() == before
        assert store.list_audits()[0].decision_code == "operator_bootstrap"
    finally:
        with psycopg.connect(database) as connection:
            connection.execute("DROP TABLE platform_identity.access_rollback_probe")


def test_policy_outbox_failure_rolls_back_revision_and_version(database: str) -> None:  # noqa: F811
    _, store = bootstrapped(database)
    role = PlatformRoleService(PostgresPlatformRoleRepository(database)).create_role(
        code="reader", name="Reader"
    )
    before, events = store.policy_snapshot(), store.list_events()
    with psycopg.connect(database) as connection:
        connection.execute(
            "ALTER TABLE platform_access.outbox ADD CONSTRAINT test_reject_policy_event "
            "CHECK (event_type <> 'policy_replaced') NOT VALID"
        )
    try:
        policy = PermissionPolicy(
            uuid4(),
            role.id,
            PermissionDomain.PLATFORM,
            "read",
            "platform_user",
            DecisionEffect.ALLOW,
        )
        with pytest.raises(AccessConflictError):
            store.replace_role_policies(
                PermissionDomain.PLATFORM,
                role.id,
                (policy,),
                expected_version=before.version,
                actor_id=uuid4(),
            )
        assert store.policy_snapshot() == before
        assert store.list_events() == events
        assert store.policy_history(PermissionDomain.PLATFORM, role.id) == ()
    finally:
        with psycopg.connect(database) as connection:
            connection.execute(
                "ALTER TABLE platform_access.outbox DROP CONSTRAINT test_reject_policy_event"
            )
