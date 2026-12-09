# ruff: noqa: E501, F811
"""Routing cases for 问数 capabilities: targets, generation, outcome mapping, ledger marker, 0134."""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import psycopg
import pytest
from psycopg.types.json import Jsonb
from pydantic import ValidationError
from test_datasets import stack  # noqa: F401

from agent_platform_api.agent.routing_case_domain import (
    AgentRoutingCaseGeneration,
    GeneratedPositive,
    RoutingCaseOutput,
    RoutingCaseOutputPositive,
    check_generated,
)
from agent_platform_api.agent.routing_evaluation_domain import (
    AgentRoutingEvaluationCase,
    AgentRoutingEvaluationResult,
    AgentRoutingEvaluationRun,
    result_category,
    routing_gate,
    routing_verdict,
    summarize,
)
from agent_platform_api.agent.routing_evaluation_worker import AgentRoutingEvaluationWorker
from agent_platform_api.dataqa.routing_targets import RoutingTargets

ROOT = Path(__file__).resolve().parents[3]
A, B = uuid.UUID(int=1), uuid.UUID(int=2)
M1, M2 = (
    uuid.UUID("a1b2c3d4-0000-4000-8000-00000000000b"),
    uuid.UUID("e5f60718-0000-4000-8000-00000000000c"),
)  # tool names use the first 8 hex digits
EVIDENCE = {
    "policy": {"resource_id": str(uuid.uuid4()), "version": "1"},
    "adapter_id": "t",
    "adapter_version": "1",
}


# -- targets and verdicts -----------------------------------------------------------------------
def test_a_case_has_one_target_and_a_run_needs_some_target() -> None:
    assert AgentRoutingEvaluationCase(
        utterance="各区域合计", expected_data_qa_model_id=M1
    ).model_dump(mode="json") == {
        "utterance": "各区域合计",
        "expected_publication_id": None,
        "expected_data_qa_model_id": str(M1),
    }
    assert "expected_data_qa_model_id" not in AgentRoutingEvaluationCase(
        utterance="查进度", expected_publication_id=A
    ).model_dump(mode="json")  # old payloads are unchanged
    assert "source" not in AgentRoutingEvaluationCase(utterance="查进度").model_dump(mode="json")
    assert (
        AgentRoutingEvaluationCase(
            utterance="x1", expected_data_qa_model_id=M1, source="published_example"
        ).model_dump(mode="json")["source"]
        == "published_example"
    )
    with pytest.raises(ValidationError, match="routing_case_single_target"):
        AgentRoutingEvaluationCase(
            utterance="两个目标", expected_publication_id=A, expected_data_qa_model_id=M1
        )
    base: dict[str, Any] = {
        "id": uuid.uuid4(), "configuration_id": uuid.uuid4(), "configuration_revision": 1, "configuration_digest": "a" * 64, "agent_id": uuid.uuid4(),
        "agent_version_id": uuid.uuid4(), "agent_hash": "b" * 64, "capabilities": (), "model_evidence": EVIDENCE, "model_evidence_hash": "c" * 64, "channel": "web",
        "cases": ({"utterance": "x1", "expected_data_qa_model_id": M1},), "idempotency_key": "k", "actor_id": uuid.uuid4(), "trace_id": uuid.uuid4(),
        "created_at": datetime.now(UTC), "integrity_hash": "d" * 64,
    }  # fmt: skip
    with pytest.raises(ValidationError, match="routing_evaluation_targets_required"):
        AgentRoutingEvaluationRun.model_validate(base)
    run = AgentRoutingEvaluationRun.model_validate({**base, "data_qa_models": (M1,)})
    assert run.data_qa_models == (M1,) and run.model_dump(mode="json")["data_qa_models"] == [
        str(M1)
    ]
    assert "data_qa_models" not in AgentRoutingEvaluationRun.model_validate(
        {**base, "capabilities": [], "data_qa_models": (M1,)}
    ).model_copy(update={"data_qa_models": ()}).model_dump(mode="json")


@pytest.mark.parametrize(
    ("args", "verdict"),
    [
        ((A, "single_match", (A,), None, ()), "passed"),
        ((A, "single_match", (), None, (M1,)), "failed"),  # a 问数 tool instead of the capability
        ((None, "single_match", (), M1, (M1,)), "passed"),
        ((None, "single_match", (), M1, (M2,)), "failed"),
        (
            (None, "single_match", (A,), M1, ()),
            "failed",
        ),  # the capability instead of the 问数 model
        ((None, "no_match", (), M1, ()), "failed"),
        ((None, "clarification_required", (), M1, ()), "failed"),
        ((None, "no_match", (), None, ()), "passed"),
        ((None, "single_match", (), None, (M1,)), "failed"),  # a negative must select nothing
        ((None, "single_match", (A,), None, ()), "failed"),
    ],
)
def test_verdicts_cover_capability_data_qa_and_none(args: tuple[Any, ...], verdict: str) -> None:
    assert routing_verdict(*args) == verdict


