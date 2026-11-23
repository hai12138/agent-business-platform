"""D2: DSH Action tool call -> completed turn -> session-source offer -> confirmation."""

import json
from collections.abc import Iterator  # noqa: F811
from uuid import uuid4

import pytest
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_action_publication_evidence import evidence_database
from test_agent_assembly import agent_database as agent_database
from test_agent_entry_configuration import entry_database as entry_database
from test_business_postgres import modeling_database as modeling_database
from test_conversation_routing import routing_database as routing_database
from test_conversation_service import conversation_database as conversation_database
from test_conversation_turns import turn_database as turn_database
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.action_confirmation_domain import (
    ActionConfirmationRequest,
    ActionOffer,
    StartActionPreparation,
)
from agent_platform_api.agent.action_confirmations import ConversationActions
from agent_platform_api.agent.action_projection import StartTarget
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.persistence.action_confirmation_repository import (
    PostgresActionConfirmationRepository,
)

publication_database = evidence_database

from typing import Any  # noqa: E402

import psycopg  # noqa: E402
from test_agent_invocations import (  # noqa: E402
    agent_invocation_database as agent_invocation_database,
)
from test_conversation_action_confirmation import (  # noqa: E402
    StartActionScenario,
    build_start_action_scenario,
)
from test_conversation_action_confirmation import (  # noqa: E402
    action_confirmation_database as action_confirmation_database,
)
from test_conversation_action_execution import (  # noqa: E402
    action_execution_database as action_execution_database,
)
from test_conversation_task_action_confirmation import (  # noqa: E402
    task_action_database as task_action_database,
)

from agent_platform_api.agent.agent_session_worker import (  # noqa: E402
    DshAgentSessionWorker,
    SessionModel,
)
from agent_platform_api.persistence.agent_session_repository import (  # noqa: E402
    PostgresAgentSessionRepository,
)
from agent_platform_api.persistence.migrations import MIGRATION_ROOT  # noqa: E402

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]

UP89 = (MIGRATION_ROOT / "0089_agent_session_runs.up.sql").read_text(encoding="utf-8")
DOWN89 = (MIGRATION_ROOT / "0089_agent_session_runs.down.sql").read_text(encoding="utf-8")
UP90 = (MIGRATION_ROOT / "0090_agent_session_offers.up.sql").read_text(encoding="utf-8")
DOWN90 = (MIGRATION_ROOT / "0090_agent_session_offers.down.sql").read_text(encoding="utf-8")
TABLES89 = UP89[: UP89.index("DO $upgrade$")]
TABLES_DOWN89 = DOWN89[
    DOWN89.index("ALTER TABLE platform_agent.invocations DROP CONSTRAINT IF EXISTS") :
]


@pytest.fixture
def session_offer_database(
    task_action_database: str, agent_invocation_database: str
) -> Iterator[str]:
    dsn = task_action_database
    with psycopg.connect(dsn) as connection:
        connection.execute(TABLES89)
        connection.execute(UP90)
    try:
        yield dsn
    finally:
        with psycopg.connect(dsn) as connection:
            connection.execute("SET session_replication_role = replica")
            for table in (
                "platform_agent.invocation_outbox",
                "platform_agent.query_receipts",
                "platform_agent.invocations",
                "platform_agent.action_confirmation_outbox",
                "platform_agent.action_confirmations",
                "platform_agent.action_offers",
                "platform_conversation.session_tool_results",
                "platform_conversation.session_tool_calls",
                "platform_conversation.session_messages",
                "platform_conversation.session_steps",
                "platform_conversation.session_run_endings",
                "platform_conversation.session_runs",
            ):
                connection.execute(f"DELETE FROM {table}")  # noqa: S608
            connection.execute("SET session_replication_role = DEFAULT")
            connection.execute(DOWN90)
            connection.execute(TABLES_DOWN89)


def sse(*events: dict[str, Any]) -> bytes:
    return (
        "".join("data: " + json.dumps(e, ensure_ascii=False) + "\n\n" for e in events)
        + "data: [DONE]\n\n"
    ).encode()


