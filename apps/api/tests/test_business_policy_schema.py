"""0075 constraints on a fresh owned PostgreSQL only; never consumes a supplied DSN."""
import json
from uuid import uuid4

import psycopg
import pytest
from psycopg.types.json import Jsonb
from tools.analyst_owned_postgres import owned_postgres

from agent_platform_api.business.policy_definition import PolicyDefinition
from agent_platform_api.persistence.business_migrations import BusinessMigrationRunner
from agent_platform_api.persistence.migrations import MIGRATION_ROOT, MigrationRunner
from agent_platform_api.persistence.role_migrations import RoleMigrationRunner

pytestmark = pytest.mark.integration
USER, BUSINESS, OTHER, ROLE, POLICY = (uuid4() for _ in range(5))
UP, DOWN = (MIGRATION_ROOT / f"0075_business_permission_policy.{d}.sql" for d in ("up", "down"))


@pytest.fixture(scope="module")
def target():
    with owned_postgres() as pg:
        for runner in (MigrationRunner, RoleMigrationRunner, BusinessMigrationRunner):
            runner(pg.dsn).up()
        with psycopg.connect(pg.dsn) as c:
            columns = c.execute("SELECT column_name FROM information_schema.columns "
                "WHERE table_schema='platform_role' AND table_name='business_roles'").fetchall()
            assert {"id", "updated_at", "status"} <= {row[0] for row in columns}
            c.execute("INSERT INTO platform_identity.platform_users "
                      "VALUES (%s,'enabled',now(),now())",
                      (USER,))
            c.execute("INSERT INTO platform_business.businesses(id,owner_id) "
                      "VALUES (%s,%s),(%s,%s)",
                      (BUSINESS, USER, OTHER, USER))
            c.execute("INSERT INTO platform_role.business_roles VALUES "
                "(%s,'synthetic-role','（虚构）审批人','','active',now(),now())", (ROLE,))
            c.execute(UP.read_text())
        yield pg


@pytest.fixture
def db(target, request):
    request.node.user_properties.append(("owned_postgres", json.dumps({
        "id": target.container_id, "port": target.port,
        "volume": target.volume, "image": target.image_id})))
    with psycopg.connect(target.dsn) as c:
        try:
            yield c
        finally:
            c.rollback()


def definition(c):
    stamp = c.execute("SELECT updated_at FROM platform_role.business_roles WHERE id=%s",
                      (ROLE,)).fetchone()[0].isoformat()
    return PolicyDefinition(name="（虚构）读取策略", resource_type="business_capability",
        action="query", scope="all", resource_ids=(),
        any_of_roles=[{"resource_id": ROLE, "version": stamp}]).model_dump(
            mode="json", exclude_none=True)


def append(c, version=1, business=BUSINESS, actor=USER, value=None):
    c.execute("INSERT INTO platform_business_policy.versions "
        "(policy_id,business_id,version,definition,created_by) VALUES (%s,%s,%s,%s,%s)",
        (POLICY, business, version, Jsonb(value if value is not None else definition(c)), actor))


def seed(c):
    c.execute("INSERT INTO platform_business_policy.heads(id,business_id) VALUES (%s,%s)",
              (POLICY, BUSINESS))
    append(c)
    c.execute("SET CONSTRAINTS ALL IMMEDIATE")
    c.execute("SET CONSTRAINTS ALL DEFERRED")


def test_create_revision_toggle_and_retained_role_dependency(db):
    seed(db)
    assert db.execute("SELECT current_version,enabled,etag FROM "
        "platform_business_policy.heads").fetchone() == (1, False, 1)
    before = db.execute("SELECT * FROM platform_business_policy.versions").fetchall()
    dependencies = db.execute("SELECT * FROM platform_business_policy.role_dependencies").fetchall()
    append(db, 2)
    db.execute("UPDATE platform_business_policy.heads SET current_version=2,etag=2")
    db.execute("UPDATE platform_business_policy.heads SET enabled=true,etag=3")
    db.execute("UPDATE platform_business_policy.heads SET enabled=false,etag=4")
    db.execute("UPDATE platform_role.business_roles SET status='disabled',updated_at=now()")
    db.execute("SET CONSTRAINTS ALL IMMEDIATE")
    assert db.execute("SELECT * FROM platform_business_policy.versions "
        "WHERE version=1").fetchall() == before
    assert db.execute("SELECT * FROM platform_business_policy.role_dependencies "
        "WHERE version=1").fetchall() == dependencies
    assert db.execute("SELECT count(*) FROM platform_business.businesses").fetchone() == (2,)


