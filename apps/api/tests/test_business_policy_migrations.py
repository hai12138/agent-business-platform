"""Explicit migration paths on fresh owned PostgreSQL; never an operator DSN."""
import json

import psycopg
import pytest
from psycopg import sql
from test_business_policy_commands_schema import create, evidence
from test_business_policy_schema import BUSINESS, ROLE, USER
from tools.analyst_owned_postgres import owned_postgres
from tools.local_acceptance.migrate import migration_plan

from agent_platform_api.persistence.business_migrations import BusinessMigrationRunner
from agent_platform_api.persistence.business_policy_migrations import (
    NAMES,
    BusinessPolicyMigrationRunner,
)
from agent_platform_api.persistence.migrations import MIGRATION_ROOT, MigrationRunner
from agent_platform_api.persistence.role_migrations import RoleMigrationRunner

pytestmark = pytest.mark.integration


@pytest.fixture
def pg(request):
    with owned_postgres() as value:
        request.node.user_properties.append(("owned_postgres", json.dumps({
            "id": value.container_id, "port": value.port,
            "volume": value.volume, "image": value.image_id})))
        yield value


def prerequisites(pg):
    for runner in (MigrationRunner, RoleMigrationRunner, BusinessMigrationRunner):
        runner(pg.dsn).up()


def relations(c):
    return c.execute("SELECT tablename FROM pg_tables WHERE "
                     "schemaname='platform_business_policy' ORDER BY tablename").fetchall()


def synthetic_policy(c):
    c.execute("INSERT INTO platform_identity.platform_users "
              "VALUES (%s,'enabled',now(),now())", (USER,))
    c.execute("INSERT INTO platform_business.businesses(id,owner_id) VALUES (%s,%s)",
              (BUSINESS, USER))
    c.execute("INSERT INTO platform_role.business_roles VALUES "
              "(%s,'synthetic-role','（虚构）审批人','','active',now(),now())", (ROLE,))
    create(c)
    return evidence(c)


def test_missing_prerequisites_leave_no_schema(pg):
    with pytest.raises(psycopg.errors.InvalidSchemaName):
        BusinessPolicyMigrationRunner(pg.dsn).up()
    with psycopg.connect(pg.dsn) as c:
        assert c.execute("SELECT to_regnamespace('platform_business_policy')").fetchone() == (None,)


def test_order_atomic_failures_empty_roundtrip_and_retained_down(pg, tmp_path):
    prerequisites(pg)
    runner = BusinessPolicyMigrationRunner(pg.dsn)
    for direction, order in (("up", NAMES), ("down", tuple(reversed(NAMES)))):
        if direction == "down":
            runner.up()
        (tmp_path / f"{order[0]}.{direction}.sql").write_text(
            (MIGRATION_ROOT / f"{order[0]}.{direction}.sql").read_text())
        (tmp_path / f"{order[1]}.{direction}.sql").write_text(
            "SELECT * FROM synthetic_missing_relation")
        broken = BusinessPolicyMigrationRunner(pg.dsn, tmp_path)
        with pytest.raises(psycopg.errors.UndefinedTable):
            getattr(broken, direction)()
        with psycopg.connect(pg.dsn) as c:
            assert relations(c) == ([] if direction == "up" else [
                ("audit",), ("command_receipts",), ("heads",),
                ("outbox",), ("role_dependencies",), ("versions",)])
    runner.down()
    with psycopg.connect(pg.dsn) as c:
        assert c.execute("SELECT to_regnamespace('platform_business_policy')").fetchone() == (None,)
    runner.up()
    with psycopg.connect(pg.dsn) as c:
        command = synthetic_policy(c)
    with pytest.raises(psycopg.errors.CheckViolation):
        runner.down()
    with psycopg.connect(pg.dsn) as c:
        assert c.execute("SELECT r.head_etag,r.enabled,r.success_status FROM "
            "platform_business_policy.command_receipts r JOIN platform_business_policy.audit a "
            "ON a.id=r.command_id JOIN platform_business_policy.outbox o ON o.id=a.id "
            "WHERE r.command_id=%s", (command,)).fetchone() == (1, False, 201)
        assert len(relations(c)) == 6


