"""Opt-in current DB checks: each case creates six tables and facts inside one rollback.

No reset, committed schema/data, transport or provider call.
Never import destructive owned fixtures.
The private runner supplies an in-memory DSN through configure_current_database, not shell/env logs.
"""

from collections.abc import Iterator
from datetime import timedelta
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from psycopg.types.json import Jsonb
from test_knowledge_execution import budget, command, plan

from agent_platform_api.content.execution_domain import (
    DispatchResult,
    ExecutionBudget,
    ExecutionCommand,
    ExecutionError,
)
from agent_platform_api.content.execution_repository import PostgresKnowledgeExecution
from agent_platform_api.persistence.connection import platform_connection

_current_dsn: str | None = None
PROPOSAL = Path(__file__).resolve().parents[3] / "migrations/proposals"


def configure_current_database(dsn: str) -> None:
    from psycopg.conninfo import conninfo_to_dict

    target = conninfo_to_dict(dsn)
    if target.get("host") != "localhost" or target.get("dbname") != "local_acceptance_platform":
        raise ValueError("explicit_current_local_database_required")
    global _current_dsn
    _current_dsn = dsn


@pytest.fixture
def pg() -> Iterator[tuple[PostgresKnowledgeExecution, ExecutionCommand]]:
    if _current_dsn is None:
        pytest.skip("explicit current-local rollback runner required")
    repo = PostgresKnowledgeExecution(_current_dsn)
    with platform_connection(_current_dsn) as c:
        c.execute("SET LOCAL lock_timeout='3s'; SET LOCAL statement_timeout='15s'")
        assert c.execute("SELECT to_regnamespace('platform_knowledge_execution')").fetchone() == (
            None,
        )
        c.execute((PROPOSAL / "knowledge_execution.up.sql").read_text())
        row = c.execute(
            "SELECT id,actor_id,asset_id,source_revision,source_digest,configuration_digest "
            "FROM platform_content.configured_generation ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
        assert row is not None
        original = budget()
        value = ExecutionBudget.model_validate(
            {
                **original.model_dump(),
                "owner_id": row[1],
                "generation_id": row[0],
                "configuration_digest": row[5],
                "model": {**original.model.model_dump(), "owner_id": row[1]},
            }
        )
        repo.save_budget(value, row[2])
        request = ExecutionCommand.model_validate(
            {
                **command(value).model_dump(),
                "asset_id": row[2],
                "source_revision": row[3],
                "source_digest": row[4],
            }
        )
        repo.enqueue(request)
        try:
            yield repo, request
            c.execute("SET CONSTRAINTS ALL IMMEDIATE")
        finally:
            c.rollback()


def start(pg: tuple[PostgresKnowledgeExecution, ExecutionCommand]) -> PostgresKnowledgeExecution:
    repo, request = pg
    assert repo.transition(request.id, 1, "running").revision == 2
    return repo


def test_atomic_receipt_and_replay_survive_repository_recreation(
    pg: tuple[PostgresKnowledgeExecution, ExecutionCommand],
) -> None:
    repo, request = pg
    fresh = PostgresKnowledgeExecution(repo.dsn)
    assert fresh.receipt(request.actor_id, request.asset_id, request.idempotency_key) == request
    assert fresh.enqueue(request.model_copy(update={"id": uuid4(), "trace_id": uuid4()})) == request
    assert fresh.receipt(uuid4(), request.asset_id, request.idempotency_key) is None
    with pytest.raises(ExecutionError, match="idempotency_conflict"):
        fresh.enqueue(request.model_copy(update={"source_digest": "f" * 64}))


def test_exclusive_engine_and_terminal_release(
    pg: tuple[PostgresKnowledgeExecution, ExecutionCommand],
) -> None:
    repo = start(pg)
    request = pg[1]
    other = request.model_copy(update={"id": uuid4(), "idempotency_key": uuid4()})
    repo.enqueue(other)
    with pytest.raises(ExecutionError, match="engine_busy"):
        repo.transition(other.id, 1, "running")
    repo.transition(request.id, 2, "completed", result={"synthetic": True})
    assert repo.transition(other.id, 1, "running").status == "running"
    with pytest.raises(ExecutionError, match="state_conflict"):
        repo.transition(request.id, 3, "running")


def test_completed_duplicate_reads_same_bytes_and_one_claim(
    pg: tuple[PostgresKnowledgeExecution, ExecutionCommand],
) -> None:
    repo = start(pg)
    dispatch = repo.reserve(plan(pg[1]), b"synthetic")
    assert repo.claim(dispatch.id)
    assert not repo.claim(dispatch.id)
    response = b'{"synthetic":true}'
    result = DispatchResult(
        dispatch_id=dispatch.id,
        disposition="succeeded",
        response_sha256=sha256(response).hexdigest(),
        actual_tokens=2,
        actual_cost_minor=1,
        created_at=repo.now(),
    )
    repo.finish(result, response)
    fresh = PostgresKnowledgeExecution(repo.dsn)
    assert fresh.reserve(plan(pg[1]), b"synthetic") == dispatch
    assert fresh.result(dispatch.id) == (result, response)
    assert not fresh.claim(dispatch.id)
    assert fresh.usage(pg[1].budget_id).tokens == 2
    assert fresh.usage(pg[1].budget_id).requests == 1


def test_unknown_holds_budget_and_engine_after_restart(
    pg: tuple[PostgresKnowledgeExecution, ExecutionCommand],
) -> None:
    repo = start(pg)
    dispatch = repo.reserve(plan(pg[1]), b"synthetic")
    assert repo.claim(dispatch.id)
    repo.finish(
        DispatchResult(dispatch_id=dispatch.id, disposition="unknown", created_at=repo.now()), None
    )
    repo.transition(pg[1].id, 2, "unknown", diagnostic_code="response_lost")
    fresh = PostgresKnowledgeExecution(repo.dsn)
    assert fresh.usage(pg[1].budget_id).tokens == 10
    assert fresh.usage(pg[1].budget_id).cost_minor == 1
    assert not fresh.claim(dispatch.id)
    assert fresh.active(pg[1].engine_id) == pg[1]
    with pytest.raises(ExecutionError, match="unresolved_dispatch"):
        fresh.transition(pg[1].id, 3, "failed")


def test_claim_without_result_also_stays_unresolved(
    pg: tuple[PostgresKnowledgeExecution, ExecutionCommand],
) -> None:
    repo = start(pg)
    dispatch = repo.reserve(plan(pg[1]), b"synthetic")
    assert repo.claim(dispatch.id)
    with pytest.raises(ExecutionError, match="unresolved_dispatch"):
        repo.transition(pg[1].id, 2, "completed")


def test_parent_budget_counts_reservations_across_commands(
    pg: tuple[PostgresKnowledgeExecution, ExecutionCommand],
) -> None:
    repo = start(pg)
    for i in range(2):
        body = f"synthetic-{i}".encode()
        dispatched = repo.reserve(plan(pg[1], body), body)
        repo.claim(dispatched.id)
        repo.finish(
            DispatchResult(
                dispatch_id=dispatched.id,
                disposition="succeeded",
                response_sha256=sha256(b"{}").hexdigest(),
                actual_tokens=10,
                actual_cost_minor=1,
                created_at=repo.now(),
            ),
            b"{}",
        )
    repo.transition(pg[1].id, 2, "completed")
    following = pg[1].model_copy(update={"id": uuid4(), "idempotency_key": uuid4()})
    repo.enqueue(following)
    repo.transition(following.id, 1, "running")
    repo.reserve(plan(following, b"third"), b"third")
    with pytest.raises(ExecutionError, match="budget_exhausted"):
        repo.reserve(plan(following, b"fourth"), b"fourth")
    assert repo.usage(pg[1].budget_id).cost_minor == 3


def test_usage_overrun_is_retained_and_blocks_new_spend(
    pg: tuple[PostgresKnowledgeExecution, ExecutionCommand],
) -> None:
    repo = start(pg)
    dispatch = repo.reserve(plan(pg[1]), b"synthetic")
    repo.claim(dispatch.id)
    repo.finish(
        DispatchResult(
            dispatch_id=dispatch.id,
            disposition="succeeded",
            response_sha256=sha256(b"{}").hexdigest(),
            actual_tokens=50,
            actual_cost_minor=5,
            created_at=repo.now(),
        ),
        b"{}",
    )
    assert repo.usage(pg[1].budget_id).cost_minor == 5
    with pytest.raises(ExecutionError, match="budget_exhausted"):
        repo.reserve(plan(pg[1], b"next"), b"next")


def test_cancel_is_only_before_claim_and_cannot_claim_later(
    pg: tuple[PostgresKnowledgeExecution, ExecutionCommand],
) -> None:
    repo = start(pg)
    dispatch = repo.reserve(plan(pg[1]), b"synthetic")
    repo.finish(
        DispatchResult(dispatch_id=dispatch.id, disposition="cancelled", created_at=repo.now()),
        None,
    )
    assert repo.usage(pg[1].budget_id).cost_minor == 0
    with pytest.raises(ExecutionError, match="claim_unavailable"):
        repo.claim(dispatch.id)
    next_plan = repo.reserve(plan(pg[1], b"next"), b"next")
    repo.claim(next_plan.id)
    with pytest.raises(ExecutionError, match="claim_mismatch"):
        repo.finish(
            DispatchResult(
                dispatch_id=next_plan.id, disposition="cancelled", created_at=repo.now()
            ),
            None,
        )


def test_sql_guards_reject_inconsistent_payload_and_retained_rollback(
    pg: tuple[PostgresKnowledgeExecution, ExecutionCommand],
) -> None:
    repo = start(pg)
    with platform_connection(repo.dsn) as c:
        for statement, args in (
            (
                "UPDATE platform_knowledge_execution.command SET revision=99 WHERE id=%s",
                (pg[1].id,),
            ),
            ("DELETE FROM platform_knowledge_execution.command WHERE id=%s", (pg[1].id,)),
            (
                "UPDATE platform_knowledge_execution.budget SET payload='{}' WHERE id=%s",
                (pg[1].budget_id,),
            ),
        ):
            with pytest.raises(psycopg.Error), c.transaction():
                c.execute(statement, args)
        with pytest.raises(psycopg.Error, match="knowledge_execution_retained"), c.transaction():
            c.execute((PROPOSAL / "knowledge_execution.down.sql").read_text())


def test_receipt_replay_does_not_implicitly_extend_budget(
    pg: tuple[PostgresKnowledgeExecution, ExecutionCommand],
) -> None:
    repo, request = pg
    value = repo.budget(request.budget_id)
    assert repo.save_budget(value, request.asset_id) == value
    with pytest.raises(ExecutionError, match="idempotency_conflict"):
        repo.save_budget(
            value.model_copy(update={"expires_at": value.expires_at + timedelta(hours=1)}),
            request.asset_id,
        )


def test_sql_reservation_limit_is_independent_of_application_check(
    pg: tuple[PostgresKnowledgeExecution, ExecutionCommand],
) -> None:
    repo = start(pg)
    for i in range(3):
        body = f"reserved-{i}".encode()
        repo.reserve(plan(pg[1], body), body)
    body = b"over-budget"
    attempt = plan(pg[1], body)
    with platform_connection(repo.dsn) as c:
        with pytest.raises(psycopg.Error, match="knowledge_budget_exhausted"), c.transaction():
            event = repo.content.event(
                "knowledge_execution.synthetic", pg[1].asset_id, pg[1].actor_id, uuid4()
            )
            c.execute(
                "INSERT INTO platform_knowledge_execution.dispatch "
                "(id,command_id,step,kind,request_digest,payload,request_body,event_id) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    attempt.id,
                    attempt.command_id,
                    attempt.step,
                    attempt.kind,
                    attempt.request_digest,
                    Jsonb(attempt.model_dump(mode="json")),
                    body,
                    event,
                ),
            )
    assert repo.usage(pg[1].budget_id).requests == 3