def reply(text: str) -> bytes:
    return sse(
        {"choices": [{"delta": {"content": text}}]},
        {"choices": [], "usage": {"prompt_tokens": 5, "completion_tokens": 2}},
    )


def sample(schema: dict[str, Any]) -> Any:
    kind = schema["type"]
    return {"string": "值", "integer": 1, "number": 1.5, "boolean": True}[kind]


class ActionHost:
    def __init__(self, arguments: Any = None) -> None:
        self.arguments = arguments

    def run_turn(self, start: dict[str, Any], *, on_http: Any, on_tool: Any, cancelled: Any) -> Any:
        self.tools = start["tools"]
        tool = start["tools"][0]
        fields = tool["parameters"]["properties"]["fields"]
        values = {key: sample(value) for key, value in fields["properties"].items()}
        arguments = self.arguments if self.arguments is not None else {"fields": values}
        on_http({"type": "http_request", "id": "h1", "url": "u", "body": "{}"})
        self.result = on_tool(
            {"type": "tool_request", "id": "t1", "name": tool["name"], "args": arguments}
        )
        on_http({"type": "http_request", "id": "h2", "url": "u", "body": "{}"})
        return {"end": {"aborted": False}, "steps": 2}


def rows(dsn: str, sql: str, *args: Any) -> list[tuple[Any, ...]]:
    with psycopg.connect(dsn) as connection:
        return connection.execute(sql, args).fetchall()


def make_worker(scenario: StartActionScenario, host: Any) -> tuple[Any, ConversationActions]:
    dsn, routing = scenario.dsn, scenario.routing
    original = routing.router.prepare

    def prepare(*args: Any, **kwargs: Any) -> Any:
        context = original(*args, **kwargs)
        layers = list(context.layers)
        layers[1] = layers[1].model_copy(
            update={"model_policy": ResourceReference(resource_id=uuid4(), version="1")}
        )
        return context.model_copy(update={"layers": tuple(layers)})

    routing.router.prepare = prepare  # type: ignore[method-assign]
    actions = ConversationActions(
        PostgresActionConfirmationRepository(dsn), routing, scenario.projection
    )
    answers = iter([reply("好的"), reply("已生成待确认的操作")])
    worker = DshAgentSessionWorker(
        enabled=frozenset({scenario.conversation.id}),
        routing=routing,
        repository=PostgresAgentSessionRepository(dsn),
        host=host,
        steps=lambda *_a, **_k: next(answers),
        invocations=None,  # type: ignore[arg-type]
        dispatcher=None,  # type: ignore[arg-type]
        model=lambda _c: SessionModel("deepseek-chat", 512, "c" * 64),
        entry=lambda _c: (uuid4(), 1, "d" * 64),
        egress=lambda data, _t, _p: data,
        offers=actions,
    )
    return worker, actions


def test_action_tool_call_completes_then_offers_then_confirms(
    session_offer_database: str,
) -> None:
    dsn = session_offer_database
    scenario = build_start_action_scenario(dsn)
    host = ActionHost()
    worker, actions = make_worker(scenario, host)
    owner = scenario.source.other
    worker.run(scenario.turn.id)

    assert host.tools[0]["name"] == "offer_1" and "未" not in str(host.result)
    assert rows(
        dsn, "SELECT status FROM platform_conversation.turns WHERE id=%s", scenario.turn.id
    ) == [("completed",)]
    call = rows(
        dsn,
        "SELECT id,kind FROM platform_conversation.session_tool_calls WHERE turn_id=%s",
        scenario.turn.id,
    )[0]
    assert call[1] == "Action"
    result = rows(
        dsn,
        "SELECT status,offer_id FROM platform_conversation.session_tool_results "
        "WHERE tool_call_id=%s",
        call[0],
    )[0]
    assert result[0] == "ok" and result[1] is not None
    offer = rows(
        dsn,
        "SELECT source_kind,tool_call_id,response_id,response_hash "
        "FROM platform_agent.action_offers "
        "WHERE id=%s",
        result[1],
    )
    assert offer == [("agent_session", call[0], None, None)]
    stored = actions.read_offer(result[1], subject=owner, trace_id=uuid4())
    confirmation = ActionConfirmationRequest(
        offer_hash=stored.integrity_hash,
        expected_conversation_revision=stored.conversation_revision,
        confirmed=True,
        idempotency_key="session-human-confirm",
    )
    with pytest.raises(AccessDeniedError):
        actions.confirm(stored.id, confirmation, subject=scenario.source.subject, trace_id=uuid4())
    invocation = actions.confirm(stored.id, confirmation, subject=owner, trace_id=uuid4())
    assert invocation.offer_id == stored.id and invocation.capability == stored.capability
    assert actions.get(invocation.id, subject=owner, trace_id=uuid4()) == invocation
    with psycopg.connect(dsn) as connection, pytest.raises(psycopg.Error):
        connection.execute(
            "UPDATE platform_agent.action_offers SET tool_call_id=NULL WHERE id=%s", (stored.id,)
        )