def test_categories_summary_and_gate_count_data_qa_targets() -> None:
    cases = (
        AgentRoutingEvaluationCase(utterance="a1", expected_publication_id=A),
        AgentRoutingEvaluationCase(
            utterance="b1", expected_data_qa_model_id=M1, source="published_example"
        ),
        AgentRoutingEvaluationCase(utterance="b2", expected_data_qa_model_id=M1),
        AgentRoutingEvaluationCase(utterance="n1"),
    )
    run = AgentRoutingEvaluationRun.model_construct(
        id=uuid.uuid4(),
        cases=cases,
        capabilities=(SimpleNamespace(publication_id=A),),
        data_qa_models=(M1, M2),
        created_at=datetime.now(UTC),
    )
    results = tuple(
        AgentRoutingEvaluationResult.model_construct(
            run_id=run.id,
            case_index=i,
            verdict=v,
            outcome="single_match",
            selected_publication_ids=(),
            selected_data_qa_model_ids=(),
        )
        for i, v in enumerate(["passed", "passed", "failed", "passed"])
    )
    summary = summarize(run, results)
    by = {item.publication_id: item for item in summary.by_capability}
    assert (by[A].total, by[A].passed, by[A].data_qa) == (1, 1, False) and (
        by[M1].total,
        by[M1].passed,
        by[M1].data_qa,
    ) == (2, 1, True)
    assert summary.negatives.total == 1 and summary.passed == 3
    gate = routing_gate(run, results)
    assert gate.uncovered_publication_ids == (M2,) and not gate.passed  # M2 has no positive case
    assert (
        result_category(M1, results[2], (A, M1), True) == "data_qa_mismatch"
    )  # skipped by repair and diagnosis
    assert (
        result_category(
            A, results[2].model_copy(update={"selected_publication_ids": (B,)}), (A,), False
        )
        == "wrong_capability"
    )
    assert result_category(A, results[2], (A,), False) == "not_recognized"
    assert (
        result_category(
            A, results[2].model_copy(update={"selected_data_qa_model_ids": (M1,)}), (A,), False
        )
        == "wrong_capability"
    )


# -- the worker reads the first tool call of either kind -----------------------------------------------
class FakeRepository:
    def __init__(self, evidence: dict[str, Any] | None) -> None:
        self.evidence = evidence

    def turn_evidence(self, turn: uuid.UUID) -> dict[str, Any] | None:
        return self.evidence

    def agent_model_policy(self, version: uuid.UUID) -> dict[str, str]:
        return {"resource_id": EVIDENCE["policy"]["resource_id"], "version": "1"}  # type: ignore[index]


def evidence(
    *, business: bool = False, data_qa: tuple[str, ...] = (), data_qa_first: bool = True
) -> dict[str, Any]:
    t0, t1 = datetime(2026, 12, 4, 10, 0, tzinfo=UTC), datetime(2026, 12, 4, 10, 1, tzinfo=UTC)
    return {
        "ending": "completed",
        "first_capability_call_at": (t1 if data_qa_first else t0) if business else None,
        "data_qa_calls": [
            {
                "id": uuid.UUID(int=100 + i),
                "tool_name": name,
                "status": "ok",
                "created_at": t0 if data_qa_first else t1,
            }
            for i, name in enumerate(data_qa)
        ],
        "calls": [{"id": uuid.UUID(int=200), "capability": {"publication_id": str(A)}}]
        if business
        else [],
    }


def worker_for(ev: dict[str, Any] | None) -> AgentRoutingEvaluationWorker:
    worker = AgentRoutingEvaluationWorker.__new__(AgentRoutingEvaluationWorker)
    worker.sessions = SimpleNamespace(repository=FakeRepository(ev), run=lambda turn: None)  # type: ignore[assignment]
    worker.base = SimpleNamespace(turns=None)  # type: ignore[assignment]
    return worker


def only_data_qa_run(cases: tuple[AgentRoutingEvaluationCase, ...]) -> Any:
    return SimpleNamespace(
        cases=cases, data_qa_models=(M1, M2), capabilities=(), model_evidence=SimpleNamespace(policy=SimpleNamespace(resource_id=uuid.UUID(EVIDENCE["policy"]["resource_id"]), version="1")),  # type: ignore[index]
        agent_version_id=uuid.uuid4(), actor_id=uuid.uuid4(), trace_id=uuid.uuid4(), field_values={},
    )  # fmt: skip


def name_of(model: uuid.UUID) -> str:
    return "query_data_" + model.hex[:8]


def test_session_outcome_maps_query_data_calls_back_to_the_assembled_model() -> None:
    run = only_data_qa_run(())
    assert worker_for(evidence(data_qa=(name_of(M1),)))._session_outcome(uuid.uuid4(), run) == (
        "single_match",
        (),
        uuid.UUID(int=100),
        (M1,),
    )
    assert worker_for(evidence(data_qa=(name_of(M2), name_of(M1))))._session_outcome(
        uuid.uuid4(), run
    )[3] == (M2,)  # the first call decides
    assert worker_for(evidence(data_qa=("query_data_deadbeef",)))._session_outcome(
        uuid.uuid4(), run
    ) == ("no_match", (), None, ())  # not an assembled model
    assert worker_for(evidence())._session_outcome(uuid.uuid4(), run) == ("no_match", (), None, ())
    assert worker_for(evidence(business=True))._session_outcome(uuid.uuid4(), run) == (
        "single_match",
        (A,),
        uuid.UUID(int=200),
        (),
    )
    assert worker_for(
        evidence(business=True, data_qa=(name_of(M1),), data_qa_first=True)
    )._session_outcome(uuid.uuid4(), run)[3] == (M1,)
    mixed = worker_for(
        evidence(business=True, data_qa=(name_of(M1),), data_qa_first=False)
    )._session_outcome(uuid.uuid4(), run)
    assert mixed == ("single_match", (A,), uuid.UUID(int=200), ())  # the business call came first
    assert (
        worker_for(evidence(data_qa=(name_of(M1),)))._session_outcome(uuid.uuid4())[3] == ()
    )  # without a run nothing can be mapped


