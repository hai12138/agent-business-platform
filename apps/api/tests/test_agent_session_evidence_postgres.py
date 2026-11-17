"""Migration 0091: session-sourced runtime-test evidence and evaluation results."""

import json
from collections.abc import Iterator
from typing import Any
from uuid import uuid4

import psycopg
import pytest
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_agent_assembly_integrity import assembled_agent as assembled_agent
from test_agent_entry_authority import EntryAuthorityScenario
from test_agent_entry_authority import entry_authority as entry_authority
from test_agent_entry_configuration import entry_database as entry_database
from test_agent_invocation_integrity import stored_invocation as stored_invocation
from test_agent_invocations import agent_invocation_database as agent_invocation_database
from test_agent_session_worker_postgres import ROW1, install_session_branch
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_conversation_routing import routing_database as routing_database
from test_conversation_service import conversation_database as conversation_database
from test_conversation_turns import turn_database as turn_database
from test_routing_evaluation_postgres import (
    build,
    count,
    request_for,
)
from test_routing_evaluation_postgres import (
    routing_evaluation_database as routing_evaluation_database,
)
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.agent_session_worker import DshAgentSessionWorker, SessionModel
from agent_platform_api.agent.availability_domain import AgentRuntimeDeployRequest
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.gateway_authentication import VerifiedForward
from agent_platform_api.agent.routing_evaluation_worker import AgentRoutingEvaluationWorker
from agent_platform_api.agent.runtime_evidence_domain import AgentRuntimeTestRequest
from agent_platform_api.agent.runtime_evidence_worker import AgentRuntimeTestWorker
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.persistence.agent_availability_migrations import (
    AgentAvailabilityMigrationRunner,
)
from agent_platform_api.persistence.agent_routing_follow_up_action_choice_migrations import (
    AgentRoutingFollowUpActionChoiceMigrationRunner,
)
from agent_platform_api.persistence.agent_routing_follow_up_field_values_migrations import (
    AgentRoutingFollowUpFieldValuesMigrationRunner,
)
from agent_platform_api.persistence.agent_routing_follow_up_migrations import (
    AgentRoutingFollowUpMigrationRunner,
)
from agent_platform_api.persistence.agent_session_message_length_migrations import (
    AgentSessionMessageLengthMigrationRunner,
)
from agent_platform_api.persistence.agent_session_repository import PostgresAgentSessionRepository
from agent_platform_api.persistence.migrations import MIGRATION_ROOT
from agent_platform_api.release_governance.source import PlatformReleaseSource

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]

UP89 = (MIGRATION_ROOT / "0089_agent_session_runs.up.sql").read_text(encoding="utf-8")
DOWN89 = (MIGRATION_ROOT / "0089_agent_session_runs.down.sql").read_text(encoding="utf-8")
UP91 = (MIGRATION_ROOT / "0091_agent_session_evidence.up.sql").read_text(encoding="utf-8")
DOWN91 = (MIGRATION_ROOT / "0091_agent_session_evidence.down.sql").read_text(encoding="utf-8")
UP92 = (MIGRATION_ROOT / "0092_agent_session_message_length.up.sql").read_text(encoding="utf-8")
DOWN92 = (MIGRATION_ROOT / "0092_agent_session_message_length.down.sql").read_text(encoding="utf-8")
TABLES89 = UP89[: UP89.index("DO $upgrade$")]
TABLES_DOWN89 = DOWN89[
    DOWN89.index("ALTER TABLE platform_agent.invocations DROP CONSTRAINT IF EXISTS") :
]
PURGE = (
    "platform_agent.runtime_test_results",
    "platform_agent.runtime_test_dispatches",
    "platform_agent.invocation_outbox",
    "platform_agent.query_receipts",
    "platform_agent.invocations",
    "platform_agent.routing_evaluation_outbox",
    "platform_agent.routing_evaluation_results",
    "platform_agent.routing_evaluation_conversations",
    "platform_conversation.session_tool_results",
    "platform_conversation.session_tool_calls",
    "platform_conversation.session_messages",
    "platform_conversation.session_steps",
    "platform_conversation.session_run_endings",
    "platform_conversation.session_runs",
)


