"""Failure injection retains all real guards; only fresh owned PostgreSQL is used."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import psycopg
import pytest
from test_business_policy_migrations import prerequisites, synthetic_policy
from test_business_policy_repository import record, store  # noqa: F401 -- owned fixtures
from test_business_policy_schema import (  # noqa: F401 -- owned fixture
    BUSINESS,
    OTHER,
    POLICY,
    ROLE,
    target,
)
from test_business_policy_writes import command, writes  # noqa: F401 -- owned fixture
from tools.analyst_owned_postgres import owned_postgres
from tools.local_acceptance.migrate import migration_plan

from agent_platform_api.business.policy_write import PolicyWriteError
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.persistence.business_policy_migrations import BusinessPolicyMigrationRunner
from agent_platform_api.persistence.business_policy_repository import (
    PostgresBusinessPolicyRepository,
)
from agent_platform_api.persistence.business_policy_writes import PostgresBusinessPolicyWrites
from agent_platform_api.persistence.connection import platform_connection

pytestmark = pytest.mark.integration
TABLES = ("heads", "versions", "role_dependencies", "command_receipts", "audit", "outbox")


def snapshot(c):
    return [c.execute(f"SELECT to_jsonb(t) FROM platform_business_policy.{t} t "
                      "ORDER BY to_jsonb(t)::text").fetchall() for t in TABLES]


def invoke(writer, operation, value, identity=POLICY):
    return writer.create(value) if operation == "create" else writer.revise(identity, value)


@pytest.mark.parametrize("operation", ["create", "revise"])
@pytest.mark.parametrize("stage", ["versions", "command_receipts", "audit", "outbox", "head"])
def test_real_sql_failure_rolls_back_every_stage_even_when_caught(
    writes, monkeypatch,  # noqa: F811 -- imported owned fixture
    operation, stage
):
    writer, reader, c = writes
    identity = writer.create(command(c)).head.id
    value = command(c, 0 if operation == "create" else 1)
    before = snapshot(c)
    execute = psycopg.Connection.execute
    prefix = (("INSERT INTO" if operation == "create" else "UPDATE") +
              " platform_business_policy.heads") if stage == "head" else (
                  "INSERT INTO platform_business_policy." + stage)
    seen = []

    def fail(connection, query, *args, **kwargs):
        if isinstance(query, str) and query.startswith(prefix):
            seen.append(stage)
            return execute(connection, "SELECT 1/0")  # Real PG error, no removed constraint.
        return execute(connection, query, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(psycopg.Connection, "execute", fail)
        with pytest.raises(PolicyWriteError, match="^policy_store_unavailable$"):
            invoke(writer, operation, value, identity)
    assert seen == [stage]
    assert snapshot(c) == before
    assert reader.head(BUSINESS, identity).etag == 1
    assert invoke(writer, operation, value, identity).head.etag == (
        1 if operation == "create" else 2)  # Failure did not consume the key or poison caller.
    c.execute("SET CONSTRAINTS ALL IMMEDIATE")


@pytest.mark.parametrize("operation", ["create", "revise"])
@pytest.mark.parametrize("case", ["actor", "parent", "etag", "missing-role", "stale-role",
                                  "disabled-role", "duplicate-key"])
def test_rejected_commands_preserve_all_retained_rows(writes, operation, case):  # noqa: F811
    writer, _, c = writes
    first = command(c)
    identity = writer.create(first).head.id
    value = command(c, 0 if operation == "create" else 1)
    fields = value.model_dump(exclude_none=True)
    error = "policy_store_unavailable"
    if case == "actor":
        fields["actor_id"] = uuid4()
    elif case == "parent":
        fields["business_id"] = uuid4() if operation == "create" else OTHER
        error = "policy_store_unavailable" if operation == "create" else "policy_not_found"
    elif case == "etag":
        fields["expected_etag"] = 1 if operation == "create" else 10**30
        error = "policy_request_invalid" if operation == "create" else "policy_etag_conflict"
    elif case == "duplicate-key":
        fields["idempotency_key"] = first.idempotency_key
        error = "policy_idempotency_conflict"  # Internal new-command guard; not A7 replay.
    else:
        error = "policy_dependency_unavailable"
        if case == "disabled-role":
            c.execute("UPDATE platform_role.business_roles SET status='disabled' WHERE id=%s",
                      (ROLE,))
        else:
            ref = fields["definition"]["any_of_roles"][0]
            ref["resource_id" if case == "missing-role" else "version"] = (
                uuid4() if case == "missing-role" else "stale")
    value = type(value).model_validate(fields)
    before = snapshot(c)
    with pytest.raises(PolicyWriteError, match="^" + error + "$"):
        invoke(writer, operation, value, identity)
    assert snapshot(c) == before
    c.execute("SET CONSTRAINTS ALL IMMEDIATE")


def test_absent_policy_zero_revision_precondition_and_outer_rollback(writes):  # noqa: F811
    writer, reader, c = writes
    before = snapshot(c)
    with pytest.raises(PolicyWriteError, match="^policy_not_found$"):
        writer.revise(uuid4(), command(c, 1))
    with pytest.raises(PolicyWriteError, match="^policy_request_invalid$"):
        writer.revise(POLICY, command(c))
    assert snapshot(c) == before
    created = writer.create(command(c))
    writer.revise(created.head.id, command(c, 1))
    c.rollback()
    assert snapshot(c) == before
    assert reader.head(BUSINESS, created.head.id) is None


@pytest.mark.parametrize("operation", ["create", "revise"])
def test_deferred_commit_failure_returns_no_result_and_preserves_database(request, monkeypatch,
                                                                        operation):
    with owned_postgres() as pg:
        record(request, pg)
        prerequisites(pg)
        BusinessPolicyMigrationRunner(pg.dsn).up()
        with psycopg.connect(pg.dsn) as c:
            synthetic_policy(c)
            value = command(c, 0 if operation == "create" else 1)
            before = snapshot(c)
        execute = psycopg.Connection.execute

        def omit(connection, query, *args, **kwargs):
            if isinstance(query, str) and query.startswith(
                "INSERT INTO platform_business_policy.outbox"
            ):
                return execute(connection, "SELECT 1")  # Existing deferred FK must reject.
            return execute(connection, query, *args, **kwargs)

        with monkeypatch.context() as patch:
            patch.setattr(psycopg.Connection, "execute", omit)
            with pytest.raises(PolicyWriteError, match="^policy_store_unavailable$"):
                invoke(PostgresBusinessPolicyWrites(pg.dsn), operation, value)
        with psycopg.connect(pg.dsn) as reopened:
            assert snapshot(reopened) == before


def test_concurrent_etags_shared_security_latch_and_committed_history_reopen(request):
    with owned_postgres() as pg:
        record(request, pg)
        with psycopg.connect(pg.dsn) as c:
            for _, statement in migration_plan():
                c.execute(statement)
            synthetic_policy(c)
            first = command(c)
            values = [command(c, 1), command(c, 1)]
        created = PostgresBusinessPolicyWrites(pg.dsn).create(first)
        identity = created.head.id
        assert (created.head.current_version, created.head.etag, created.head.enabled) == (
            1, 1, False)
        reader = PostgresBusinessPolicyRepository(pg.dsn)
        original = reader.version(BUSINESS, identity, 1)
        digest = snapshot_hash(original.model_dump(mode="json", exclude_none=True))
        with platform_connection(pg.dsn) as owner:
            staged = PostgresBusinessPolicyWrites(pg.dsn).revise(identity, values[0])
            assert staged.head.etag == 2
            with pytest.raises(psycopg.errors.LockNotAvailable), psycopg.connect(pg.dsn) as other:
                other.execute("SELECT singleton FROM platform_access.state FOR UPDATE NOWAIT")
            owner.rollback()
        assert reader.head(BUSINESS, identity) == created.head
        start = Barrier(2)

        def revise(value):
            start.wait(timeout=10)
            try:
                return PostgresBusinessPolicyWrites(pg.dsn).revise(identity, value)
            except PolicyWriteError as error:
                return str(error)

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(revise, value) for value in values]
            results = [future.result(timeout=15) for future in futures]
        assert results.count("policy_etag_conflict") == 1
        winner = next(value for value in results if not isinstance(value, str))
        assert (winner.head.current_version, winner.head.etag, winner.head.enabled) == (2, 2, False)
        reopened = PostgresBusinessPolicyRepository(pg.dsn)
        assert reopened.head(BUSINESS, identity) == winner.head
        assert reopened.version(BUSINESS, identity, 1) == original
        assert reopened.role_dependencies(BUSINESS, identity, 1) == original.definition.any_of_roles
        assert snapshot_hash(reopened.version(BUSINESS, identity, 1).model_dump(
            mode="json", exclude_none=True)) == digest
        with psycopg.connect(pg.dsn) as c:
            assert [len(rows) for rows in snapshot(c)] == [2, 3, 3, 3, 3, 3]
            assert c.execute("SELECT command_id FROM platform_business_policy.command_receipts "
                "WHERE policy_id=%s AND definition_version=2", (identity,)).fetchone() == (
                    winner.command_id,)