@pytest.mark.parametrize(
    ("case", "ev", "verdict", "selected"),
    [
        (
            AgentRoutingEvaluationCase(utterance="各区域合计", expected_data_qa_model_id=M1),
            evidence(data_qa=(name_of(M1),)),
            "passed",
            [str(M1)],
        ),
        (
            AgentRoutingEvaluationCase(utterance="各区域合计", expected_data_qa_model_id=M1),
            evidence(data_qa=(name_of(M2),)),
            "failed",
            [str(M2)],
        ),
        (
            AgentRoutingEvaluationCase(utterance="各区域合计", expected_data_qa_model_id=M1),
            evidence(),
            "failed",
            [],
        ),  # a text-only reply: no follow-up for a 问数 target
        (AgentRoutingEvaluationCase(utterance="今天天气"), evidence(), "passed", []),
        (
            AgentRoutingEvaluationCase(utterance="今天天气"),
            evidence(data_qa=(name_of(M1),)),
            "failed",
            [str(M1)],
        ),
        (
            AgentRoutingEvaluationCase(utterance="查进度", expected_publication_id=A),
            evidence(data_qa=(name_of(M1),)),
            "failed",
            [str(M1)],
        ),
    ],
)
def test_a_data_qa_only_agent_is_evaluated_through_the_session_worker(
    case: AgentRoutingEvaluationCase, ev: dict[str, Any], verdict: str, selected: list[str]
) -> None:
    run = only_data_qa_run((case,))
    ids: dict[str, uuid.UUID] = {}
    result: dict[str, Any] = worker_for(ev)._classify_session(
        run, 0, ids, uuid.uuid4(), uuid.uuid4(), "key"
    )
    assert (
        result["verdict"] == verdict
        and [str(x) for x in result.get("selected_data_qa_model_ids", ())] == selected
    )
    assert (
        result["selected_publication_ids"] == () and "follow_up_turn_id" not in result
    )  # no follow-up round for these


# -- generation ---------------------------------------------------------------------------------------
def output(positives: list[tuple[uuid.UUID, str]], negatives: list[str]) -> RoutingCaseOutput:
    return RoutingCaseOutput(
        positives=tuple(
            RoutingCaseOutputPositive(publication_id=t, utterance=u) for t, u in positives
        ),
        negatives=tuple(negatives),
    )


def test_generated_positives_may_target_a_data_qa_model_and_are_validated_against_the_assembled_ones() -> (
    None
):
    cap = SimpleNamespace(publication_id=A)
    out = output(
        [
            (A, "查进度"),
            (A, "进度如何"),
            (M1, "各区域订单合计"),
            (M1, "各月订单数量"),
            (M2, "不是装配的"),
            (uuid.uuid4(), "陌生目标"),
        ],
        ["今天天气", "讲个笑话"],
    )
    checked = check_generated(out, (cap,), 2, 2, (M1,))  # type: ignore[arg-type]
    assert not isinstance(checked, str)
    positives, negatives = checked
    assert [(p.publication_id, p.data_qa_model_id) for p in positives] == [
        (A, None),
        (A, None),
        (None, M1),
        (None, M1),
    ] and len(negatives) == 2
    assert positives[2].model_dump(mode="json") == {
        "data_qa_model_id": str(M1),
        "utterance": "各区域订单合计",
        "follow_up": None,
    }  # no follow-up for a 问数 target
    assert check_generated(out, (cap,), 3, 2, (M1,)) == "coverage"  # type: ignore[arg-type]
    only = check_generated(
        output([(M1, "各区域订单合计"), (M1, "各月订单数量")], ["今天天气"]), (), 2, 1, (M1,)
    )
    assert not isinstance(only, str) and all(
        p.data_qa_model_id == M1 for p in only[0]
    )  # a 问数-only agent
    nothing = check_generated(output([(M1, "各区域订单合计")], ["今天天气"]), (), 1, 1, ())
    assert nothing == (
        (),
        ("今天天气",),
    )  # not assembled: no positive is kept (a run needs a target anyway)
    with pytest.raises(ValidationError):
        GeneratedPositive(utterance="没有目标")
    with pytest.raises(ValidationError):
        GeneratedPositive(publication_id=A, data_qa_model_id=M1, utterance="两个目标")


def test_generation_requires_some_target() -> None:
    fields: dict[str, Any] = {
        "id": uuid.uuid4(), "configuration_id": uuid.uuid4(), "configuration_revision": 1, "configuration_digest": "a" * 64, "agent_id": uuid.uuid4(),
        "agent_version_id": uuid.uuid4(), "agent_hash": "b" * 64, "capabilities": (), "channel": "web", "positives_per_capability": 3, "negative_count": 4,
        "model": {"registry_id": uuid.uuid4(), "approval_reference": "r", "approved_by": uuid.uuid4()}, "idempotency_key": "k", "actor_id": uuid.uuid4(),
        "trace_id": uuid.uuid4(), "created_at": datetime.now(UTC), "integrity_hash": "d" * 64,
    }  # fmt: skip
    with pytest.raises(ValidationError, match="routing_case_generation_targets_required"):
        AgentRoutingCaseGeneration.model_validate(fields)
    assert AgentRoutingCaseGeneration.model_validate(
        {**fields, "data_qa_models": (M1,)}
    ).data_qa_models == (M1,)


# -- prompt entries and automatic positives -----------------------------------------------------------
def routing_targets() -> RoutingTargets:
    def example(question: str, negative: bool = False) -> SimpleNamespace:
        return SimpleNamespace(question=question, negative=negative)

    content = SimpleNamespace(
        datasets=[SimpleNamespace(dataset_id=uuid.UUID(int=7), revision=1)],
        metrics=[SimpleNamespace(label="订单金额"), SimpleNamespace(label="订单数")],
        synonyms=[SimpleNamespace(term="营收")],
        examples=[example(f"问题 {i}") for i in range(7)]
        + [example("反例", True), example("问题 1"), example("   "), example("x" * 300)],
    )
    published = {M1: {"version_id": uuid.uuid4()}, M2: None}
    modeling = SimpleNamespace(
        version=lambda b, v: SimpleNamespace(blueprint=SimpleNamespace(data_qa=content)),
        get=lambda b: SimpleNamespace(
            blueprint=SimpleNamespace(
                metadata=SimpleNamespace(name="订单问数" if b == M1 else "其他")
            )
        ),
    )
    definition = SimpleNamespace(
        time_field="created_at",
        fields=[
            SimpleNamespace(label="区域", role="dimension"),
            SimpleNamespace(label="金额", role="measure"),
        ],
    )
    return RoutingTargets(
        modeling,
        SimpleNamespace(active=lambda b: published[b]),
        SimpleNamespace(dataset=lambda d, r: SimpleNamespace(definition=definition)),
    )


