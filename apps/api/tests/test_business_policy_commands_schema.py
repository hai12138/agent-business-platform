"""0076 evidence constraints on the A2 fresh-owned PG fixture; no supplied DSN."""
import hashlib
import json
from uuid import uuid4

import psycopg
import pytest
from test_business_policy_schema import (  # noqa: F401 -- shared owned fixtures
    BUSINESS,
    OTHER,
    POLICY,
    USER,
    append,
    db,
    target,
)

from agent_platform_api.persistence.migrations import MIGRATION_ROOT

pytestmark = pytest.mark.integration
UP, DOWN = (MIGRATION_ROOT / f"0076_business_policy_commands.{d}.sql" for d in ("up", "down"))
KEY = uuid4()


@pytest.fixture
def ledger(db):  # noqa: F811 -- pytest injects imported fixture
    db.execute(UP.read_text())
    return db


def create(c):
    c.execute("INSERT INTO platform_business_policy.heads(id,business_id) VALUES (%s,%s)",
              (POLICY, BUSINESS))
    append(c)


def evidence(c, operation="create", *, omitted=None, **changes):
    version, enabled, etag = c.execute("SELECT current_version,enabled,etag FROM "
        "platform_business_policy.heads WHERE id=%s", (POLICY,)).fetchone()
    bound = {"operation": operation, "target": str(POLICY), "expected_etag": etag - 1}
    row = dict(command_id=uuid4(), actor_id=USER, business_id=BUSINESS,
        idempotency_key=KEY, policy_id=POLICY, operation=operation,
        request_digest=hashlib.sha256(json.dumps(bound, sort_keys=True).encode()).hexdigest(),
        expected_etag=etag-1, definition_version=version, head_etag=etag,
        enabled=enabled, success_status=201 if operation == "create" else 200)
    row.update(changes)
    c.execute("INSERT INTO platform_business_policy.command_receipts (" + ",".join(row) +
              ") VALUES (" + ",".join(["%s"] * len(row)) + ")", tuple(row.values()))
    if omitted != "audit":
        c.execute("INSERT INTO platform_business_policy.audit VALUES (%s,7,%s)",
                  (row["command_id"], uuid4()))
    if omitted != "outbox":
        c.execute("INSERT INTO platform_business_policy.outbox(id) VALUES (%s)",
                  (row["command_id"],))
    return row["command_id"]


def test_four_operations_retain_original_receipt_and_exact_facts(ledger):
    c = ledger
    create(c)
    first = evidence(c)
    original = c.execute("SELECT * FROM platform_business_policy.command_receipts").fetchall()
    for op, update in [("revise", "current_version=2"), ("enable", "enabled=true"),
                       ("disable", "enabled=false")]:
        if op == "revise":
            append(c, 2)
        c.execute("UPDATE platform_business_policy.heads SET etag=etag+1," + update)
        evidence(c, op, idempotency_key=uuid4())
    c.execute("SET CONSTRAINTS ALL IMMEDIATE")
    assert c.execute("SELECT * FROM platform_business_policy.command_receipts WHERE "
                     "command_id=%s", (first,)).fetchall() == original
    assert c.execute("SELECT r.operation,r.definition_version,r.head_etag,r.enabled,"
        "r.success_status,a.authority_version FROM platform_business_policy.outbox o "
        "JOIN platform_business_policy.audit a ON a.id=o.id JOIN "
        "platform_business_policy.command_receipts r ON r.command_id=a.id "
        "ORDER BY o.sequence").fetchall() == [
            ("create", 1, 1, False, 201, 7), ("revise", 2, 2, False, 200, 7),
            ("enable", 2, 3, True, 200, 7), ("disable", 2, 4, False, 200, 7)]


@pytest.mark.parametrize("changes", [
    {"business_id": OTHER}, {"policy_id": uuid4()}, {"actor_id": uuid4()},
    {"definition_version": 0}, {"definition_version": 2}, {"head_etag": 0},
    {"head_etag": 2}, {"expected_etag": 1}, {"enabled": True},
    {"operation": "delete"}, {"operation": "revise"}, {"operation": "enable"},
    {"operation": "disable"}, {"request_digest": "not-a-digest"},
    {"success_status": 200}, {"applied_at": "infinity"}, {"actor_id": None},
])
def test_invalid_receipts_reject_without_partial_effects(ledger, changes):
    with pytest.raises(psycopg.IntegrityError), ledger.transaction():
        create(ledger)
        evidence(ledger, **changes)
        ledger.execute("SET CONSTRAINTS ALL IMMEDIATE")
    for table in ("heads", "versions", "role_dependencies", "command_receipts", "audit", "outbox"):
        assert ledger.execute(
            f"SELECT count(*) FROM platform_business_policy.{table}").fetchone() == (0,)