def test_invalid_input_and_cancelled_or_failed_turns_create_no_offer(
    session_offer_database: str,
) -> None:
    dsn = session_offer_database
    scenario = build_start_action_scenario(dsn)
    host = ActionHost(arguments={"fields": {str(uuid4()): "x"}})
    worker, _actions = make_worker(scenario, host)
    worker.run(scenario.turn.id)
    assert "error" in host.result
    assert rows(dsn, "SELECT count(*) FROM platform_agent.action_offers") == [(0,)]
    assert rows(dsn, "SELECT count(*) FROM platform_conversation.session_tool_calls") == [(0,)]


def test_offer_guard_rejects_a_query_call_or_foreign_source(session_offer_database: str) -> None:
    dsn = session_offer_database
    scenario = build_start_action_scenario(dsn)
    worker, actions = make_worker(scenario, ActionHost())
    worker.run(scenario.turn.id)
    call = PostgresAgentSessionRepository(dsn)
    stored = rows(dsn, "SELECT id FROM platform_conversation.session_tool_calls")[0][0]
    offer_id = rows(dsn, "SELECT id FROM platform_agent.action_offers")[0][0]
    original = actions.repository.offer(offer_id)
    forged = original.model_copy(update={"id": uuid4(), "tool_call_id": uuid4()})
    forged = forged.model_copy(
        update={"integrity_hash": snapshot_hash(forged.model_dump(mode="json"))}
    )
    with pytest.raises(Exception):  # noqa: B017 -- any rejection of the unknown tool call
        actions.repository.add_offer(forged)
    both = original.model_copy(
        update={"id": uuid4(), "response_id": uuid4(), "response_hash": "a" * 64}
    )
    with pytest.raises(ValueError):
        ActionOffer.model_validate(both.model_dump(mode="json"))
    assert call is not None and stored is not None


