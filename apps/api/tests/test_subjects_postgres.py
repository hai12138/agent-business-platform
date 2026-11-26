# ruff: noqa: E501, SLF001
from __future__ import annotations

import os
from uuid import uuid4

import psycopg
import pytest

from agent_platform_api.identity.service import IdentityService
from agent_platform_api.organization.service import OrganizationService
from agent_platform_api.persistence.enterprise_action_migrations import (
    EnterpriseActionMigrationRunner,
)
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.migrations import MigrationRunner, OrganizationMigrationRunner
from agent_platform_api.persistence.organization_repository import PostgresOrganizationRepository
from agent_platform_api.persistence.runtime_people import PostgresRuntimePeople

TEST_DATABASE_URL = os.getenv("S1_TEST_DATABASE_URL")
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(TEST_DATABASE_URL is None, reason="S1_TEST_DATABASE_URL is not set"),
]

STUBS = """
CREATE SCHEMA IF NOT EXISTS platform_access; CREATE SCHEMA IF NOT EXISTS platform_business_policy;
CREATE SCHEMA IF NOT EXISTS platform_business; CREATE SCHEMA IF NOT EXISTS platform_role;
CREATE FUNCTION platform_access.protect_evidence() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'append-only'; END $$;
CREATE TABLE platform_business.businesses (id uuid PRIMARY KEY, owner_id uuid);
CREATE TABLE platform_role.platform_roles (id uuid PRIMARY KEY, code text, status text);
CREATE TABLE platform_role.platform_role_assignments (id uuid PRIMARY KEY, platform_user_id uuid, role_id uuid, status text, revoked_at timestamptz);
"""


def test_0108_up_down_up_history_guard_and_refusal() -> None:
    assert TEST_DATABASE_URL is not None
    runner = EnterpriseActionMigrationRunner(TEST_DATABASE_URL)
    with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as connection:
        for schema in ("platform_access", "platform_business_policy"):
            connection.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
        connection.execute("CREATE SCHEMA platform_access; CREATE SCHEMA platform_business_policy;")
        connection.execute(
            "CREATE FUNCTION platform_access.protect_evidence() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'append-only'; END $$"
        )
    try:
        runner.up_subject_policies()
        runner.down_subject_policies()
        runner.up_subject_policies()
        business, policy_id = uuid4(), uuid4()
        subject = f'{{"kind":"person","user_ids":["{uuid4()}"]}}'
        with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as connection:
            connection.execute(
                "INSERT INTO platform_access.business_subject_policies (id, business_id, subject, action, resource_type, effect, data_scope, field_scope, environment, valid_from_version) VALUES (%s,%s,%s::jsonb,'read','business_instance','allow','instance_participant','own_nodes','TEST',1)",
                (policy_id, business, subject),
            )
            for statement in (
                "UPDATE platform_access.business_subject_policies SET action='write'",
                "DELETE FROM platform_access.business_subject_policies",
                "INSERT INTO platform_access.business_subject_policies (id, business_id, subject, action, resource_type, effect, data_scope, environment, valid_from_version) VALUES (gen_random_uuid(), gen_random_uuid(), '{\"kind\":\"role\"}'::jsonb,'read','x','allow','all','TEST',1)",
                "INSERT INTO platform_access.business_subject_policies (id, business_id, subject, action, resource_type, effect, data_scope, environment, valid_from_version) VALUES (gen_random_uuid(), gen_random_uuid(), '{\"kind\":\"person\"}'::jsonb,'read','x','allow','bogus','TEST',1)",
            ):
                with pytest.raises(psycopg.Error):
                    connection.execute(statement)
            connection.execute(
                "UPDATE platform_access.business_subject_policies SET valid_until_version = 2 WHERE id = %s",
                (policy_id,),
            )
            with pytest.raises(psycopg.Error):
                connection.execute(
                    "UPDATE platform_access.business_subject_policies SET valid_until_version = 3 WHERE id = %s",
                    (policy_id,),
                )
            with pytest.raises(psycopg.Error):
                runner.down_subject_policies()
    finally:
        with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as connection:
            for schema in ("platform_access", "platform_business_policy"):
                connection.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")