@pytest.fixture
def session_evidence_database(routing_evaluation_database: str) -> Iterator[str]:
    dsn = routing_evaluation_database
    with psycopg.connect(dsn) as connection:
        connection.execute(TABLES89)
        install_session_branch(connection)
        connection.execute(UP91)
    try:
        yield dsn
    finally:
        with psycopg.connect(dsn) as connection:
            connection.execute("SET session_replication_role = replica")
            for table in PURGE:
                connection.execute(f"DELETE FROM {table}")  # noqa: S608
            connection.execute("SET session_replication_role = DEFAULT")
            connection.execute(DOWN91)
            guard = connection.execute(
                "SELECT pg_get_functiondef("
                "'platform_agent.invocation_source_guard()'::regprocedure)"
            ).fetchone()
            assert guard is not None
            connection.execute(guard[0].replace(ROW1.group(2), ROW1.group(1)))
            connection.execute(TABLES_DOWN89)


def rows(dsn: str, sql: str, *args: Any) -> list[tuple[Any, ...]]:
    with psycopg.connect(dsn) as connection:
        return connection.execute(sql, args).fetchall()


def sse(text: str) -> bytes:
    events = [
        {"choices": [{"delta": {"content": text}}]},
        {"choices": [], "usage": {"prompt_tokens": 5, "completion_tokens": 2}},
    ]
    return (
        "".join("data: " + json.dumps(e, ensure_ascii=False) + "\n\n" for e in events)
        + "data: [DONE]\n\n"
    ).encode()


class TextHost:
    def run_turn(self, start: dict[str, Any], *, on_http: Any, on_tool: Any, cancelled: Any) -> Any:
        on_http({"type": "http_request", "id": "h", "url": "u", "body": "{}"})
        return {"end": {"aborted": False}, "steps": 1}


def session_worker(setup: Any, dsn: str, evaluations: Any) -> DshAgentSessionWorker:
    return DshAgentSessionWorker(
        enabled=None,
        routing=setup.services.invocations.routing,
        repository=PostgresAgentSessionRepository(dsn),
        host=TextHost(),  # type: ignore[arg-type]
        steps=lambda *_a, **_k: sse("请提供更多信息"),
        invocations=setup.services.invocations,
        dispatcher=None,  # type: ignore[arg-type]
        model=lambda _c: SessionModel("deepseek-chat", 512, "c" * 64),
        entry=lambda _c: (uuid4(), 1, "d" * 64),
        egress=lambda data, _t, _p: data,
        evaluation_link=lambda conversation: (
            evaluations.repository.conversation_link(conversation) is not None
        ),
    )