@pytest.mark.parametrize("missing", ["receipt", "audit", "outbox"])
def test_mutation_cannot_commit_missing_evidence(ledger, missing):
    with pytest.raises(psycopg.IntegrityError), ledger.transaction():
        create(ledger)
        if missing != "receipt":
            evidence(ledger, omitted=missing)
        ledger.execute("SET CONSTRAINTS ALL IMMEDIATE")
    assert ledger.execute("SELECT count(*) FROM platform_business_policy.heads").fetchone() == (0,)


@pytest.mark.parametrize("table", ["audit", "outbox"])
def test_orphan_evidence_rejected(ledger, table):
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        ledger.execute(f"INSERT INTO platform_business_policy.{table}(id) VALUES (%s)"
            if table == "outbox" else
            "INSERT INTO platform_business_policy.audit VALUES (%s,1,gen_random_uuid())",
            (uuid4(),))


@pytest.mark.parametrize("table,mutation", [
    (t, m) for t in ("command_receipts", "audit", "outbox")
    for m in ("UPDATE", "DELETE FROM", "TRUNCATE")])
def test_evidence_history_immutable(ledger, table, mutation):
    create(ledger)
    evidence(ledger)
    ledger.execute("SET CONSTRAINTS ALL IMMEDIATE")
    column = "command_id" if table == "command_receipts" else "id"
    with pytest.raises(psycopg.errors.CheckViolation):
        ledger.execute(f"{mutation} platform_business_policy.{table}" +
            (f" SET {column}={column}" if mutation == "UPDATE" else
             " CASCADE" if mutation == "TRUNCATE" else ""))


def test_key_is_cross_operation_actor_business_scoped(ledger):
    create(ledger)
    evidence(ledger)
    ledger.execute("UPDATE platform_business_policy.heads SET enabled=true,etag=2")
    with pytest.raises(psycopg.errors.UniqueViolation), ledger.transaction():
        evidence(ledger, "enable")  # Same actor/Business/key, different operation.
    actor = uuid4()
    ledger.execute("INSERT INTO platform_identity.platform_users "
                   "VALUES (%s,'enabled',now(),now())", (actor,))
    evidence(ledger, "enable", actor_id=actor)
    ledger.execute("SET CONSTRAINTS ALL IMMEDIATE")
    assert ledger.execute("SELECT count(*) FROM "
        "platform_business_policy.command_receipts").fetchone() == (2,)


def test_empty_down_and_retained_history_refusal(ledger):
    ledger.execute(DOWN.read_text())
    assert ledger.execute(
        "SELECT to_regclass('platform_business_policy.command_receipts')").fetchone() == (None,)
    ledger.execute(UP.read_text())
    create(ledger)
    evidence(ledger)
    with pytest.raises(psycopg.errors.CheckViolation), ledger.transaction():
        ledger.execute(DOWN.read_text())
    ledger.execute("SET CONSTRAINTS ALL IMMEDIATE")
    assert ledger.execute("SELECT count(*) FROM platform_business_policy.outbox").fetchone() == (1,)


@pytest.mark.parametrize("values", ["-1,gen_random_uuid()", "NULL,gen_random_uuid()", "1,NULL"])
def test_audit_requires_authority_revision_and_trace(ledger, values):
    create(ledger)
    command = evidence(ledger)
    with pytest.raises(psycopg.errors.CheckViolation if values.startswith("-")
                       else psycopg.errors.NotNullViolation):
        ledger.execute("INSERT INTO platform_business_policy.audit VALUES (%s," + values + ")",
                       (command,))


def test_same_key_in_another_business_is_independent(ledger):
    create(ledger)
    evidence(ledger)
    other_policy = uuid4()
    ledger.execute("INSERT INTO platform_business_policy.heads(id,business_id) VALUES (%s,%s)",
                   (other_policy, OTHER))
    ledger.execute("INSERT INTO platform_business_policy.versions "
        "(policy_id,business_id,version,definition,created_by) SELECT %s,%s,1,definition,%s "
        "FROM platform_business_policy.versions WHERE policy_id=%s AND version=1",
        (other_policy, OTHER, USER, POLICY))
    evidence(ledger, policy_id=other_policy, business_id=OTHER)
    ledger.execute("SET CONSTRAINTS ALL IMMEDIATE")
    assert set(ledger.execute("SELECT business_id FROM platform_business_policy.command_receipts "
        "WHERE actor_id=%s AND idempotency_key=%s", (USER, KEY)).fetchall()) == {
            (BUSINESS,), (OTHER,)}


@pytest.mark.parametrize("reuse_command", [True, False])
def test_one_command_and_one_receipt_per_head_etag(ledger, reuse_command):
    create(ledger)
    command = evidence(ledger)
    with pytest.raises(psycopg.errors.UniqueViolation):
        evidence(ledger, idempotency_key=uuid4(),
                 command_id=command if reuse_command else uuid4())
