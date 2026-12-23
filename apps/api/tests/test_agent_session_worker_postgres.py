"""Real-rows DshAgentSessionWorker run (fake HTTP step transport, fake Gateway delivery)."""

import re
from collections.abc import Iterator
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest
from psycopg.types.json import Jsonb
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_agent_assembly_integrity import assembled_agent as assembled_agent
from test_agent_entry_authority import EntryAuthorityScenario
from test_agent_entry_authority import entry_authority as entry_authority
from test_agent_entry_configuration import entry_database as entry_database
from test_agent_invocations import agent_invocation_database as agent_invocation_database
from test_agent_router import SelectPresentedIntent
from test_agent_router_security import make_router_scenario
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_conversation_routing import routing_database as routing_database
from test_conversation_service import conversation_database as conversation_database
from test_conversation_turns import turn_database as turn_database
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.agent_session_worker import DshAgentSessionWorker, SessionModel
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.gateway_authentication import VerifiedForward
from agent_platform_api.agent.invocations import AgentInvocationService
from agent_platform_api.agent.my_tasks import MyTaskList
from agent_platform_api.agent.router import AgentRouter
from agent_platform_api.agent.routing import ConversationRouting
from agent_platform_api.agent.turn import ConversationTurns
from agent_platform_api.agent.turn_domain import MessageRequest
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.persistence.agent_invocation_repository import (
    PostgresAgentInvocationRepository,
)
from agent_platform_api.persistence.agent_session_repository import PostgresAgentSessionRepository
from agent_platform_api.persistence.migrations import MIGRATION_ROOT
from agent_platform_api.persistence.routing_repository import PostgresRoutingRepository
from agent_platform_api.persistence.turn_repository import PostgresTurnRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]

UP = (MIGRATION_ROOT / "0089_agent_session_runs.up.sql").read_text(encoding="utf-8")
DOWN = (MIGRATION_ROOT / "0089_agent_session_runs.down.sql").read_text(encoding="utf-8")
TABLES_UP = UP[: UP.index("DO $upgrade$")]
TABLES_DOWN = DOWN[
    DOWN.index(
        "ALTER TABLE platform_agent.invocations DROP CONSTRAINT IF EXISTS invocations_check"
    ) :
]


ROW1 = re.search(
    r"\(1, 'platform_agent.invocation_source_guard\(\)',\n\$b1\$(.*?)\$b1\$,\n\$a1\$(.*?)\$a1\$\)",
    UP,
    re.S,
)
assert ROW1 is not None


def install_session_branch(connection: psycopg.Connection[Any]) -> None:
    row = connection.execute(
        "SELECT pg_get_functiondef('platform_agent.invocation_source_guard()'::regprocedure)"
    ).fetchone()
    assert row is not None and row[0].count(ROW1.group(1)) == 1
    connection.execute(row[0].replace(ROW1.group(1), ROW1.group(2)))


PURGE = (
    "platform_agent.invocation_outbox",
    "platform_agent.query_receipts",
    "platform_agent.invocations",
    "platform_conversation.session_tool_results",
    "platform_conversation.session_tool_calls",
    "platform_conversation.session_messages",
    "platform_conversation.session_steps",
    "platform_conversation.session_run_endings",
    "platform_conversation.session_runs",
)


def purge(connection: psycopg.Connection[Any]) -> None:
    """Disposable test database only: rows are insert-only, so triggers are paused."""
    for table in PURGE:
        connection.execute(f"ALTER TABLE {table} DISABLE TRIGGER USER")  # noqa: S608
        connection.execute(f"DELETE FROM {table}")  # noqa: S608
        connection.execute(f"ALTER TABLE {table} ENABLE TRIGGER USER")  # noqa: S608


@pytest.fixture
def session_invocation_database(agent_invocation_database: str) -> Iterator[str]:
    with psycopg.connect(agent_invocation_database) as connection:
        connection.execute(TABLES_UP)
        install_session_branch(connection)
    try:
        yield agent_invocation_database
    finally:
        with psycopg.connect(agent_invocation_database) as connection:
            row = connection.execute(
                "SELECT pg_get_functiondef("
                "'platform_agent.invocation_source_guard()'::regprocedure)"
            ).fetchone()
            assert row is not None
            connection.execute(row[0].replace(ROW1.group(2), ROW1.group(1)))
            purge(connection)
            connection.execute(TABLES_DOWN)


def rows(dsn: str, sql: str, *args: Any) -> list[tuple[Any, ...]]:
    with psycopg.connect(dsn) as connection:
        return connection.execute(sql, args).fetchall()


def sse(*events: dict[str, Any]) -> bytes:
    import json

    return (
        "".join("data: " + json.dumps(e, ensure_ascii=False) + "\n\n" for e in events)
        + "data: [DONE]\n\n"
    ).encode()