def test_candidate_sql_leader_chain_and_test_operator() -> None:
    assert TEST_DATABASE_URL is not None
    identity, organization = (
        MigrationRunner(TEST_DATABASE_URL),
        OrganizationMigrationRunner(TEST_DATABASE_URL),
    )
    runner = EnterpriseActionMigrationRunner(TEST_DATABASE_URL)
    organization.down()
    identity.down()
    identity.up()
    organization.up()
    runner.up_unit_leader()
    with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as connection:
        for schema in ("platform_access", "platform_business_policy", "platform_business", "platform_role"):
            connection.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
        connection.execute(STUBS)
    try:
        users = IdentityService(PostgresIdentityRepository(TEST_DATABASE_URL))
        orgs = OrganizationService(PostgresOrganizationRepository(TEST_DATABASE_URL))
        boss, top_boss, member, sub, outsider, admin, owner = (
            users.create_platform_user().id for _ in range(7)
        )
        company = orgs.create_organization(name="Co", code="CO")
        top = orgs.create_organization_unit(organization_id=company.id, parent_id=None, name="top", code="T", sort_order=0)
        child = orgs.create_organization_unit(organization_id=company.id, parent_id=top.id, name="c", code="C", sort_order=0)
        orgs.set_unit_leader(top.id, top_boss)
        orgs.set_unit_leader(child.id, boss)
        for person, unit in ((member, top), (sub, child)):
            orgs.add_membership(platform_user_id=person, organization_unit_id=unit.id, membership_type="employee", is_primary=True)
        people = PostgresRuntimePeople(TEST_DATABASE_URL)
        assert people.leader_chain(sub) == (boss, top_boss)
        assert people.leader_chain(member) == (top_boss,)
        assert people.leader_chain(outsider) == ()
        assert people.subject_context(sub, (member,)).previous_leaders == ((top_boss,),)
        with psycopg.connect(TEST_DATABASE_URL) as connection:
            assert PostgresRuntimePeople._unit_members(connection, [top.id], True) == {member, sub}  # noqa: SLF001
            assert PostgresRuntimePeople._unit_members(connection, [top.id], False) == {member}  # noqa: SLF001
        business, role = uuid4(), uuid4()
        with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as connection:
            connection.execute("INSERT INTO platform_business.businesses VALUES (%s,%s)", (business, owner))
            connection.execute("INSERT INTO platform_role.platform_roles VALUES (%s,'installation_super_admin','active')", (role,))
            connection.execute("INSERT INTO platform_role.platform_role_assignments VALUES (%s,%s,%s,'active',NULL)", (uuid4(), admin, role))
        assert people.test_operator(business, "admin_test", admin)
        assert people.test_operator(business, "admin_test", owner)
        assert not people.test_operator(business, "admin_test", outsider)
        assert not people.test_operator(business, "api", admin)
        assert not people.test_operator(business, "api", owner)
    finally:
        with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as connection:
            for schema in ("platform_access", "platform_business_policy", "platform_business", "platform_role"):
                connection.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
        runner.down_unit_leader()
        organization.down()
        identity.down()


def test_subject_policy_write_path_versions_history_and_reads() -> None:
    from agent_platform_api.authorization.errors import AccessConflictError
    from agent_platform_api.persistence.access_repository import PostgresAccessRepository

    assert TEST_DATABASE_URL is not None
    runner = EnterpriseActionMigrationRunner(TEST_DATABASE_URL)
    with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as connection:
        for schema in ("platform_access", "platform_business_policy"):
            connection.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
        connection.execute(
            "CREATE SCHEMA platform_access; CREATE SCHEMA platform_business_policy;"
            "CREATE FUNCTION platform_access.protect_evidence() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'append-only'; END $$;"
            "CREATE TABLE platform_access.state (singleton boolean PRIMARY KEY DEFAULT true, policy_version bigint NOT NULL);"
            "INSERT INTO platform_access.state VALUES (true, 5);"
            "CREATE TABLE platform_access.outbox (id uuid PRIMARY KEY, event_type text, policy_version bigint, actor_id uuid, aggregate_id uuid);"
        )
    try:
        runner.up_subject_policies()
        repository = PostgresAccessRepository(TEST_DATABASE_URL)
        business, actor = uuid4(), uuid4()
        person = {"kind": "person", "user_ids": [str(uuid4())]}
        unit = {"kind": "org_unit", "unit_ids": [str(uuid4())], "include_descendants": True}
        row = {
            "subject": person,
            "action": "read",
            "resource_type": "business_instance",
            "effect": "allow",
            "data_scope": "instance_participant",
            "field_scope": "own_nodes",
            "environment": "TEST",
        }
        assert repository.replace_subject_policies(business, (row,), expected_version=5, actor_id=actor) == 6
        stored = repository.subject_policies(business)
        assert len(stored) == 1 and stored[0]["field_scope"] == "own_nodes" and stored[0]["valid_from_version"] == 6
        with pytest.raises(AccessConflictError):
            repository.replace_subject_policies(business, (row,), expected_version=5, actor_id=actor)
        second = {**row, "subject": unit, "effect": "deny", "data_scope": "all", "field_scope": None}
        assert repository.replace_subject_policies(business, (second,), expected_version=6, actor_id=actor) == 7
        current = repository.subject_policies(business)
        assert [r["effect"] for r in current] == ["deny"]
        with psycopg.connect(TEST_DATABASE_URL) as connection:
            history = connection.execute(
                "SELECT valid_from_version, valid_until_version FROM platform_access.business_subject_policies WHERE business_id = %s ORDER BY valid_from_version",
                (business,),
            ).fetchall()
            events = connection.execute("SELECT count(*) FROM platform_access.outbox").fetchone()
        assert history == [(6, 7), (7, None)] and events == (2,)
        assert repository.subject_policies(uuid4()) == ()
    finally:
        with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as connection:
            for schema in ("platform_access", "platform_business_policy"):
                connection.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
