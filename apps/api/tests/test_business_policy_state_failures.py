"""Owned PG state atomicity/lock ordering; not A7 auth replay or C4 runtime admission."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from time import monotonic, sleep
from uuid import uuid4

import psycopg
import pytest
from test_business_policy_migrations import prerequisites, synthetic_policy
from test_business_policy_repository import record
from test_business_policy_schema import BUSINESS, POLICY, ROLE
from test_business_policy_state import state_access, state_command, state_db  # noqa: F401
from test_business_policy_write_failures import snapshot
from test_business_policy_writes import command
from tools.analyst_owned_postgres import owned_postgres
from tools.local_acceptance.migrate import migration_plan

from agent_platform_api.business.policy_write import PolicyWriteError
from agent_platform_api.persistence.business_policy_migrations import BusinessPolicyMigrationRunner
from agent_platform_api.persistence.business_policy_repository import (
    PostgresBusinessPolicyRepository,
)
from agent_platform_api.persistence.business_policy_state import PostgresBusinessPolicyState
from agent_platform_api.persistence.business_policy_writes import PostgresBusinessPolicyWrites
from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.persistence.role_repository import PostgresBusinessRoleRepository
from agent_platform_api.role.domain import RoleStatus

pytestmark = pytest.mark.integration


@pytest.fixture
def durable(request):
    with owned_postgres() as pg:
        record(request, pg)
        with psycopg.connect(pg.dsn) as c:
            for _, statement in migration_plan():
                c.execute(statement)
            synthetic_policy(c)
        yield pg


@pytest.mark.parametrize("operation", ["enable", "disable"])
@pytest.mark.parametrize("stage", ["head", "command_receipts", "audit", "outbox"])
def test_each_sql_failure_rolls_back_and_key_remains_available(
    state_access, monkeypatch, operation, stage  # noqa: F811
):
    state, c = state_access
    if operation == "disable":
        state.enable(POLICY, state_command(c))
    value = state_command(c, 1 if operation == "enable" else 2)
    before = snapshot(c)
    prefix = "UPDATE platform_business_policy.heads" if stage == "head" else (
        "INSERT INTO platform_business_policy." + stage)
    execute, seen = psycopg.Connection.execute, []

    def fail(connection, query, *args, **kwargs):
        if isinstance(query, str) and query.startswith(prefix):
            seen.append(stage)
            return execute(connection, "SELECT 1/0")
        return execute(connection, query, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(psycopg.Connection, "execute", fail)
        with pytest.raises(PolicyWriteError, match="^policy_store_unavailable$"):
            getattr(state, operation)(POLICY, value)
    assert seen == [stage] and snapshot(c) == before
    result = getattr(state, operation)(POLICY, value)
    assert result.head.etag == value.expected_etag + 1
    assert result.head.enabled == (operation == "enable")
    c.execute("SET CONSTRAINTS ALL IMMEDIATE")


@pytest.mark.parametrize("operation", ["enable", "disable"])
def test_deferred_commit_failure_never_returns_success(durable, monkeypatch, operation):
    state = PostgresBusinessPolicyState(durable.dsn)
    with psycopg.connect(durable.dsn) as c:
        first = state_command(c)
    if operation == "disable":
        state.enable(POLICY, first)
    with psycopg.connect(durable.dsn) as c:
        value = state_command(c, 1 if operation == "enable" else 2)
        before = snapshot(c)
    execute = psycopg.Connection.execute

    def omit(connection, query, *args, **kwargs):
        if isinstance(query, str) and query.startswith(
            "INSERT INTO platform_business_policy.outbox"
        ):
            return execute(connection, "SELECT 1")  # Unchanged deferred FK must reject commit.
        return execute(connection, query, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(psycopg.Connection, "execute", omit)
        with pytest.raises(PolicyWriteError, match="^policy_store_unavailable$"):
            getattr(state, operation)(POLICY, value)
    with psycopg.connect(durable.dsn) as c:
        assert snapshot(c) == before


def test_outer_rollback_removes_both_transitions_and_all_evidence(state_access):  # noqa: F811
    state, c = state_access
    before = snapshot(c)
    state.enable(POLICY, state_command(c))
    state.disable(POLICY, state_command(c, 2))
    c.rollback()
    assert snapshot(c) == before


@pytest.mark.parametrize("case", ["actor", "parent", "create-key", "revise-key", "stale-role"])
def test_changed_identity_or_dependency_cannot_replay_or_write(
    state_access, state_db, case  # noqa: F811
):
    state, c = state_access
    value, target, error = state_command(c), POLICY, "policy_idempotency_conflict"
    if case in ("create-key", "revise-key"):
        writer = PostgresBusinessPolicyWrites(state_db.dsn)
        prior = command(c, 0 if case == "create-key" else 1)
        result = writer.create(prior) if case == "create-key" else writer.revise(POLICY, prior)
        target = result.head.id
        value = state_command(c, result.head.etag, idempotency_key=prior.idempotency_key)
    elif case == "stale-role":
        c.execute("UPDATE platform_role.business_roles SET updated_at=clock_timestamp() "
                  "WHERE id=%s", (ROLE,))
        error = "policy_dependency_unavailable"
    else:
        state.enable(POLICY, value)
        value = value.model_copy(update={"actor_id" if case == "actor" else "business_id": uuid4()})
        error = "policy_etag_conflict" if case == "actor" else "policy_not_found"
    before = snapshot(c)
    with pytest.raises(PolicyWriteError, match="^" + error + "$"):
        state.enable(target, value)
    assert snapshot(c) == before


@pytest.mark.parametrize("same_key", [True, False])
def test_concurrent_commands_commit_one_effect_and_reopen_original_result(durable, same_key):
    with psycopg.connect(durable.dsn) as c:
        value = state_command(c)
        values = [value, value if same_key else state_command(c)]
        before = snapshot(c)
    start = Barrier(2)

    def enable(item):
        start.wait(timeout=10)
        try:
            return PostgresBusinessPolicyState(durable.dsn).enable(POLICY, item)
        except PolicyWriteError as error:
            return str(error)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(enable, item) for item in values]
        results = [f.result(timeout=15) for f in futures]
    winner = next(r for r in results if not isinstance(r, str))
    assert (results[0] == results[1]) if same_key else results.count("policy_etag_conflict") == 1
    with psycopg.connect(durable.dsn) as c:
        after = snapshot(c)
        assert [len(a)-len(b) for a, b in zip(after, before, strict=True)] == [0, 0, 0, 1, 1, 1]
        assert after[1:3] == before[1:3]
        closing = state_command(c, 2)
    state = PostgresBusinessPolicyState(durable.dsn)
    state.disable(POLICY, closing)
    winning_request = values[results.index(winner)]
    assert state.enable(POLICY, winning_request) == winner
    head = PostgresBusinessPolicyRepository(durable.dsn).head(BUSINESS, POLICY)
    assert (head.etag, head.enabled) == (3, False)  # Replaying enable cannot re-enable.


def blocked(dsn, owner_pid):
    deadline = monotonic() + 5
    with psycopg.connect(dsn, autocommit=True) as observer:
        while monotonic() < deadline:
            row = observer.execute("SELECT EXISTS(SELECT 1 FROM pg_stat_activity "
                "WHERE %s=ANY(pg_blocking_pids(pid)))", (owner_pid,)).fetchone()
            if row[0]:
                return
            sleep(0.01)
    pytest.fail("competing repository did not wait on security transaction")


@pytest.mark.parametrize("role_first", [True, False])
def test_real_role_repository_and_enable_share_security_order(durable, role_first):
    state = PostgresBusinessPolicyState(durable.dsn)
    roles = PostgresBusinessRoleRepository(durable.dsn)
    with psycopg.connect(durable.dsn) as c:
        value = state_command(c)
    with ThreadPoolExecutor(max_workers=1) as pool:
        with platform_connection(durable.dsn) as owner:
            if role_first:
                roles.set_role_status(ROLE, RoleStatus.DISABLED)
                future = pool.submit(state.enable, POLICY, value)
            else:
                state.enable(POLICY, value)
                future = pool.submit(roles.set_role_status, ROLE, RoleStatus.DISABLED)
            blocked(durable.dsn, owner.info.backend_pid)
            assert not future.done()
        if role_first:
            with pytest.raises(PolicyWriteError, match="^policy_dependency_unavailable$"):
                future.result(timeout=10)
        else:
            assert future.result(timeout=10).status is RoleStatus.DISABLED
    head = PostgresBusinessPolicyRepository(durable.dsn).head(BUSINESS, POLICY)
    assert (head.etag, head.enabled) == ((1, False) if role_first else (2, True))
    if not role_first:
        with psycopg.connect(durable.dsn) as c:
            closing = state_command(c, 2)
        assert state.disable(POLICY, closing).head.enabled is False


def test_missing_security_infrastructure_fails_closed(request):
    with owned_postgres() as pg:
        record(request, pg)
        prerequisites(pg)
        BusinessPolicyMigrationRunner(pg.dsn).up()
        with psycopg.connect(pg.dsn) as c:
            synthetic_policy(c)
            value, before = state_command(c), snapshot(c)
        with pytest.raises(PolicyWriteError, match="^policy_store_unavailable$"):
            PostgresBusinessPolicyState(pg.dsn).enable(POLICY, value)
        with psycopg.connect(pg.dsn) as c:
            assert snapshot(c) == before