def old_snapshot(c):
    tables = c.execute("SELECT schemaname,tablename FROM pg_tables WHERE "
        "schemaname LIKE 'platform_%' AND schemaname<>'platform_business_policy' "
        "ORDER BY 1,2").fetchall()
    rows = [(s, t, c.execute(sql.SQL("SELECT to_jsonb(t) FROM {}.{} t "
        "ORDER BY to_jsonb(t)::text").format(sql.Identifier(s), sql.Identifier(t))).fetchall())
        for s, t in tables]
    functions = c.execute("SELECT n.nspname,p.proname,p.prosrc FROM pg_proc p JOIN "
        "pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname LIKE 'platform_%' "
        "AND n.nspname<>'platform_business_policy' ORDER BY 1,2,3").fetchall()
    constraints = c.execute("SELECT n.nspname,t.relname,c.conname,pg_get_constraintdef(c.oid) "
        "FROM pg_constraint c JOIN pg_class t ON t.oid=c.conrelid JOIN pg_namespace n ON "
        "n.oid=t.relnamespace WHERE n.nspname LIKE 'platform_%' AND "
        "n.nspname<>'platform_business_policy' ORDER BY 1,2,3").fetchall()
    return rows, functions, constraints


def test_complete_registered_plan_preserves_prior_facts_and_rolls_back_as_one(pg):
    plan = migration_plan()
    names = [name for name, _ in plan]
    core_names = [f"migrations/platform/{name}.up.sql" for name in NAMES]
    core_start = names.index(core_names[0])
    core_end = core_start + len(core_names)
    assert names[core_start:core_end] == core_names
    assert names[core_end:] == [
        "migrations/platform/0077_business_policy_runtime_audit.up.sql",
        "migrations/platform/0078_agent_published_knowledge_guard.up.sql",
        "migrations/platform/0079_credential_test_requester.up.sql",
    ]
    # A deliberate failure after every real statement must undo the entire fresh installation.
    with pytest.raises(psycopg.errors.UndefinedTable):
        with psycopg.connect(pg.dsn) as c:
            for _, statement in plan:
                c.execute(statement)
            c.execute("SELECT * FROM synthetic_missing_relation")
    with psycopg.connect(pg.dsn) as c:
        assert c.execute("SELECT count(*) FROM pg_namespace "
            "WHERE nspname LIKE 'platform_%'").fetchone() == (0,)
        for _, statement in plan[:core_start]:
            c.execute(statement)
        before = old_snapshot(c)
        for _, statement in plan[core_start:core_end]:
            c.execute(statement)
        c.execute("SET CONSTRAINTS ALL IMMEDIATE")
        assert old_snapshot(c) == before
        assert len(relations(c)) == 6
    with psycopg.connect(pg.dsn) as c:
        assert old_snapshot(c) == before
        assert len(relations(c)) == 6
        # Later approved migrations are outside the unchanged BPP core assertion.
        # 0077 adds its audit table; 0078 changes exactly the published-knowledge guard.
        # 0079 adds exactly one additive requester foreign key on connection_test.
        for _, statement in plan[core_end:]:
            c.execute(statement)
        c.execute("SET CONSTRAINTS ALL IMMEDIATE")
        complete = old_snapshot(c)
        assert complete[0] == before[0]
        requester_fk = (
            "platform_model_credentials",
            "connection_test",
            "connection_test_requested_by_fkey",
            "FOREIGN KEY (requested_by) REFERENCES "
            "platform_identity.platform_users(id) ON DELETE RESTRICT",
        )
        assert requester_fk in complete[2]
        assert [constraint for constraint in complete[2] if constraint != requester_fk] == (
            before[2]
        )
        before_functions = {(schema, name): body for schema, name, body in before[1]}
        after_functions = {(schema, name): body for schema, name, body in complete[1]}
        assert before_functions.keys() == after_functions.keys()
        assert {key for key in before_functions
                if before_functions[key] != after_functions[key]} == {
            ("platform_agent", "runtime_test_claim_source_guard"),
        }
        assert len(relations(c)) == 7
    with psycopg.connect(pg.dsn) as c:
        assert old_snapshot(c) == complete
        assert len(relations(c)) == 7