def reply(text: str) -> bytes:
    return sse(
        {"choices": [{"delta": {"content": text}}]},
        {"choices": [], "usage": {"prompt_tokens": 5, "completion_tokens": 2}},
    )


class Host:
    def run_turn(self, start: dict[str, Any], *, on_http: Any, on_tool: Any, cancelled: Any) -> Any:
        self.tools = start["tools"]
        on_http({"type": "http_request", "id": "h1", "url": "u", "body": "{}"})
        self.result = on_tool({"type": "tool_request", "id": "t1", "name": "query_1", "args": {}})
        on_http({"type": "http_request", "id": "h2", "url": "u", "body": "{}"})
        return {"end": {"aborted": False}, "steps": 2}


def build(dsn: str, entry_authority: EntryAuthorityScenario) -> tuple[Any, Any, Any, Any, Any]:
    scenario = make_router_scenario(dsn, entry_authority, entry_authority.assembly.frozen)
    source = scenario.authority.assembly.source
    turns = ConversationTurns(PostgresTurnRepository(dsn), scenario.conversations)
    turn = turns.send(
        scenario.conversation.id,
        MessageRequest(
            expected_conversation_revision=1, idempotency_key="s-in", text="Find current work"
        ),
        subject=source.other,
        trace_id=uuid4(),
    )
    routing = ConversationRouting(
        PostgresRoutingRepository(dsn),
        turns,
        AgentRouter(scenario.conversations, scenario.queries, SelectPresentedIntent()),
        model_evidence="test_adapter",
    )
    original = routing.router.prepare

    def prepare(*args: Any, **kwargs: Any) -> Any:
        context = original(*args, **kwargs)
        layers = list(context.layers)
        layers[1] = layers[1].model_copy(
            update={"model_policy": ResourceReference(resource_id=uuid4(), version="1")}
        )
        return context.model_copy(update={"layers": tuple(layers)})

    routing.router.prepare = prepare  # type: ignore[method-assign]
    invocations = AgentInvocationService(
        PostgresAgentInvocationRepository(dsn), routing, scenario.queries
    )
    return scenario, turn, routing, invocations, source