def test_prompt_entries_and_automatic_positives_come_from_the_published_version() -> None:
    targets = routing_targets()
    entry = targets.describe((M1, M2))[0]
    assert len(targets.describe((M1, M2))) == 1  # an unpublished model is not offered
    assert (
        entry["publication_id"] == str(M1)
        and entry["name"] == "订单问数"
        and entry["kind"] == "data_qa"
    )
    for part in ("订单金额", "订单数", "区域", "时间", "营收"):
        assert part in entry["description"]
    assert "金额（" not in entry["description"].split("维度：")[1]  # measures are not dimensions
    cases = targets.auto_cases((M1, M2))
    assert [c["question"] for c in cases] == [
        f"问题 {i}" for i in range(5)
    ]  # at most 5, no negatives, blanks, duplicates or overlong text
    assert all(c["model_id"] == str(M1) and c["model_name"] == "订单问数" for c in cases)
    assert targets.auto_cases(()) == [] and targets.auto_cases((M2,)) == []


# -- the 问数 ledger marks routing-evaluation turns ---------------------------------------------------
def test_queries_in_a_routing_evaluation_conversation_are_marked(stack: SimpleNamespace) -> None:
    from agent_platform_api.dataqa.ledger import QueryLedger

    up133 = (ROOT / "migrations/platform/0133_dataqa_explore.up.sql").read_text()
    up134 = (
        (ROOT / "migrations/platform/0134_routing_data_qa_targets.up.sql")
        .read_text()
        .split("DO $upgrade$")[0]
    )
    with psycopg.connect(stack.meta, autocommit=True) as c:
        build_ledger(c, up133, up134)
        evaluated, ordinary = uuid.uuid4(), uuid.uuid4()
        c.execute(
            "CREATE SCHEMA platform_agent; CREATE TABLE platform_agent.routing_evaluation_conversations (conversation_id uuid PRIMARY KEY)"
        )
        c.execute(
            "INSERT INTO platform_agent.routing_evaluation_conversations VALUES (%s)", (evaluated,)
        )
        ledger = QueryLedger(stack.meta)
        for conversation in (evaluated, ordinary, None):
            ledger.record(
                business_id=uuid.uuid4(),
                version_id=uuid.uuid4(),
                preview=False,
                caller=uuid.uuid4(),
                metrics=["m"],
                group_by=[],
                filter_fields=[],
                conversation_id=conversation,
            )
        ledger.record(
            business_id=uuid.uuid4(),
            version_id=None,
            preview=True,
            caller=uuid.uuid4(),
            metrics=[],
            group_by=[],
            filter_fields=[],
            conversation_id=evaluated,
            explore_kind="detail",
        )
        kinds = c.execute(
            "SELECT conversation_id, query_kind FROM platform_dataqa.query_ledger ORDER BY created_at"
        ).fetchall()
        assert [k[1] for k in kinds] == [
            "routing_evaluation",
            "query",
            "query",
            "explore",
        ]  # an explore keeps its own kind
        with pytest.raises(psycopg.errors.CheckViolation):
            c.execute(
                "INSERT INTO platform_dataqa.query_ledger (id, business_id, preview, caller_id, metrics, group_by, filter_fields, row_count, duration_ms, row_rules_applied, query_kind) VALUES (gen_random_uuid(), gen_random_uuid(), false, gen_random_uuid(), '{}', '{}', '{}', 0, 0, false, 'other')"
            )


def build_ledger(c: psycopg.Connection[Any], up133: str, up134: str) -> None:
    c.execute("CREATE SCHEMA platform_dataqa; CREATE SCHEMA platform_business")
    c.execute(
        "CREATE TABLE platform_business.businesses (id uuid PRIMARY KEY); CREATE TABLE platform_business.versions (id uuid PRIMARY KEY)"
    )
    c.execute("""CREATE TABLE platform_dataqa.query_ledger (id uuid PRIMARY KEY, business_id uuid, version_id uuid, preview boolean NOT NULL, caller_id uuid NOT NULL, metrics text[] NOT NULL,
        group_by text[] NOT NULL, filter_fields text[] NOT NULL, row_count integer NOT NULL, duration_ms integer NOT NULL, data_as_of timestamptz NULL, row_rules_applied boolean NOT NULL,
        error_code text NULL, created_at timestamptz NOT NULL DEFAULT clock_timestamp(), conversation_id uuid NULL, execution_path text NULL, fetched_rows jsonb NULL, source_ms integer NULL)""")
    c.execute(up133)
    c.execute(up134.split("DO $constraints$")[0] if False else "SELECT 1")
    c.execute(
        "ALTER TABLE platform_dataqa.query_ledger DROP CONSTRAINT query_ledger_query_kind_check; ALTER TABLE platform_dataqa.query_ledger ADD CONSTRAINT query_ledger_query_kind_check CHECK (query_kind IN ('query', 'explore', 'routing_evaluation'))"
    )
    del up134


# -- migration 0134 on stub routing tables built from the real 0083 / 0084 text ---------------------------
UP83 = (ROOT / "migrations/platform/0083_agent_routing_evaluation.up.sql").read_text()
UP84 = (ROOT / "migrations/platform/0084_agent_routing_case_generation.up.sql").read_text()
UP134 = (ROOT / "migrations/platform/0134_routing_data_qa_targets.up.sql").read_text()
DOWN134 = (ROOT / "migrations/platform/0134_routing_data_qa_targets.down.sql").read_text()