@pytest.mark.parametrize("table,mutation", [
    (t, m) for t in ("heads", "versions", "role_dependencies") for m in ("DELETE FROM", "TRUNCATE")
] + [("versions", "UPDATE"), ("role_dependencies", "UPDATE")])
def test_history_cannot_be_changed(db, table, mutation):
    seed(db)
    with pytest.raises(psycopg.errors.CheckViolation):
        db.execute(f"{mutation} platform_business_policy.{table}" +
                   (" SET version=version" if mutation == "UPDATE" else
                    " CASCADE" if mutation == "TRUNCATE" else ""))


@pytest.mark.parametrize("case", [
    "missing-current", "wrong-parent", "missing-parent", "missing-head", "skip-initial",
    "missing-actor", "duplicate", "zero", "skip", "unadvanced", "missing-role", "duplicate-role",
    "empty-roles", "extra-dependency", "move-parent", "etag", "implicit-enable", "enabled-create"])
def test_invalid_references_and_transitions_are_rejected(db, case):
    with pytest.raises(psycopg.IntegrityError):
        if case == "enabled-create":
            db.execute("INSERT INTO platform_business_policy.heads VALUES (%s,%s,1,true,1)",
                       (POLICY, BUSINESS))
        elif case in ("missing-current", "missing-parent", "missing-head", "skip-initial"):
            if case == "missing-head":
                append(db)
            else:
                db.execute("INSERT INTO platform_business_policy.heads(id,business_id) "
                           "VALUES (%s,%s)",
                           (POLICY, uuid4() if case == "missing-parent" else BUSINESS))
                if case == "skip-initial":
                    append(db, 2)
                    db.execute("UPDATE platform_business_policy.heads SET current_version=2,etag=2")
        else:
            seed(db)
            changes = {"move-parent": "business_id=%s,etag=2", "etag": "enabled=true",
                       "implicit-enable": "current_version=2,enabled=true,etag=2"}
            if case in changes:
                db.execute("UPDATE platform_business_policy.heads SET " + changes[case],
                           (OTHER,) if case == "move-parent" else None)
            elif case == "extra-dependency":
                db.execute("INSERT INTO platform_business_policy.role_dependencies "
                           "VALUES (%s,%s,1,%s,'fake')",
                           (POLICY, BUSINESS, ROLE))
            else:
                value = definition(db)
                if case == "missing-role":
                    value["any_of_roles"][0]["resource_id"] = str(uuid4())
                if case == "duplicate-role":
                    value["any_of_roles"] *= 2
                if case == "empty-roles":
                    value["any_of_roles"] = []
                append(db, {"duplicate": 1, "zero": 0, "skip": 3}.get(case, 2),
                       OTHER if case == "wrong-parent" else BUSINESS,
                       uuid4() if case == "missing-actor" else USER, value)
        db.execute("SET CONSTRAINTS ALL IMMEDIATE")


def test_down_refuses_retained_facts_and_empty_roundtrip(db):
    with db.transaction(force_rollback=True):
        seed(db)
        with pytest.raises(psycopg.errors.CheckViolation), db.transaction():
            db.execute(DOWN.read_text())
        assert db.execute("SELECT count(*) FROM "
            "platform_business_policy.versions").fetchone() == (1,)
    db.execute(DOWN.read_text())
    assert db.execute("SELECT to_regnamespace('platform_business_policy')").fetchone() == (None,)
    db.execute(UP.read_text())
    seed(db)