def test_worker_drives_a_real_turn_through_session_rows_invocation_receipt_and_completion(
    session_invocation_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    dsn = session_invocation_database
    scenario, turn, routing, invocations, source = build(dsn, entry_authority)
    repository = PostgresAgentSessionRepository(dsn)
    delivered: list[Any] = []

    class Gateway:
        def dispatch(self, invocation_id: Any) -> None:
            stored = invocations.repository.get(invocation_id)
            delivered.append(
                invocations.execute(
                    VerifiedForward(
                        invocation_ref=stored.id,
                        execution_id=stored.execution_id,
                        trace_id=stored.trace_id,
                        mode="query",
                    )
                )
            )

    answers = iter([reply("我来查一下"), reply("查到了")])
    host = Host()
    worker = DshAgentSessionWorker(
        enabled=frozenset({scenario.conversation.id}),
        routing=routing,
        repository=repository,
        host=host,  # type: ignore[arg-type]
        steps=lambda *_a, **_k: next(answers),
        invocations=invocations,
        dispatcher=Gateway(),
        model=lambda _c: SessionModel("deepseek-chat", 512, "c" * 64),
        entry=lambda _c: (uuid4(), 1, "d" * 64),
    )
    worker.run(turn.id)

    assert host.tools[0]["name"] == "query_1" and "error" not in host.result
    assert rows(dsn, "SELECT status FROM platform_conversation.turns WHERE id=%s", turn.id) == [
        ("completed",)
    ]
    run = rows(dsn, "SELECT id FROM platform_conversation.session_runs WHERE turn_id=%s", turn.id)
    assert len(run) == 1
    run_id = run[0][0]
    assert rows(
        dsn,
        "SELECT step_index FROM platform_conversation.session_steps WHERE run_id=%s ORDER BY 1",
        run_id,
    ) == [(1,), (2,)]
    ordered = rows(
        dsn,
        "SELECT seq,'m' FROM platform_conversation.session_messages WHERE run_id=%s UNION ALL "
        "SELECT seq,'c' FROM platform_conversation.session_tool_calls WHERE run_id=%s ORDER BY 1",
        run_id,
        run_id,
    )
    assert ordered == [(1, "m"), (2, "c"), (3, "m")]
    call = rows(
        dsn, "SELECT id,kind FROM platform_conversation.session_tool_calls WHERE run_id=%s", run_id
    )[0]
    assert call[1] == "Query"
    result = rows(
        dsn,
        "SELECT status,invocation_id FROM platform_conversation.session_tool_results "
        "WHERE tool_call_id=%s",
        call[0],
    )
    assert result[0][0] == "ok" and result[0][1] is not None
    invocation = rows(
        dsn,
        "SELECT source_kind,tool_call_id,response_id FROM platform_agent.invocations WHERE id=%s",
        result[0][1],
    )
    assert invocation == [("agent_session", call[0], None)]
    assert len(delivered) == 1 and rows(
        dsn,
        "SELECT count(*) FROM platform_agent.query_receipts WHERE invocation_id=%s",
        result[0][1],
    ) == [(1,)]
    stored = rows(
        dsn,
        "SELECT payload->'offered_publication_ids',payload->'offered_data_qa_model_ids' "
        "FROM platform_conversation.session_runs WHERE id=%s",
        run_id,
    )[0]
    assert len(stored[0]) == 1 and stored[1] == []
    from agent_platform_api.persistence.agent_routing_evaluation_repository import (
        PostgresAgentRoutingEvaluationRepository,
    )

    offers = PostgresAgentRoutingEvaluationRepository(dsn).session_offers([turn.id, uuid4()])
    assert offers == {turn.id: frozenset({UUID(stored[0][0])})}
    assert rows(
        dsn, "SELECT status FROM platform_conversation.session_run_endings WHERE run_id=%s", run_id
    ) == [("completed",)]
    replay = repository.history(scenario.conversation.id, turn.created_at.replace(year=2100))
    assert [e["kind"] for e in replay] == [
        "user",
        "assistant",
        "tool_call",
        "tool_result",
        "assistant",
    ]

    with psycopg.connect(dsn) as connection, pytest.raises(psycopg.Error):
        connection.execute(
            "UPDATE platform_conversation.session_runs SET integrity_hash=integrity_hash "
            "WHERE id=%s",
            (run_id,),
        )
    with psycopg.connect(dsn) as connection, pytest.raises(psycopg.Error):
        connection.execute(
            "INSERT INTO platform_conversation.session_messages (id,run_id,step_index,seq,text,"
            "text_trust,created_at,integrity_hash) VALUES (%s,%s,2,99,'x','untrusted',now(),%s)",
            (uuid4(), run_id, "a" * 64),
        )
    with psycopg.connect(dsn) as connection, pytest.raises(psycopg.Error):
        connection.execute(
            "UPDATE platform_agent.invocations SET tool_call_id=NULL WHERE id=%s", (result[0][1],)
        )
    assert Jsonb and AgentError


def test_list_my_tasks_reads_the_persons_own_work_and_records_counts_only(
    session_invocation_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    dsn = session_invocation_database
    scenario, turn, routing, invocations, _source = build(dsn, entry_authority)
    migrations = MIGRATION_ROOT
    with psycopg.connect(dsn) as connection:
        connection.execute((migrations / "0097_agent_session_attachment_calls.up.sql").read_text())
        connection.execute((migrations / "0176_session_list_my_tasks_calls.up.sql").read_text())

    class TasksHost(Host):
        def run_turn(self, start: Any, *, on_http: Any, on_tool: Any, cancelled: Any) -> Any:
            self.start = start
            on_http({"type": "http_request", "id": "h1", "url": "u", "body": "{}"})
            self.result = on_tool(
                {"type": "tool_request", "id": "t1", "name": "list_my_tasks", "args": {}}
            )
            on_http({"type": "http_request", "id": "h2", "url": "u", "body": "{}"})
            return {"end": {"aborted": False}, "steps": 2}

    answers = iter([reply("我来看一下"), reply("好")])
    host = TasksHost()
    DshAgentSessionWorker(
        enabled=frozenset({scenario.conversation.id}),
        routing=routing,
        repository=PostgresAgentSessionRepository(dsn),
        host=host,  # type: ignore[arg-type]
        steps=lambda *_a, **_k: next(answers),
        invocations=invocations,
        dispatcher=None,  # type: ignore[arg-type]
        model=lambda _c: SessionModel("deepseek-chat", 512, "c" * 64),
        entry=lambda _c: (uuid4(), 1, "d" * 64),
        my_tasks=MyTaskList(scenario.queries.queries),
    ).run(turn.id)

    assert [t["name"] for t in host.start["tools"]][-1] == "list_my_tasks"
    listed = host.result["result"]
    assert listed["待办总数"] == len(listed["待办"])
    stored = rows(
        dsn,
        "SELECT tool_name,status,result FROM platform_conversation.session_attachment_calls "
        "WHERE turn_id=%s",
        turn.id,
    )
    assert [r[:2] for r in stored] == [("list_my_tasks", "ok")]
    assert set(stored[0][2]) == {"待办总数", "task_ids"}
    assert stored[0][2]["待办总数"] == listed["待办总数"]
    with psycopg.connect(dsn) as connection:
        connection.execute("SET session_replication_role = replica")  # rows are insert-only
        connection.execute("DELETE FROM platform_conversation.session_attachment_calls")
        connection.execute((migrations / "0097_agent_session_attachment_calls.down.sql").read_text())