def function(text: str, name: str) -> str:
    match = re.search(
        rf"CREATE OR REPLACE FUNCTION platform_agent\.{name}\(\).*?END; \$\$;", text, re.S
    )
    assert match, name
    return match.group(0)


def table_check(text: str, table: str) -> str:
    block = text[text.index(f"CREATE TABLE IF NOT EXISTS platform_agent.{table} (") :]
    start = block.index("    CHECK (((payload->>'id')::uuid=id")
    end = block.index("IS TRUE)", start) + len("IS TRUE)")
    return block[start:end].strip()


def build_routing(c: psycopg.Connection[Any]) -> None:
    c.execute("CREATE SCHEMA platform_agent; CREATE SCHEMA platform_dataqa")
    c.execute("CREATE TABLE platform_agent.routing_evaluation_results (payload jsonb)")
    c.execute(
        "CREATE TABLE platform_dataqa.query_ledger (id uuid PRIMARY KEY, query_kind text NOT NULL DEFAULT 'query' CHECK (query_kind IN ('query','explore')), explore_kind text NULL, CONSTRAINT query_ledger_explore_pair_check CHECK ((query_kind = 'explore') = (explore_kind IS NOT NULL)))"
    )
    c.execute("""CREATE TABLE platform_agent.runtime_configurations (id uuid PRIMARY KEY, revision bigint, digest text, payload jsonb, agent_id uuid, agent_version_id uuid, agent_hash text);
        CREATE TABLE platform_agent.runtime_configuration_revisions (configuration_id uuid, revision bigint, digest text, payload jsonb);
        CREATE TABLE platform_agent.versions (id uuid PRIMARY KEY, agent_id uuid, hash text, payload jsonb);
        CREATE TABLE platform_agent.version_capabilities (version_id uuid, position int, payload jsonb)""")
    c.execute(f"""CREATE TABLE platform_agent.routing_case_generations (id uuid PRIMARY KEY, configuration_id uuid, configuration_revision bigint, configuration_digest text, agent_id uuid,
        agent_version_id uuid, agent_hash text, actor_id uuid, trace_id uuid, key text, created_at timestamptz, integrity_hash text, payload jsonb, UNIQUE (id, integrity_hash),
        {table_check(UP84, "routing_case_generations")})""")
    c.execute("""CREATE TABLE platform_agent.routing_case_results (id uuid PRIMARY KEY, generation_id uuid UNIQUE, generation_hash text, error_code text, actor_id uuid, trace_id uuid, created_at timestamptz,
        integrity_hash text, payload jsonb)""")
    c.execute(f"""CREATE TABLE platform_agent.routing_evaluation_runs (id uuid PRIMARY KEY, configuration_id uuid, configuration_revision bigint, configuration_digest text, agent_id uuid,
        agent_version_id uuid, agent_hash text, model_evidence_hash text, actor_id uuid, trace_id uuid, key text, created_at timestamptz, integrity_hash text, payload jsonb,
        {table_check(UP83, "routing_evaluation_runs")})""")
    for name, table, when in (
        ("routing_case_generation_source_guard", "routing_case_generations", "INSERT"),
        ("routing_case_result_guard", "routing_case_results", "INSERT"),
        ("routing_evaluation_run_source_guard", "routing_evaluation_runs", "INSERT"),
    ):
        c.execute(function(UP84 if "case" in name else UP83, name))
        c.execute(
            f"CREATE TRIGGER {name} BEFORE {when} ON platform_agent.{table} FOR EACH ROW EXECUTE FUNCTION platform_agent.{name}()"
        )


def agent(
    c: psycopg.Connection[Any], capabilities: list[dict[str, Any]], models: list[str] | None
) -> dict[str, Any]:
    ids = {"config": uuid.uuid4(), "agent": uuid.uuid4(), "version": uuid.uuid4()}
    configuration = {"policy": {"channels": ["web"]}}
    payload = {
        "capabilities": capabilities,
        "configuration": {
            "model_policy": {"resource_id": str(uuid.uuid4()), "version": "1"},
            **({} if models is None else {"data_qa_models": models}),
        },
    }
    c.execute(
        "INSERT INTO platform_agent.runtime_configurations VALUES (%s,1,%s,%s,%s,%s,%s)",
        (ids["config"], "e" * 64, Jsonb(configuration), ids["agent"], ids["version"], "f" * 64),
    )
    c.execute(
        "INSERT INTO platform_agent.runtime_configuration_revisions VALUES (%s,1,%s,%s)",
        (ids["config"], "e" * 64, Jsonb(configuration)),
    )
    c.execute(
        "INSERT INTO platform_agent.versions VALUES (%s,%s,%s,%s)",
        (ids["version"], ids["agent"], "f" * 64, Jsonb(payload)),
    )
    for position, capability in enumerate(capabilities):
        c.execute(
            "INSERT INTO platform_agent.version_capabilities VALUES (%s,%s,%s)",
            (ids["version"], position, Jsonb(capability)),
        )
    ids["payload"] = payload  # type: ignore[assignment]
    return ids


def run_row(
    c: psycopg.Connection[Any],
    ids: dict[str, Any],
    cases: list[dict[str, Any]],
    models: list[str] | None,
    capabilities: list[dict[str, Any]],
) -> uuid.UUID:
    run_id, actor, trace, stamp = uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), datetime.now(UTC)
    payload = {
        "id": str(run_id), "configuration_id": str(ids["config"]), "configuration_revision": 1, "configuration_digest": "e" * 64, "agent_id": str(ids["agent"]),
        "agent_version_id": str(ids["version"]), "agent_hash": "f" * 64, "model_evidence_hash": "a" * 64, "actor_id": str(actor), "trace_id": str(trace), "idempotency_key": "k",
        "created_at": stamp.isoformat(), "integrity_hash": "b" * 64, "environment": "TEST", "channel": "web", "cases": cases, "capabilities": capabilities,
        "model_evidence": {"policy": ids["payload"]["configuration"]["model_policy"]},
        **({} if models is None else {"data_qa_models": models}),
    }  # fmt: skip
    c.execute(
        "INSERT INTO platform_agent.routing_evaluation_runs VALUES (%s,%s,1,%s,%s,%s,%s,%s,%s,%s,'k',%s,%s,%s)",
        (
            run_id,
            ids["config"],
            "e" * 64,
            ids["agent"],
            ids["version"],
            "f" * 64,
            "a" * 64,
            actor,
            trace,
            stamp,
            "b" * 64,
            Jsonb(payload),
        ),
    )
    return run_id