def test_sql_state_requires_matching_append_only_event(
    pg: tuple[PostgresKnowledgeExecution, ExecutionCommand],
) -> None:
    repo, request = pg
    with platform_connection(repo.dsn) as c:
        with pytest.raises(psycopg.Error, match="knowledge_state_required"), c.transaction():
            c.execute(
                "UPDATE platform_knowledge_execution.command SET status='running',revision=2 "
                "WHERE id=%s",
                (request.id,),
            )
            c.execute("SET CONSTRAINTS ALL IMMEDIATE")
    assert repo.state(request.id).status == "queued"


def test_sql_cannot_cancel_already_claimed_request(
    pg: tuple[PostgresKnowledgeExecution, ExecutionCommand],
) -> None:
    repo = start(pg)
    dispatch = repo.reserve(plan(pg[1]), b"synthetic")
    repo.claim(dispatch.id)
    result = DispatchResult(dispatch_id=dispatch.id, disposition="cancelled", created_at=repo.now())
    with platform_connection(repo.dsn) as c:
        with pytest.raises(psycopg.Error, match="knowledge_claim_cannot_cancel"), c.transaction():
            event = repo.content.event(
                "knowledge_execution.synthetic", pg[1].asset_id, pg[1].actor_id, uuid4()
            )
            c.execute(
                "INSERT INTO platform_knowledge_execution.result "
                "(dispatch_id,payload,response_body,event_id) VALUES (%s,%s,NULL,%s)",
                (dispatch.id, Jsonb(result.model_dump(mode="json")), event),
            )
    assert repo.usage(pg[1].budget_id).cost_minor == 1