def test_migration_0091_keeps_routing_results_and_migrates_down_and_up(
    session_evidence_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    dsn = session_evidence_database
    setup = build(dsn, entry_authority)
    owner = entry_authority.assembly.source.subject
    first = setup.publications[0]
    setup.model.choices = {"我要查": (first,)}
    run = setup.services.routing_evaluations.request(
        setup.configuration_id,
        request_for(setup, [("我要查", first), ("天气", None)], "routing-under-0091"),
        subject=owner,
        trace_id=uuid4(),
    )
    worker = AgentRoutingEvaluationWorker(
        setup.services.routing_evaluations, setup.services.invocations.routing
    )
    results = worker.run(run.id)
    assert [item.verdict for item in results] == ["passed", "passed"]
    assert all(item.response_id is not None and item.tool_call_id is None for item in results)
    for name in ("runtime_test_results",):
        assert (
            rows(dsn, f"SELECT count(*) FROM platform_agent.{name} WHERE source_kind='routing'")[0][
                0
            ]
            == 0
        )  # noqa: S608
    guard = rows(
        dsn,
        "SELECT prosrc FROM pg_proc WHERE "
        "oid='platform_agent.routing_evaluation_result_guard()'::regprocedure",
    )[0][0]
    assert "routing evaluation session turn required" in guard


def test_session_turns_record_evaluation_verdicts_links_and_guard_rejections(
    session_evidence_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    dsn = session_evidence_database
    setup = build(dsn, entry_authority)
    owner = entry_authority.assembly.source.subject
    first = setup.publications[0]
    run = setup.services.routing_evaluations.request(
        setup.configuration_id,
        request_for(setup, [("天气", None), ("我要查", first)], "session-evaluation"),
        subject=owner,
        trace_id=uuid4(),
    )
    evaluations = setup.services.routing_evaluations
    sessions = session_worker(setup, dsn, evaluations)
    worker = AgentRoutingEvaluationWorker(
        evaluations, setup.services.invocations.routing, sessions=sessions
    )
    results = worker.run(run.id)
    assert [item.verdict for item in results] == ["passed", "failed"]
    assert all(item.response_id is None and item.turn_id is not None for item in results)
    assert [item.outcome for item in results] == ["no_match", "no_match"]
    assert rows(dsn, "SELECT count(*) FROM platform_agent.routing_evaluation_conversations") == [
        (2,)
    ]
    assert rows(
        dsn,
        "SELECT count(*) FROM platform_conversation.session_run_endings WHERE status='completed'",
    ) == [(2,)]
    readback = evaluations.read(run.id, subject=owner, trace_id=uuid4())
    assert [item.category for item in readback.results] == ["passed", "not_recognized"]
    conversation = rows(
        dsn, "SELECT conversation_id FROM platform_agent.routing_evaluation_conversations LIMIT 1"
    )[0][0]
    assert evaluations.repository.conversation_link(conversation) is not None
    with psycopg.connect(dsn) as connection, pytest.raises(psycopg.Error):
        connection.execute(
            "UPDATE platform_agent.routing_evaluation_conversations SET case_index=case_index"
        )
    forged = results[0].model_copy(
        update={"id": uuid4(), "case_index": 1, "conversation_id": uuid4(), "turn_id": uuid4()}
    )
    forged = forged.model_copy(
        update={"integrity_hash": snapshot_hash(forged.model_dump(mode="json"))}
    )
    with pytest.raises(psycopg.Error):
        evaluations.repository.add_result(forged)
    assert count(dsn, "platform_agent.invocations") == 0


def test_down_and_up_again_when_no_session_evidence_exists(session_evidence_database: str) -> None:
    dsn = session_evidence_database
    with psycopg.connect(dsn) as connection:
        connection.execute(DOWN91)
    assert rows(
        dsn,
        "SELECT count(*) FROM information_schema.columns WHERE table_schema='platform_agent' "
        "AND table_name='runtime_test_results' AND column_name='tool_call_id'",
    ) == [(0,)]
    with psycopg.connect(dsn) as connection:
        connection.execute(UP91)


class QueryHost:
    """Calls the Query tool when the message contains the trigger word, else answers in text."""

    def __init__(self, trigger: str = "查") -> None:
        self.trigger, self.fail = trigger, False

    def run_turn(self, start: dict[str, Any], *, on_http: Any, on_tool: Any, cancelled: Any) -> Any:
        if self.fail:
            raise RuntimeError("host failed")
        on_http({"type": "http_request", "id": "h1", "url": "u", "body": "{}"})
        if self.trigger in start["text"]:
            on_tool({"type": "tool_request", "id": "t1", "name": "query_1", "args": {}})
            on_http({"type": "http_request", "id": "h2", "url": "u", "body": "{}"})
        return {"end": {"aborted": False}, "steps": 2}


def query_session_worker(setup: Any, dsn: str, host: Any) -> DshAgentSessionWorker:
    invocations = setup.services.invocations

    class Gateway:
        def dispatch(self, invocation_id: Any) -> None:
            self._go(invocation_id)

        def _go(self, invocation_id: Any) -> None:
            stored = invocations.repository.get(invocation_id)
            invocations.execute(
                VerifiedForward(
                    invocation_ref=stored.id,
                    execution_id=stored.execution_id,
                    trace_id=stored.trace_id,
                    mode="query",
                )
            )

    answers = iter(lambda: sse_reply("查到了"), None)
    return DshAgentSessionWorker(
        enabled=None,
        routing=invocations.routing,
        repository=PostgresAgentSessionRepository(dsn),
        host=host,
        steps=lambda *_a, **_k: next(answers),
        invocations=invocations,
        dispatcher=Gateway(),  # type: ignore[arg-type]
        model=lambda _c: SessionModel("deepseek-chat", 512, "c" * 64),
        entry=lambda _c: (uuid4(), 1, "d" * 64),
        egress=lambda data, _t, _p: data,
        evaluation_link=lambda conversation: (
            setup.services.routing_evaluations.repository.conversation_link(conversation)
            is not None
        ),
    )


def sse_reply(text: str) -> bytes:
    return sse(text)


def evidence_worker(setup: Any, dsn: str, host: Any) -> tuple[AgentRuntimeTestWorker, Any]:
    sessions = query_session_worker(setup, dsn, host)
    worker = AgentRuntimeTestWorker(
        setup.services.testing,
        setup.services.invocations,
        "http://127.0.0.1:1",
        b"k" * 32,
        sessions=sessions,
    )
    return worker, sessions


def claim_for(setup: Any, owner: Any, key: str, text: str = "我要查") -> Any:
    return setup.services.testing.request(
        setup.configuration_id,
        AgentRuntimeTestRequest(
            expected_configuration_revision=setup.revision,
            channel="web",
            user_input=text,
            idempotency_key=key,
        ),
        subject=owner,
        trace_id=uuid4(),
    )


def test_session_runtime_evidence_is_a_successful_query_call_with_its_receipt(
    session_evidence_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    dsn = session_evidence_database
    setup = build(dsn, entry_authority)
    owner = entry_authority.assembly.source.subject
    worker, _sessions = evidence_worker(setup, dsn, QueryHost())
    claim = claim_for(setup, owner, "evidence-positive")
    result = worker.run(claim.id)
    assert result.response_id is None and result.tool_call_id is not None
    stored = rows(
        dsn,
        "SELECT source_kind,tool_call_id FROM platform_agent.runtime_test_results WHERE id=%s",
        result.id,
    )
    assert stored == [("agent_session", result.tool_call_id)]
    assert result.coverage.capability in claim.capabilities
    assert rows(dsn, "SELECT count(*) FROM platform_agent.runtime_test_dispatches") == [(1,)]
    assert worker.run(claim.id) == result
    assert rows(dsn, "SELECT count(*) FROM platform_agent.runtime_test_results") == [(1,)]


@pytest.mark.parametrize("case", ["no_query_call", "wrong_capability", "failed_run"])
def test_session_runtime_evidence_requires_a_successful_claimed_query_call(
    session_evidence_database: str, entry_authority: EntryAuthorityScenario, case: str
) -> None:
    dsn = session_evidence_database
    setup = build(dsn, entry_authority)
    owner = entry_authority.assembly.source.subject
    host = QueryHost(trigger="never" if case == "no_query_call" else "查")
    host.fail = case == "failed_run"
    worker, sessions = evidence_worker(setup, dsn, host)
    if case == "wrong_capability":
        original = sessions.repository.turn_evidence

        def other(turn: Any) -> Any:
            evidence = original(turn)
            for call in (evidence or {"calls": []})["calls"]:
                call["capability"] = {**call["capability"], "digest": "f" * 64}
            return evidence

        sessions.repository.turn_evidence = other
    claim = claim_for(setup, owner, "evidence-" + case.replace("_", "-"))
    with pytest.raises(AgentError):
        worker.run(claim.id)
    assert rows(dsn, "SELECT count(*) FROM platform_agent.runtime_test_results") == [(0,)]
    assert rows(dsn, "SELECT count(*) FROM platform_agent.runtime_test_dispatches") == [(0,)]


def test_runtime_test_dispatch_and_result_guards_accept_the_session_source_and_reject_forgeries(
    session_evidence_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    dsn = session_evidence_database
    setup = build(dsn, entry_authority)
    owner = entry_authority.assembly.source.subject
    worker, _sessions = evidence_worker(setup, dsn, QueryHost())
    repository = setup.services.testing.repository
    captured: dict[str, Any] = {}
    real_dispatch, real_result = repository.add_dispatch, repository.add_result
    repository.add_dispatch = lambda value: captured.setdefault("dispatch", value)  # type: ignore[method-assign]
    repository.add_result = lambda value: captured.setdefault("result", value)  # type: ignore[method-assign]
    claim = claim_for(setup, owner, "evidence-guards")
    worker.run(claim.id)
    repository.add_dispatch, repository.add_result = real_dispatch, real_result  # type: ignore[method-assign]
    dispatch, result = captured["dispatch"], captured["result"]

    def rehash(value: Any, **changes: Any) -> Any:
        changed = value.model_copy(update=changes)
        return changed.model_copy(
            update={
                "integrity_hash": snapshot_hash(
                    changed.model_dump(mode="json", exclude={"integrity_hash"})
                    | {"integrity_hash": "0" * 64}
                )
            }
        )

    for forged in (
        rehash(dispatch, invocation_hash="a" * 64),
        rehash(dispatch, trace_id=uuid4()),
    ):
        with pytest.raises(psycopg.Error):
            real_dispatch(forged)
    real_dispatch(dispatch)
    for forged in (
        rehash(result, tool_call_id=uuid4()),
        rehash(result, receipt_hash="b" * 64),
        rehash(result, execution_id=uuid4()),
        rehash(result, response_id=uuid4(), response_hash="c" * 64),
    ):
        with pytest.raises((psycopg.Error, ValueError)):
            real_result(forged)
    real_result(result)
    assert rows(dsn, "SELECT count(*) FROM platform_agent.runtime_test_results") == [(1,)]


def test_release_gate_reads_session_evaluation_results_and_blocks_a_failing_run(
    session_evidence_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    dsn = session_evidence_database
    setup = build(dsn, entry_authority)
    owner = entry_authority.assembly.source.subject
    first = setup.publications[0]
    evaluations = setup.services.routing_evaluations
    host = QueryHost()
    sessions = query_session_worker(setup, dsn, host)
    worker = AgentRoutingEvaluationWorker(
        evaluations, setup.services.invocations.routing, sessions=sessions
    )
    gate = PlatformReleaseSource(None, setup.services)  # type: ignore[arg-type]
    source = type("S", (), {"version": entry_authority.assembly.frozen})()

    passing = evaluations.request(
        setup.configuration_id,
        request_for(setup, [("我要查", first), ("天气", None)], "gate-pass"),
        subject=owner,
        trace_id=uuid4(),
    )
    results = worker.run(passing.id)
    assert [item.verdict for item in results] == ["passed", "passed"]
    assert results[0].tool_call_id is not None and results[0].response_id is None
    check = gate._routing_check(source)  # noqa: SLF001
    assert check.passed and check.source_id == passing.id

    host.trigger = "never"
    failing = evaluations.request(
        setup.configuration_id,
        request_for(setup, [("我要查", first), ("天气", None)], "gate-block"),
        subject=owner,
        trace_id=uuid4(),
    )
    assert [item.verdict for item in worker.run(failing.id)] == ["failed", "passed"]
    blocked = gate._routing_check(source)  # noqa: SLF001
    assert not blocked.passed and blocked.source_id == failing.id


@pytest.fixture
def availability_database(session_evidence_database: str) -> Iterator[str]:
    runner = AgentAvailabilityMigrationRunner(session_evidence_database)
    runner.up()
    with psycopg.connect(session_evidence_database) as connection:
        connection.execute(UP91[UP91.index("DO $upgrade$") :])
    try:
        yield session_evidence_database
    finally:
        with psycopg.connect(session_evidence_database) as connection:
            connection.execute("SET session_replication_role = replica")
            for table in (
                "runtime_availability_outbox",
                "runtime_availability_revisions",
                "runtime_availability",
            ):
                connection.execute(f"DELETE FROM platform_agent.{table}")  # noqa: S608
        runner.down()


def test_availability_gate_accepts_session_runtime_evidence_and_blocks_without_it(
    availability_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    dsn = availability_database
    setup = build(dsn, entry_authority)
    owner = entry_authority.assembly.source.subject
    worker, _sessions = evidence_worker(setup, dsn, QueryHost())
    claim = claim_for(setup, owner, "evidence-availability")
    availability = setup.services.availability
    with pytest.raises(AgentError):
        availability.deploy(
            setup.configuration_id,
            AgentRuntimeDeployRequest(
                expected_configuration_revision=setup.revision,
                expected_availability_revision=0,
                result_id=uuid4(),
            ),
            subject=owner,
            trace_id=uuid4(),
        )
    result = worker.run(claim.id)
    state = availability.deploy(
        setup.configuration_id,
        AgentRuntimeDeployRequest(
            expected_configuration_revision=setup.revision,
            expected_availability_revision=0,
            result_id=result.id,
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    assert state.enabled and state.result_id == result.id
    config = availability.administration.repository.get(setup.configuration_id)
    availability.require(config)


def test_session_loop_claims_candidate_test_turns_except_driven_conversations(
    session_evidence_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    from agent_platform_api.agent.conversation_domain import ConversationRequest
    from agent_platform_api.agent.turn_domain import MessageRequest

    dsn = session_evidence_database
    setup = build(dsn, entry_authority)
    owner = entry_authority.assembly.source.subject
    turns = setup.services.invocations.routing.turns
    repository = PostgresAgentSessionRepository(dsn)

    def conversation(key: str, text: str) -> tuple[Any, Any]:
        created = turns.conversations.create_test(
            ConversationRequest(
                configuration_id=setup.configuration_id,
                channel="web",
                title=key,
                idempotency_key=key,
            ),
            subject=owner,
            trace_id=uuid4(),
        )
        turn = turns.send(
            created.id,
            MessageRequest(
                expected_conversation_revision=created.revision,
                idempotency_key=key,
                text=text,
            ),
            subject=owner,
            trace_id=uuid4(),
        )
        return created, turn

    free_conversation, free_turn = conversation("pending-free", "你好")
    linked_conversation, linked_turn = conversation("pending-linked", "评估用例")
    run = setup.services.routing_evaluations.request(
        setup.configuration_id,
        request_for(setup, [("评估用例", setup.publications[0])], "pending-run"),
        subject=owner,
        trace_id=uuid4(),
    )
    setup.services.routing_evaluations.repository.add_conversation_link(
        run, 0, linked_conversation.id
    )
    claim = claim_for(setup, owner, "pending-evidence")
    worker, _sessions = evidence_worker(setup, dsn, QueryHost())
    with setup.services.testing.repository.transaction():
        attempt = worker._attempt(claim)  # noqa: SLF001
    assert repository.pending_turns(10) == (free_turn.id,)
    assert linked_turn.id not in repository.pending_turns(10)
    assert attempt.turn_id not in repository.pending_turns(10)
    assert repository.pending_turns(10, after=free_turn.id) == ()
    with pytest.raises(AgentError):
        repository.pending_turns(0)
    query_worker = query_session_worker(setup, dsn, TextHost())
    query_worker.run(free_turn.id)
    assert repository.pending_turns(10) == ()
    assert free_conversation.id != linked_conversation.id


def test_readback_explains_a_session_turn_without_a_query_call_and_links_the_attempt(
    session_evidence_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    from agent_platform_api.agent.runtime_test_readback import AgentRuntimeTestReadbackService

    dsn = session_evidence_database
    setup = build(dsn, entry_authority)
    owner = entry_authority.assembly.source.subject
    worker, sessions = evidence_worker(setup, dsn, QueryHost(trigger="never"))
    claim = claim_for(setup, owner, "evidence-no-call-readback")
    with pytest.raises(AgentError):
        worker.run(claim.id)
    repository = PostgresAgentSessionRepository(dsn)
    readback = AgentRuntimeTestReadbackService(
        setup.services.testing,
        setup.services.turns,
        setup.services.invocations,
        session_view=repository.view,
    ).read(claim.id, subject=owner, trace_id=uuid4())
    assert readback.result is None and readback.session is not None
    assert readback.session["reason"] == "no_query_call"
    assert readback.session["reply"] and readback.session["run_status"] == "completed"
    assert repository.is_runtime_test_conversation(readback.attempt.conversation_id)
    assert not repository.is_runtime_test_conversation(uuid4())


def test_migration_0092_widens_the_session_text_limit_and_migrates_down_and_up(
    session_evidence_database: str,
) -> None:
    definition = (
        "SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE "
        "conrelid='platform_conversation.session_messages'::regclass "
        "AND conname='session_messages_text_check'"
    )
    assert "16000" in rows(session_evidence_database, definition)[0][0]
    runner = AgentSessionMessageLengthMigrationRunner(session_evidence_database)
    assert not runner.is_applied()
    runner.up()
    assert runner.is_applied() and "65536" in rows(session_evidence_database, definition)[0][0]
    runner.down()
    assert not runner.is_applied() and "16000" in rows(session_evidence_database, definition)[0][0]
    with psycopg.connect(session_evidence_database) as connection:
        connection.execute(UP92)
    assert "65536" in rows(session_evidence_database, definition)[0][0]
    with psycopg.connect(session_evidence_database) as connection:
        connection.execute(DOWN92)


def test_migration_0093_guards_follow_up_rounds_and_migrates_down_and_up(
    session_evidence_database: str,
) -> None:
    runner = AgentRoutingFollowUpMigrationRunner(session_evidence_database)
    assert not runner.is_applied()
    runner.up()
    assert runner.is_applied()
    triggers = {
        row[0]
        for row in rows(
            session_evidence_database,
            "SELECT tgname FROM pg_trigger WHERE tgrelid="
            "'platform_agent.routing_evaluation_follow_ups'::regclass AND NOT tgisinternal",
        )
    }
    assert triggers == {
        "routing_evaluation_follow_up_source",
        "routing_evaluation_follow_up_change",
        "routing_evaluation_follow_up_truncate",
    }
    with pytest.raises(psycopg.errors.CheckViolation):
        with psycopg.connect(session_evidence_database) as connection:
            connection.execute(
                "INSERT INTO platform_agent.routing_evaluation_follow_ups "
                "(id,run_id,case_index,conversation_id,round,turn_id,kind,text,created_at,"
                "integrity_hash) VALUES (%s,%s,0,%s,1,%s,'supplement','x',now(),%s)",
                (uuid4(), uuid4(), uuid4(), uuid4(), "a" * 64),
            )
    runner.down()
    assert not runner.is_applied()
    runner.up()
    assert runner.is_applied()
    runner.down()


def test_migration_0094_adds_the_field_values_kind_and_migrates_down_and_up(
    session_evidence_database: str,
) -> None:
    AgentRoutingFollowUpMigrationRunner(session_evidence_database).up()
    runner = AgentRoutingFollowUpFieldValuesMigrationRunner(session_evidence_database)
    assert not runner.is_applied()
    runner.up()
    assert runner.is_applied()
    runner.down()
    assert not runner.is_applied()
    runner.up()
    assert runner.is_applied()
    runner.down()
    AgentRoutingFollowUpMigrationRunner(session_evidence_database).down()


def test_migration_0095_adds_the_action_choice_kind_and_migrates_down_and_up(
    session_evidence_database: str,
) -> None:
    AgentRoutingFollowUpMigrationRunner(session_evidence_database).up()
    AgentRoutingFollowUpFieldValuesMigrationRunner(session_evidence_database).up()
    runner = AgentRoutingFollowUpActionChoiceMigrationRunner(session_evidence_database)
    assert not runner.is_applied()
    runner.up()
    assert runner.is_applied()
    runner.down()
    assert not runner.is_applied()
    runner.up()
    assert runner.is_applied()
    runner.down()
    AgentRoutingFollowUpFieldValuesMigrationRunner(session_evidence_database).down()
    AgentRoutingFollowUpMigrationRunner(session_evidence_database).down()