def generation_row(
    c: psycopg.Connection[Any],
    ids: dict[str, Any],
    capabilities: list[dict[str, Any]],
    models: list[str] | None,
    per: int = 2,
    negatives: int = 1,
) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID, datetime]:
    generation, actor, trace, stamp = uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), datetime.now(UTC)
    payload = {
        "id": str(generation), "configuration_id": str(ids["config"]), "configuration_revision": 1, "configuration_digest": "e" * 64, "agent_id": str(ids["agent"]),
        "agent_version_id": str(ids["version"]), "agent_hash": "f" * 64, "actor_id": str(actor), "trace_id": str(trace), "idempotency_key": "k", "created_at": stamp.isoformat(),
        "integrity_hash": "b" * 64, "environment": "TEST", "channel": "web", "positives_per_capability": per, "negative_count": negatives, "capabilities": capabilities, "model": {},
        **({} if models is None else {"data_qa_models": models}),
    }  # fmt: skip
    c.execute(
        "INSERT INTO platform_agent.routing_case_generations VALUES (%s,%s,1,%s,%s,%s,%s,%s,%s,'k',%s,%s,%s)",
        (
            generation,
            ids["config"],
            "e" * 64,
            ids["agent"],
            ids["version"],
            "f" * 64,
            actor,
            trace,
            stamp,
            "b" * 64,
            Jsonb(payload),
        ),
    )
    return generation, actor, trace, stamp


def result_row(
    c: psycopg.Connection[Any],
    generation: tuple[uuid.UUID, uuid.UUID, uuid.UUID, datetime],
    positives: list[dict[str, Any]],
    negatives: list[str],
) -> None:
    gid, actor, trace, stamp = generation
    payload = {
        "id": str(uuid.uuid4()),
        "generation_id": str(gid),
        "generation_hash": "b" * 64,
        "actor_id": str(actor),
        "trace_id": str(trace),
        "created_at": stamp.isoformat(),
        "integrity_hash": "c" * 64,
        "positives": positives,
        "negatives": negatives,
        "error_code": None,
    }
    c.execute(
        "INSERT INTO platform_agent.routing_case_results VALUES (%s,%s,%s,NULL,%s,%s,%s,%s,%s)",
        (
            uuid.UUID(str(payload["id"])),
            gid,
            "b" * 64,
            actor,
            trace,
            stamp,
            "c" * 64,
            Jsonb(payload),
        ),
    )