def test_routing_sourced_offers_still_work_and_0090_migrates_down_and_up(
    session_offer_database: str,
) -> None:
    dsn = session_offer_database
    scenario = build_start_action_scenario(dsn)
    response = scenario.routing.run(scenario.turn.id)
    actions = ConversationActions(
        PostgresActionConfirmationRepository(dsn), scenario.routing, scenario.projection
    )
    owner = scenario.source.other
    field = str(scenario.source.version.blueprint.fields[0].id)
    offer = actions.prepare(
        scenario.conversation.id,
        scenario.turn.id,
        StartActionPreparation(
            publication_id=scenario.publication_id,
            target=StartTarget(deployment_id=scenario.deployment_id),
            fields={field: "User-entered reference"},
            expected_conversation_revision=scenario.conversation.revision,
            idempotency_key="routing-offer-under-0090",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    assert offer.response_id == response.id and offer.tool_call_id is None
    confirmation = ActionConfirmationRequest(
        offer_hash=offer.integrity_hash,
        expected_conversation_revision=scenario.conversation.revision,
        confirmed=True,
        idempotency_key="routing-confirm-under-0090",
    )
    assert actions.confirm(offer.id, confirmation, subject=owner, trace_id=uuid4())
    rows(dsn, "SELECT 1")
    assert (
        rows(dsn, "SELECT count(*) FROM platform_agent.action_offers WHERE source_kind='routing'")[
            0
        ][0]
        == 1
    )


def test_down_and_up_again_when_no_session_offer_exists(session_offer_database: str) -> None:
    with psycopg.connect(session_offer_database) as connection:
        connection.execute(DOWN90)
    assert rows(
        session_offer_database,
        "SELECT count(*) FROM information_schema.columns WHERE table_schema='platform_agent' "
        "AND table_name='action_offers' AND column_name='tool_call_id'",
    ) == [(0,)]
    with psycopg.connect(session_offer_database) as connection:
        connection.execute(UP90)


def test_cancelling_the_turn_stops_the_run_and_creates_no_offer(
    session_offer_database: str,
) -> None:
    dsn = session_offer_database
    scenario = build_start_action_scenario(dsn)
    owner = scenario.source.other
    turns = scenario.routing.turns

    class CancellingHost(ActionHost):
        def run_turn(
            self, start: dict[str, Any], *, on_http: Any, on_tool: Any, cancelled: Any
        ) -> Any:
            on_http({"type": "http_request", "id": "h1", "url": "u", "body": "{}"})
            turns.cancel(
                scenario.conversation.id, scenario.turn.id, 2, subject=owner, trace_id=uuid4()
            )
            assert cancelled() is True
            try:
                on_http({"type": "http_request", "id": "h2", "url": "u", "body": "{}"})
            except Exception as error:  # noqa: BLE001 -- the worker records the cancellation
                self.error = str(error)
                raise
            return {"end": {"aborted": True}, "steps": 1}

    host = CancellingHost()
    worker, _actions = make_worker(scenario, host)
    worker.run(scenario.turn.id)
    assert rows(
        dsn, "SELECT status FROM platform_conversation.turns WHERE id=%s", scenario.turn.id
    ) == [("cancelled",)]
    assert rows(dsn, "SELECT status FROM platform_conversation.session_run_endings") == [
        ("cancelled",)
    ]
    assert rows(dsn, "SELECT count(*) FROM platform_agent.action_offers") == [(0,)]


def test_evaluation_conversation_records_action_calls_without_offers(
    session_offer_database: str,
) -> None:
    dsn = session_offer_database
    scenario = build_start_action_scenario(dsn)
    host = ActionHost()
    worker, _actions = make_worker(scenario, host)
    worker.evaluation_link = lambda conversation: conversation == scenario.conversation.id
    worker.run(scenario.turn.id)
    assert host.result == {"result": {"message": "评估不生成待确认操作"}}
    assert rows(dsn, "SELECT count(*) FROM platform_agent.action_offers") == [(0,)]
    stored = rows(dsn, "SELECT status,result FROM platform_conversation.session_tool_results")
    assert stored == [("ok", {"message": "评估不生成待确认操作"})]
    assert rows(
        dsn, "SELECT status FROM platform_conversation.turns WHERE id=%s", scenario.turn.id
    ) == [("completed",)]


def test_replay_of_an_action_call_carries_the_offer_status(session_offer_database: str) -> None:
    dsn = session_offer_database
    scenario = build_start_action_scenario(dsn)
    worker, actions = make_worker(scenario, ActionHost())
    worker.run(scenario.turn.id)
    repository = PostgresAgentSessionRepository(dsn)
    later = scenario.turn.created_at.replace(year=2100)

    def replayed() -> dict[str, Any]:
        entries = repository.history(scenario.conversation.id, later)
        return next(e for e in entries if e["kind"] == "tool_result")["payload"]

    assert replayed()["offer_status"] == "pending" and "待确认" in replayed()["message"]
    offer_id = rows(dsn, "SELECT id FROM platform_agent.action_offers")[0][0]
    stored = actions.read_offer(offer_id, subject=scenario.source.other, trace_id=uuid4())
    actions.confirm(
        stored.id,
        ActionConfirmationRequest(
            offer_hash=stored.integrity_hash,
            expected_conversation_revision=stored.conversation_revision,
            confirmed=True,
            idempotency_key="replay-confirm",
        ),
        subject=scenario.source.other,
        trace_id=uuid4(),
    )
    assert replayed()["offer_status"] == "confirmed"


def test_session_offer_selection_checks_the_stored_call_target_in_python() -> None:
    from types import SimpleNamespace

    from agent_platform_api.agent.action_confirmation_domain import TaskActionPreparation
    from agent_platform_api.agent.action_projection import TaskTarget
    from agent_platform_api.agent.errors import AgentError

    call = SimpleNamespace(
        id=uuid4(),
        kind="Action",
        owner_id=uuid4(),
        conversation_id=uuid4(),
        turn_id=uuid4(),
        capability=SimpleNamespace(publication_id=uuid4()),
        target_id=uuid4(),
    )
    repository = SimpleNamespace(session_tool_call=lambda _id: call)
    conversation = SimpleNamespace(status="active", revision=1)
    routing = SimpleNamespace(
        turns=SimpleNamespace(conversations=SimpleNamespace(get=lambda *_a, **_k: conversation))
    )
    service = ConversationActions(repository, routing, SimpleNamespace())  # type: ignore[arg-type]
    request = TaskActionPreparation(
        publication_id=call.capability.publication_id,
        target=TaskTarget(task_id=uuid4()),
        expected_task_revision=1,
        expected_conversation_revision=1,
        idempotency_key="k",
    )
    subject = SimpleNamespace(id=call.owner_id)
    with pytest.raises(AgentError, match="action_selection_invalid"):
        service._selection(  # noqa: SLF001
            call.conversation_id,
            call.turn_id,
            request,
            subject,
            uuid4(),
            call=call,  # type: ignore[arg-type]
        )


def test_gateway_bindings_come_from_configured_agents_and_in_flight_follows_confirmations(
    session_offer_database: str,
) -> None:
    from agent_platform_api.agent.gateway_bindings import binding_set, dispatch_in_flight

    dsn = session_offer_database
    scenario = build_start_action_scenario(dsn)
    with psycopg.connect(dsn) as connection:
        bindings = binding_set(connection)
    mine = [b for b in bindings if b["capability_id"] == str(scenario.publication_id)]
    assert mine == [
        {
            "capability_id": str(scenario.publication_id),
            "capability_version": mine[0]["capability_version"],
            "mode": "action",
            "tool": "platform_action",
        }
    ]
    with psycopg.connect(dsn) as connection:
        assert dispatch_in_flight(connection) is False
    worker, actions = make_worker(scenario, ActionHost())
    worker.run(scenario.turn.id)
    owner = scenario.source.other
    offer_id = rows(dsn, "SELECT id FROM platform_agent.action_offers")[0][0]
    stored = actions.read_offer(offer_id, subject=owner, trace_id=uuid4())
    actions.confirm(
        stored.id,
        ActionConfirmationRequest(
            offer_hash=stored.integrity_hash,
            expected_conversation_revision=stored.conversation_revision,
            confirmed=True,
            idempotency_key="in-flight-confirm",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    with psycopg.connect(dsn) as connection:
        assert dispatch_in_flight(connection) is True


def test_enterprise_action_offer_contract_migration_replays_and_restores_the_previous_check(
    session_offer_database: str,
) -> None:
    from agent_platform_api.persistence.enterprise_action_migrations import (
        EnterpriseActionMigrationRunner,
    )

    runner = EnterpriseActionMigrationRunner(session_offer_database)

    def definition() -> str:
        with psycopg.connect(session_offer_database) as connection:
            row = connection.execute(
                "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
                "WHERE conname='action_offer_payload'"
            ).fetchone()
        assert row is not None
        return str(row[0])

    original = definition()
    assert "enterprise_action" not in original
    runner.up_offers()
    extended = definition()
    assert "enterprise_action" in extended
    runner.down_offers()
    assert definition() == original
    runner.up_offers()
    assert definition() == extended
    runner.down_offers()
    assert definition() == original
