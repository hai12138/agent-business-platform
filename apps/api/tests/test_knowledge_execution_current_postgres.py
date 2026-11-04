"""Opt-in current DB checks: each case creates proposed tables and facts inside one rollback.

No reset, committed schema/data, transport or provider call.
Never import destructive owned fixtures.
The private runner supplies an in-memory DSN through configure_current_database, not shell/env logs.
"""

from collections.abc import Iterator
from datetime import timedelta
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import psycopg
import pytest
from psycopg.types.json import Jsonb
from test_knowledge_execution import budget, command, plan

from agent_platform_api.content.execution_domain import (
    DispatchPlan,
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
        clock = repo.now()
        value = ExecutionBudget.model_validate(
            {
                **original.model_dump(),
                "owner_id": row[1],
                "generation_id": row[0],
                "configuration_digest": row[5],
                "created_at": clock,
                "expires_at": clock + timedelta(hours=1),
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


def test_worker_selection_preserves_active_owner_and_queued_identity(pg) -> None:
    repo, request = pg
    assert PostgresKnowledgeExecution(repo.dsn).next_queued(request.engine_id) == request
    other = request.model_copy(
        update={"id": uuid4(), "idempotency_key": uuid4(), "created_at": repo.now()}
    )
    repo.enqueue(other)
    assert repo.next_queued(request.engine_id) == request
    repo.transition(request.id, 1, "running")
    assert repo.active(request.engine_id) == request
    assert repo.next_queued(request.engine_id) == other


def test_normal_service_commits_one_budget_command_and_recovers_by_original_key(pg) -> None:
    from test_knowledge_execution_authority import Fixture as AuthorityFixture

    from agent_platform_api.authorization.domain import Subject, SubjectKind
    from agent_platform_api.content.execution_service import (
        ConfirmKnowledgeBudget,
        NormalKnowledgeService,
        StartKnowledgeCommand,
    )
    from agent_platform_api.persistence.content_configuration_repository import (
        PostgresConfigurationRepository,
    )

    repo, request = pg
    original = repo.budget(request.budget_id)
    generation = PostgresConfigurationRepository(repo.dsn).generation(request.generation_id)
    installed = AuthorityFixture().installed.model_copy(
        update={"model": original.model, "engine_id": request.engine_id}
    )
    asset = SimpleNamespace(disabled=False, environment="TEST")
    content = SimpleNamespace(
        human=Mock(),
        require=Mock(),
        asset=Mock(return_value=asset),
        repository=SimpleNamespace(
            asset=Mock(return_value=asset), published_coverage=Mock(return_value=None)
        ),
    )
    authority = SimpleNamespace(
        installed=installed,
        repository=repo,
        content=content,
        require=Mock(),
        publications=Mock(),
        configurations=SimpleNamespace(repository=PostgresConfigurationRepository(repo.dsn)),
    )
    launch = Mock()
    service = NormalKnowledgeService(authority, launch)
    actor = Subject(request.actor_id, SubjectKind.HUMAN)
    body = ConfirmKnowledgeBudget(
        generation_id=generation.id,
        kind="process",
        offer_digest=service._offer(generation, "process").digest(),
        limit=installed.ceiling,
        expires_at=repo.now() + timedelta(hours=1),
        idempotency_key=uuid4(),
    )
    confirmed = service.confirm_budget(request.asset_id, body, actor, uuid4())
    assert service.confirm_budget(request.asset_id, body, actor, uuid4()) == confirmed
    launch.assert_not_called()
    command_body = StartKnowledgeCommand(
        generation_id=generation.id, budget_id=confirmed.id, kind="process", idempotency_key=uuid4()
    )
    accepted = service.start(request.asset_id, command_body, actor, uuid4())
    assert service.start(request.asset_id, command_body, actor, uuid4()) == accepted
    launch.assert_called_once_with(accepted.command.id)
    reconstructed = NormalKnowledgeService(authority, Mock())
    with platform_connection(repo.dsn) as c:
        before = c.execute("SELECT count(*) FROM platform_content.outbox").fetchone()
    assert (
        reconstructed.receipt(request.asset_id, command_body.idempotency_key, actor, uuid4())
        == accepted
    )
    assert (
        reconstructed.budget_receipt(request.asset_id, body.idempotency_key, actor, uuid4())
        == confirmed
    )
    with platform_connection(repo.dsn) as c:
        assert c.execute("SELECT count(*) FROM platform_content.outbox").fetchone() == before
        assert c.execute(
            "SELECT count(*) FROM platform_knowledge_execution.command"
        ).fetchone() == (2,)
        assert c.execute("SELECT count(*) FROM platform_knowledge_execution.budget").fetchone() == (
            2,
        )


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


def test_cross_command_embedding_reuse_is_durable_and_does_not_charge(
    pg: tuple[PostgresKnowledgeExecution, ExecutionCommand],
) -> None:
    repo = start(pg)
    origin = repo.reserve(plan(pg[1]), b"synthetic")
    repo.claim(origin.id)
    repo.finish(
        DispatchResult(
            dispatch_id=origin.id,
            disposition="succeeded",
            response_sha256=sha256(b"{}").hexdigest(),
            actual_tokens=2,
            actual_cost_minor=1,
            created_at=repo.now(),
        ),
        b"{}",
    )
    repo.transition(pg[1].id, 2, "completed")
    following = pg[1].model_copy(update={"id": uuid4(), "idempotency_key": uuid4()})
    repo.enqueue(following)
    repo.transition(following.id, 1, "running")
    fresh = PostgresKnowledgeExecution(repo.dsn)
    assert (
        fresh.embedding_origin(following, fresh.budget(following.budget_id), origin.request_digest)
        == origin
    )
    assert fresh.reuse_embedding(following, origin.id) == b"{}"
    assert fresh.reuse_embedding(following, origin.id) == b"{}"
    assert fresh.usage(following.budget_id).requests == 1
    assert fresh.usage(following.budget_id).cost_minor == 1
    with platform_connection(repo.dsn) as c:
        assert c.execute(
            "SELECT count(*) FROM platform_knowledge_execution.embedding_reuse"
        ).fetchone() == (1,)
        with pytest.raises(psycopg.errors.UniqueViolation), c.transaction():
            fresh.reserve(plan(following), b"synthetic")


def test_engine_unknown_readback_retains_original_result_and_releases_workload(
    pg: tuple[PostgresKnowledgeExecution, ExecutionCommand],
) -> None:
    repo = start(pg)
    engine = DispatchPlan.model_validate(
        {
            **plan(pg[1]).model_dump(),
            "kind": "engine",
            "step": "dataset",
            "input_bytes": 0,
            "max_tokens": 0,
            "max_cost_minor": 0,
        }
    )
    repo.reserve(engine, b"synthetic")
    repo.claim(engine.id)
    repo.finish(
        DispatchResult(dispatch_id=engine.id, disposition="unknown", created_at=repo.now()), None
    )
    repo.transition(pg[1].id, 2, "unknown")
    with pytest.raises(ExecutionError, match="unresolved_dispatch"):
        repo.transition(pg[1].id, 3, "waiting_engine")
    repo.recover_engine(engine.id, b'{"observed":"exact-original"}', b'{"id":"original"}')
    fresh = PostgresKnowledgeExecution(repo.dsn)
    assert fresh.engine_response(engine.id) == b'{"id":"original"}'
    assert fresh.result(engine.id)[0].disposition == "unknown"
    assert fresh.transition(pg[1].id, 3, "waiting_engine").status == "waiting_engine"
    assert fresh.transition(pg[1].id, 4, "completed").status == "completed"
    with platform_connection(repo.dsn) as c:
        with pytest.raises(psycopg.Error, match="immutable"), c.transaction():
            c.execute("DELETE FROM platform_knowledge_execution.engine_recovery")


def test_embedding_unknown_cannot_be_resolved_with_engine_readback(
    pg: tuple[PostgresKnowledgeExecution, ExecutionCommand],
) -> None:
    repo = start(pg)
    embedding = repo.reserve(plan(pg[1]), b"synthetic")
    repo.claim(embedding.id)
    repo.finish(
        DispatchResult(dispatch_id=embedding.id, disposition="unknown", created_at=repo.now()), None
    )
    with platform_connection(repo.dsn) as c:
        with pytest.raises(psycopg.Error, match="recovery_unavailable"), c.transaction():
            repo.recover_engine(embedding.id, b"{}", b"{}")


def publication_fixture(pg):
    """Synthetic authorization/source views; real publication journal and union queries."""
    from test_knowledge_execution_sources import document

    from agent_platform_api.content.execution_processor import ProcessedSource, ProcessingReport
    from agent_platform_api.content.execution_publication import NormalKnowledgePublications
    from agent_platform_api.content.execution_sources import attribute_chunks
    from agent_platform_api.persistence.content_configuration_repository import (
        PostgresConfigurationRepository,
    )

    repo, request = pg
    start(pg)
    generation = PostgresConfigurationRepository(repo.dsn).generation(request.generation_id)
    sources = []
    for index, source in enumerate(generation.sources):
        text = document("synthetic source")
        text = text.model_copy(update={"file_id": source.file_id, "source_sha256": source.sha256})
        sources.append(
            ProcessedSource(
                file_id=source.file_id,
                source_sha256=source.sha256,
                text_sha256=text.text_sha256,
                document_id=f"document{index}",
                chunk_ids=(f"chunk{index}",),
                citations=attribute_chunks(text, (text.text,)).citations,
                readback_sha256=("e" * 64,),
            )
        )
    report = ProcessingReport(
        command_id=request.id,
        generation_id=request.generation_id,
        source_digest=request.source_digest,
        configuration_digest=request.configuration_digest,
        dataset_id="synthetic-dataset",
        dataset_readback_sha256="e" * 64,
        sources=tuple(sources),
    )
    repo.transition(request.id, 2, "completed", result=report.model_dump(mode="json"))
    asset = SimpleNamespace(
        revision=request.source_revision,
        selected_revision=request.source_revision,
        disabled=False,
        environment="TEST",
    )
    content = SimpleNamespace(
        repository=SimpleNamespace(
            dsn=repo.dsn,
            asset=Mock(return_value=asset),
            published_coverage=repo.content.published_coverage,
            event=repo.content.event,
        ),
        asset=Mock(return_value=asset),
        require=Mock(),
    )
    configurations = SimpleNamespace(
        repository=SimpleNamespace(dsn=repo.dsn, generation=Mock(return_value=generation)),
        content=content,
        read=Mock(return_value=generation),
    )
    return NormalKnowledgePublications(configurations, repo), report


def test_normal_publication_survives_replay_and_projects_no_invented_coverage(pg) -> None:
    from agent_platform_api.authorization.domain import Subject, SubjectKind
    from agent_platform_api.content.execution_publication import PublishKnowledge

    service, report = publication_fixture(pg)
    actor = Subject(pg[1].actor_id, SubjectKind.HUMAN)
    body = PublishKnowledge(
        command_id=pg[1].id,
        report_digest=report.digest(),
        expected_revision=pg[1].source_revision,
        idempotency_key=uuid4(),
    )
    published = service.publish(pg[1].asset_id, body, actor, uuid4())
    assert service.publish(pg[1].asset_id, body, actor, uuid4()) == published
    assert service.receipt(pg[1].asset_id, body.idempotency_key, actor, uuid4()) == published
    assert pg[0].content.published_coverage(pg[1].asset_id, pg[1].source_revision) == ()
    changed = body.model_copy(update={"report_digest": "d" * 64})
    with pytest.raises(ExecutionError, match="idempotency_conflict"):
        service.publish(pg[1].asset_id, changed, actor, uuid4())
    with pytest.raises(ExecutionError, match="already_published"):
        service.publish(
            pg[1].asset_id, body.model_copy(update={"idempotency_key": uuid4()}), actor, uuid4()
        )
    with platform_connection(pg[0].dsn) as c:
        with pytest.raises(psycopg.Error, match="immutable"), c.transaction():
            c.execute("DELETE FROM platform_knowledge_execution.publication")


def test_normal_publication_requires_matching_report_and_current_publish_authority(pg) -> None:
    from agent_platform_api.authorization.domain import Subject, SubjectKind
    from agent_platform_api.content.execution_publication import PublishKnowledge

    service, report = publication_fixture(pg)
    actor = Subject(pg[1].actor_id, SubjectKind.HUMAN)
    body = PublishKnowledge(
        command_id=pg[1].id,
        report_digest="d" * 64,
        expected_revision=pg[1].source_revision,
        idempotency_key=uuid4(),
    )
    with pytest.raises(ExecutionError, match="report_changed"):
        service.publish(pg[1].asset_id, body, actor, uuid4())
    service.content.require.side_effect = ExecutionError("synthetic_publish_denied")
    with pytest.raises(ExecutionError, match="publish_denied"):
        service.publish(
            pg[1].asset_id,
            body.model_copy(update={"report_digest": report.digest()}),
            actor,
            uuid4(),
        )
    assert service.by_version(pg[1].asset_id, pg[1].source_revision) is None


def test_human_coverage_uses_current_requirement_and_retained_quote_only(pg) -> None:
    from agent_platform_api.authorization.domain import Subject, SubjectKind
    from agent_platform_api.content.execution_publication import CoverageDecision, PublishKnowledge

    service, report = publication_fixture(pg)
    actor = Subject(pg[1].actor_id, SubjectKind.HUMAN)
    business, requirement = uuid4(), uuid4()
    service.requirements.read = Mock(
        return_value=(
            SimpleNamespace(
                requirements=(SimpleNamespace(id=requirement, description="synthetic requirement"),)
            ),
            "f" * 64,
        )
    )
    choice = CoverageDecision(
        business_id=business, business_revision=1, requirement_id=requirement, quote_ids=("d" * 64,)
    )
    body = PublishKnowledge(
        command_id=pg[1].id,
        report_digest=report.digest(),
        expected_revision=pg[1].source_revision,
        decisions=(choice,),
        idempotency_key=uuid4(),
    )
    with pytest.raises(ExecutionError, match="quote_mismatch"):
        service.publish(pg[1].asset_id, body, actor, uuid4())
    choice = choice.model_copy(update={"quote_ids": (next(iter(service.quote_ids(report))),)})
    published = service.publish(
        pg[1].asset_id, body.model_copy(update={"decisions": (choice,)}), actor, uuid4()
    )
    assert published.coverage[0].description == "synthetic requirement"
    assert published.coverage[0].business_digest == "f" * 64
    assert pg[0].content.published_coverage(pg[1].asset_id, pg[1].source_revision) == (
        "synthetic requirement",
    )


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