def test_migration_0134_extends_routing_checks_and_guards_and_reverses(
    stack: SimpleNamespace,
) -> None:
    cap = {"publication_id": str(A)}
    m1, m2 = str(M1), str(M2)
    with psycopg.connect(stack.meta, autocommit=True) as c:
        build_routing(c)
        old_agent = agent(
            c, [cap], None
        )  # a business-only agent and its old-shape rows exist before the migration
        old_run = run_row(
            c, old_agent, [{"utterance": "查进度", "expected_publication_id": str(A)}], None, [cap]
        )
        old_generation = generation_row(c, old_agent, [cap], None)
        result_row(
            c,
            old_generation,
            [
                {"publication_id": str(A), "utterance": "一"},
                {"publication_id": str(A), "utterance": "二"},
            ],
            ["反例"],
        )
        c.execute(UP134)
        assert c.execute(
            "SELECT count(*) FROM platform_agent.routing_evaluation_runs WHERE id = %s", (old_run,)
        ).fetchone() == (1,)  # existing rows are unchanged
        # old shapes keep working
        run_row(
            c, old_agent, [{"utterance": "查进度", "expected_publication_id": str(A)}], None, [cap]
        )
        # 问数-only agent: no business capability, one assembled model
        only = agent(c, [], [m1])
        run_row(
            c,
            only,
            [
                {
                    "utterance": "各区域合计",
                    "expected_data_qa_model_id": m1,
                    "source": "published_example",
                },
                {"utterance": "天气"},
            ],
            [m1],
            [],
        )
        mixed = agent(c, [cap], [m1, m2])
        run_row(
            c,
            mixed,
            [
                {"utterance": "查进度", "expected_publication_id": str(A)},
                {"utterance": "各区域合计", "expected_data_qa_model_id": m2},
            ],
            [m1, m2],
            [cap],
        )
        for models, cases, why in (
            ([m1], [{"utterance": "x", "expected_data_qa_model_id": m2}], "model not assembled"),
            (
                [m2],
                [{"utterance": "x", "expected_data_qa_model_id": m2}],
                "run models differ from the version",
            ),
            (None, [{"utterance": "x", "expected_data_qa_model_id": m1}], "run lost the models"),
            (
                [m1],
                [
                    {
                        "utterance": "x",
                        "expected_data_qa_model_id": m1,
                        "expected_publication_id": str(A),
                    }
                ],
                "two targets",
            ),
        ):
            with pytest.raises(psycopg.errors.CheckViolation, match="routing evaluation"):
                run_row(c, only, cases, models, [])
            del why
        with pytest.raises(
            psycopg.errors.CheckViolation, match="routing evaluation data qa set mismatch"
        ):
            run_row(
                c,
                old_agent,
                [{"utterance": "查进度", "expected_publication_id": str(A)}],
                [m1],
                [cap],
            )  # a business-only version has no models
        # generation: capabilities + models within 1..50 and the 50 case cap
        generation_row(c, only, [], [m1])
        generation_row(c, mixed, [cap], [m1, m2], per=3, negatives=4)
        for args, why in (
            ((only, [], None), "no target at all"),
            ((only, [], [m1], 5, 10), "a 问数-only generation within the cap is fine below"),
        ):
            if why.startswith("no target"):
                with pytest.raises(psycopg.errors.CheckViolation):
                    generation_row(c, *args)
        nine = [str(uuid.uuid4()) for _ in range(9)]
        many = agent(c, [], nine)
        generation_row(c, many, [], nine, per=4, negatives=10)  # 9 * 4 + 10 = 46
        with pytest.raises(
            psycopg.errors.CheckViolation, match="routing_case_generation_payload_check"
        ):
            generation_row(c, many, [], nine, per=5, negatives=10)  # 9 * 5 + 10 = 55 > 50
        with pytest.raises(psycopg.errors.CheckViolation, match="data qa set mismatch"):
            generation_row(c, only, [], [m2])
        # generation results: (capabilities + models) * positives per target, each from an assembled target
        gen = generation_row(c, mixed, [cap], [m1, m2], per=1, negatives=1)
        good = [
            {"publication_id": str(A), "utterance": "一"},
            {"data_qa_model_id": m1, "utterance": "二"},
            {"data_qa_model_id": m2, "utterance": "三"},
        ]
        result_row(c, gen, good, ["反例"])
        bad_gen = generation_row(c, mixed, [cap], [m1, m2], per=1, negatives=1)
        with pytest.raises(
            psycopg.errors.CheckViolation, match="routing case result content mismatch"
        ):
            result_row(c, bad_gen, good[:2], ["反例"])  # a target is missing
        with pytest.raises(
            psycopg.errors.CheckViolation, match="routing case result content mismatch"
        ):
            result_row(
                c,
                bad_gen,
                [good[0], good[1], {"data_qa_model_id": str(uuid.uuid4()), "utterance": "三"}],
                ["反例"],
            )
        old_result_gen = generation_row(c, old_agent, [cap], None)
        result_row(
            c,
            old_result_gen,
            [
                {"publication_id": str(A), "utterance": "一"},
                {"publication_id": str(A), "utterance": "二"},
            ],
            ["反例"],
        )  # business-only results are as before
        # the ledger kind
        c.execute(
            "INSERT INTO platform_dataqa.query_ledger (id, query_kind) VALUES (gen_random_uuid(), 'routing_evaluation')"
        )
        with pytest.raises(psycopg.errors.CheckViolation):
            c.execute(
                "INSERT INTO platform_dataqa.query_ledger (id, query_kind) VALUES (gen_random_uuid(), 'other')"
            )
        c.execute(UP134)  # the guard patches are idempotent
        assert (
            function_text(c, "routing_evaluation_run_source_guard").count(
                "routing evaluation data qa set mismatch"
            )
            == 1
        )
        with pytest.raises(psycopg.Error):
            c.execute(DOWN134)  # retained 问数 routing facts block the down
        for table in (
            "routing_case_results",
            "routing_case_generations",
            "routing_evaluation_runs",
        ):
            c.execute(f"DELETE FROM platform_agent.{table} WHERE payload::text LIKE '%data_qa%'")
        c.execute("DELETE FROM platform_dataqa.query_ledger")
        c.execute("DELETE FROM platform_agent.routing_case_results WHERE true")
        c.execute(
            "DELETE FROM platform_agent.routing_case_generations WHERE payload::text LIKE '%data_qa%' OR true"
        )
        c.execute(DOWN134)
        for name in (
            "routing_evaluation_run_source_guard",
            "routing_case_generation_source_guard",
            "routing_case_result_guard",
        ):
            assert "data qa" not in function_text(c, name) and "data_qa" not in function_text(
                c, name
            )
        with pytest.raises(psycopg.errors.CheckViolation):
            generation_row(c, only, [], [m1])  # the old bounds are back


def function_text(c: psycopg.Connection[Any], name: str) -> str:
    row = c.execute(
        f"SELECT pg_get_functiondef('platform_agent.{name}()'::regprocedure)"
    ).fetchone()
    assert row
    return str(row[0])


def test_the_automatic_cases_route_is_mapped_for_reading_only() -> None:
    from agent_platform_api.authorization.http import _route

    one = str(uuid.uuid4())
    assert (
        _route("GET", f"/v1/agent-runtime-configurations/{one}/routing-auto-cases", b"").operation
        is None
    )
    for method in ("POST", "PUT", "DELETE"):
        assert (
            _route(
                method, f"/v1/agent-runtime-configurations/{one}/routing-auto-cases", b""
            ).operation
            is not None
        )


# -- the result of a 问数 first call must not reference session_tool_calls ---------------------------------
def test_a_data_qa_call_is_kept_in_the_payload_not_in_the_tool_call_reference(
    stack: SimpleNamespace,
) -> None:
    case = AgentRoutingEvaluationCase(utterance="各区域合计", expected_data_qa_model_id=M1)
    run = only_data_qa_run((case,))
    result: dict[str, Any] = worker_for(evidence(data_qa=(name_of(M1),)))._classify_session(
        run, 0, {}, uuid.uuid4(), uuid.uuid4(), "key"
    )
    assert (
        result["verdict"] == "passed"
        and "tool_call_id" not in result
        and result["data_qa_call_id"] == uuid.UUID(int=100)
    )
    business = worker_for(evidence(business=True))._classify_session(
        only_data_qa_run(
            (AgentRoutingEvaluationCase(utterance="查进度", expected_publication_id=A),)
        ),
        0,
        {},
        uuid.uuid4(),
        uuid.uuid4(),
        "key",
    )
    assert (
        business["tool_call_id"] == uuid.UUID(int=200) and "data_qa_call_id" not in business
    )  # business calls keep the reference
    stored = AgentRoutingEvaluationResult.model_validate(
        {
            **result,
            "id": uuid.uuid4(),
            "run_id": uuid.uuid4(),
            "run_hash": "a" * 64,
            "case_index": 0,
            "actor_id": uuid.uuid4(),
            "trace_id": uuid.uuid4(),
            "created_at": datetime.now(UTC),
            "integrity_hash": "b" * 64,
        }
    )
    assert (
        stored.tool_call_id is None
        and stored.data_qa_call_id == uuid.UUID(int=100)
        and stored.selected_data_qa_model_ids == (M1,)
    )
    assert (
        stored.tool_call_id is None
    )  # the repository then inserts without the session tool-call columns
    ddl = (ROOT / "migrations/platform/0091_agent_session_evidence.up.sql").read_text()
    clause = re.search(
        r"ADD COLUMN IF NOT EXISTS tool_call_id uuid REFERENCES (platform_conversation\.session_tool_calls\(id\)) ON DELETE RESTRICT",
        ddl,
    )
    assert clause
    with psycopg.connect(stack.meta, autocommit=True) as c:
        c.execute(
            "CREATE SCHEMA platform_conversation; CREATE TABLE platform_conversation.session_tool_calls (id uuid PRIMARY KEY)"
        )
        c.execute(
            f"CREATE TABLE results (id uuid PRIMARY KEY, tool_call_id uuid REFERENCES {clause.group(1)})"
        )
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            c.execute(
                "INSERT INTO results VALUES (gen_random_uuid(), %s)", (uuid.UUID(int=100),)
            )  # the original failure: a 问数 call id is no session tool call
        c.execute("INSERT INTO results VALUES (gen_random_uuid(), NULL)")


def test_an_unexpected_failure_is_logged_with_type_and_location_before_routing_failed(
    caplog: pytest.LogCaptureFixture,
) -> None:
    worker = worker_for(None)
    recorded: list[dict[str, Any]] = []

    def explode(*args: Any, **kwargs: Any) -> dict[str, object]:
        raise RuntimeError("secret-material")

    worker._classify = explode  # type: ignore[method-assign]
    worker._record = lambda run, index, **fields: recorded.append(fields)  # type: ignore[method-assign]
    run = SimpleNamespace(id=uuid.uuid4())
    with caplog.at_level("ERROR"):
        worker._case(run, 3)  # type: ignore[arg-type]
    assert recorded == [{"verdict": "error", "error_code": "routing_failed"}]
    line = next(r for r in caplog.records if "routing evaluation case 3" in r.getMessage())
    assert (
        "RuntimeError at test_routing_data_qa.py:" in line.getMessage()
        and "secret-material" not in line.getMessage()
        and line.exc_info
    )


# -- "先查再办": business QUERY calls are preparatory when the expected target is an action ------------
def calls_evidence(*calls: tuple[str, uuid.UUID, int]) -> dict[str, Any]:
    return {
        "ending": "completed",
        "first_capability_call_at": None,
        "data_qa_calls": [],
        "calls": [
            {"id": uuid.UUID(int=300 + n), "kind": kind, "capability": {"publication_id": str(pub)}}
            for kind, pub, n in calls
        ],
    }


def test_a_query_before_the_action_is_preparatory_and_the_action_decides() -> None:
    query, action = uuid.UUID(int=61), uuid.UUID(int=62)
    ev = calls_evidence(("Query", query, 0), ("Action", action, 1))
    run = only_data_qa_run(())
    assert worker_for(ev)._session_outcome(uuid.uuid4(), run, True) == (
        "single_match",
        (action,),
        uuid.UUID(int=301),
        (),
    )
    assert worker_for(ev)._session_outcome(uuid.uuid4(), run) == (
        "single_match",
        (query,),
        uuid.UUID(int=300),
        (),
    )  # unchanged judgement
    assert worker_for(ev)._preparatory(uuid.uuid4()) == (query,)
    only_queries = calls_evidence(("Query", query, 0))
    assert worker_for(only_queries)._session_outcome(uuid.uuid4(), run, True) == (
        "no_match",
        (),
        None,
        (),
    )  # the follow-up loop continues
    assert worker_for(calls_evidence(("Action", action, 0)))._preparatory(uuid.uuid4()) == ()


def test_the_expected_kind_comes_from_the_tools_the_session_offers() -> None:
    from agent_platform_api.agent import routing_evaluation_worker as module

    action, query = uuid.UUID(int=62), uuid.UUID(int=61)
    tools = [
        SimpleNamespace(
            kind="Action",
            capability=SimpleNamespace(reference=SimpleNamespace(publication_id=action)),
        ),
        SimpleNamespace(
            kind="Query",
            capability=SimpleNamespace(reference=SimpleNamespace(publication_id=query)),
        ),
    ]
    worker = worker_for(None)
    worker.sessions = SimpleNamespace(
        routing=SimpleNamespace(_context_under_shared_latch=lambda *a, **k: object())
    )  # type: ignore[assignment]
    original = module.build_tools
    module.build_tools = lambda context: tools  # type: ignore[assignment]
    try:
        run = SimpleNamespace(actor_id=uuid.uuid4(), trace_id=uuid.uuid4())
        assert worker._expects_action(run, uuid.uuid4(), "x", action) is True  # type: ignore[arg-type]
        assert worker._expects_action(run, uuid.uuid4(), "x", query) is False  # type: ignore[arg-type]
        assert worker._expects_action(run, uuid.uuid4(), "x", None) is False  # a negative case
        assert (
            worker._expects_action(run, uuid.uuid4(), "x", uuid.uuid4()) is False
        )  # unknown / 问数 target  # type: ignore[arg-type]
    finally:
        module.build_tools = original  # type: ignore[assignment]
