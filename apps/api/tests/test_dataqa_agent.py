# ruff: noqa: E501, F811
"""E3c: agents assemble 问数 models — assembly validation, per-model tool, end-user execution."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import psycopg
import pytest
from test_dataqa_service import (  # noqa: F401
    BUSINESS,
    TENANT,
    VERSION,
    FakeAccess,
    FakeModeling,
    blueprint_with,
    lab,
    principal,
    reader_rule,
    rule,
    source,
)
from test_dataset_sync import syncing  # noqa: F401
from test_datasets import stack  # noqa: F401

from agent_platform_api.agent.agent_session import (
    fixed_tools,
    offered_fixed_tool_names,
)
from agent_platform_api.agent.assembly import AgentAssemblyService
from agent_platform_api.agent.domain import AgentConfiguration
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.analytics.results import ResultStore
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.dataqa.agent_tools import (
    DataQaTools,
    is_data_qa_tool,
    tool_name_of,
)
from agent_platform_api.dataqa.domain import ModelMetric
from agent_platform_api.dataqa.service import DataQaApplication

ROOT = Path(__file__).resolve().parents[3]
UP130 = (ROOT / "migrations/platform/0130_dataqa_agent_tools.up.sql").read_text()
DOWN130 = (ROOT / "migrations/platform/0130_dataqa_agent_tools.down.sql").read_text()
MODEL_A = uuid.UUID("aab41fe3-626d-46f0-8513-79bf9e3fd87a")


def config(**extra: Any) -> AgentConfiguration:
    return AgentConfiguration.model_validate({"name": "助手", **extra})


def test_assembly_field_is_additive_unique_and_checked() -> None:
    plain = config()
    assert "data_qa_models" not in plain.model_dump(
        mode="json"
    )  # existing agent versions hash the same
    assert config(data_qa_models=[str(MODEL_A)]).model_dump(mode="json")["data_qa_models"] == [
        str(MODEL_A)
    ]
    with pytest.raises(ValueError, match="duplicate_agent_reference"):
        config(data_qa_models=[str(MODEL_A), str(MODEL_A)])
    service = AgentAssemblyService.__new__(AgentAssemblyService)
    service.data_qa_published = lambda model: model == MODEL_A
    service._require_published_models(config(data_qa_models=[str(MODEL_A)]))  # noqa: SLF001
    service._require_published_models(config())  # noqa: SLF001
    with pytest.raises(AgentError, match="data_qa_model_not_published"):
        service._require_published_models(config(data_qa_models=[str(MODEL_A), str(uuid.uuid4())]))  # noqa: SLF001
    service.data_qa_published = None
    with pytest.raises(AgentError, match="data_qa_unavailable"):
        service._require_published_models(config(data_qa_models=[str(MODEL_A)]))  # noqa: SLF001
    checked: list[tuple[str, set[Any]]] = []
    service.references = SimpleNamespace(
        check=lambda owner, kind, ids: checked.append((kind, set(ids)))
    )  # type: ignore[assignment]
    service._require_tenant(uuid.uuid4(), config(data_qa_models=[str(MODEL_A)]))  # noqa: SLF001
    assert ("business", {MODEL_A}) in checked  # the agent's tenant must own the model


def test_tool_names_and_fixed_tool_offer() -> None:
    name = tool_name_of(MODEL_A)
    assert name == "query_data_aab41fe3" and is_data_qa_tool(name)
    assert not is_data_qa_tool("query_data_xyz") and not is_data_qa_tool("query_process_metrics")
    declaration = {
        "name": name,
        "description": "d",
        "parameters": {"type": "object", "properties": {}},
    }
    tools = fixed_tools(False, False, ("current_time",), (), False, (declaration,))
    names = [t["name"] for t in tools]
    assert name in names and "show_chart" in names  # the chart tool comes with 问数 tools
    assert name in offered_fixed_tool_names(
        False, False, ("current_time",), (), False, (declaration,)
    )
    assert name not in [
        t["name"] for t in fixed_tools(False, False, ("current_time",), (), False, ())
    ]
    both = [
        t["name"]
        for t in fixed_tools(
            False, False, ("process_analytics",), (("b", "n"),), False, (declaration,)
        )
    ]
    assert both.count("show_chart") == 1


def constraint_of_0121() -> str:
    """The live tool-name constraint as the last migration that set it (0121) defines it."""
    text = (ROOT / "migrations/platform/0121_browser_task_grant.up.sql").read_text()
    start = text.index("ALTER TABLE platform_conversation.session_attachment_calls ADD CONSTRAINT")
    return text[start : text.index(";", start) + 1]


def test_migration_0130_extends_the_ledger_check_and_reverses(stack: SimpleNamespace) -> None:  # noqa: F811
    with psycopg.connect(stack.meta, autocommit=True) as c:
        c.execute("CREATE SCHEMA platform_conversation; CREATE SCHEMA platform_dataqa")
        c.execute("CREATE TABLE platform_dataqa.query_ledger (id uuid)")
        c.execute("CREATE TABLE platform_conversation.session_attachment_calls (tool_name text)")
        c.execute(constraint_of_0121())
        before = c.execute(
            "SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname='session_attachment_calls_tool_name_check'"
        ).fetchone()
        live = ("browser_plan", "browser_handoff", "show_chart", "browser_ask_user", "current_time")
        for name in live:  # rows that exist live before 0130
            c.execute(
                "INSERT INTO platform_conversation.session_attachment_calls VALUES (%s)", (name,)
            )
        c.execute(UP130)  # must not violate any existing row
        for name in live:
            assert c.execute(
                "SELECT count(*) FROM platform_conversation.session_attachment_calls WHERE tool_name = %s",
                (name,),
            ).fetchone() == (1,)
        c.execute(
            "INSERT INTO platform_conversation.session_attachment_calls VALUES ('browser_plan')"
        )
        c.execute(
            "INSERT INTO platform_conversation.session_attachment_calls VALUES ('query_data_aab41fe3')"
        )
        for bad in ("query_data_AAB41FE3", "query_data_aab41fe", "query_data_aab41fe3x", "other"):
            with pytest.raises(psycopg.errors.CheckViolation):
                c.execute(
                    "INSERT INTO platform_conversation.session_attachment_calls VALUES (%s)", (bad,)
                )
        with pytest.raises(psycopg.Error):
            c.execute(DOWN130)  # retained agent 问数 calls block the down
        c.execute(
            "DELETE FROM platform_conversation.session_attachment_calls WHERE tool_name LIKE 'query_data_%'"
        )
        c.execute(DOWN130)  # restores the 0121 list, which still admits every live row
        c.execute(
            "INSERT INTO platform_conversation.session_attachment_calls VALUES ('browser_handoff')"
        )
        with pytest.raises(psycopg.errors.CheckViolation):
            c.execute(
                "INSERT INTO platform_conversation.session_attachment_calls VALUES ('query_data_aab41fe3')"
            )
        assert c.execute(
            "SELECT count(*) FROM information_schema.columns WHERE table_name='query_ledger' AND column_name='conversation_id'"
        ).fetchone() == (0,)
        assert (
            c.execute(
                "SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname='session_attachment_calls_tool_name_check'"
            ).fetchone()
            == before
        )  # the 0121 constraint again


FORBIDDEN = {
    "data_as_of",
    "data_as_of_text",
    "result_id",
    "business_id",
    "model_version_id",
    "kind",
    "rows",
    "columns",
    "labels",
    "data",
    "withheld",
    "omitted_rows",
    "caption",
    "time_basis",
    "dimensions",
    "metrics",
    "filters",
}


def flat_keys(value: Any) -> set[str]:
    """Every dict key anywhere in a model-bound payload."""
    if isinstance(value, dict):
        return set(value) | {k for v in value.values() for k in flat_keys(v)}
    if isinstance(value, list | tuple):
        return {k for v in value for k in flat_keys(v)}
    return set()


def user_subject(user: uuid.UUID) -> Subject:
    return Subject(user, SubjectKind.HUMAN)


class Versions:
    """Two frozen versions of one model; the published one decides the tool."""

    def __init__(self, lab: SimpleNamespace, first: Any, second: Any) -> None:
        self.blueprints = {VERSION: first, uuid.UUID(int=77): second}
        self.lab = lab
        with psycopg.connect(lab.meta, autocommit=True) as c:
            c.execute(
                "INSERT INTO platform_business.versions VALUES (%s,%s,%s)",
                (uuid.UUID(int=77), BUSINESS, '{"blueprint": {"kind": "data_qa"}}'),
            )


def tools_for(
    lab: SimpleNamespace,
    versions: dict[uuid.UUID, Any],
    user: uuid.UUID,
    rows: list[dict[str, Any]],
    **access: Any,
) -> tuple[DataQaTools, DataQaApplication, ResultStore]:
    modeling = FakeModeling(next(iter(versions.values())))
    modeling.service.version = lambda b, v: SimpleNamespace(id=v, blueprint=versions[v])
    app = DataQaApplication(
        FakeAccess(  # type: ignore[arg-type]
            principal(user, **access.get("principal", {})),
            rows=rows,
            everything=access.get("everything", False),
        ),
        modeling,  # type: ignore[arg-type]
        lab.publications,
        lab.viewsets,
        lab.facts,
        lab.ledger,
        lab.syncing.reader_dsn,
    )
    results = ResultStore()
    return DataQaTools(lambda: app, results, lambda model: "订单问数"), app, results


def test_tool_schema_follows_the_current_published_version(lab: SimpleNamespace) -> None:
    first = blueprint_with(lab, [])
    extra_metric = {
        "name": "max_amount",
        "label": "最大金额",
        "kind": "max",
        "dataset": "orders",
        "field": "orders.amount",
    }
    assert first.data_qa is not None
    extended = first.data_qa.model_copy(
        update={"metrics": (*first.data_qa.metrics, ModelMetric.model_validate(extra_metric))}
    )
    second = first.model_copy(update={"data_qa": extended})
    versions = {VERSION: first, uuid.UUID(int=77): second}
    Versions(lab, first, second)
    user = uuid.uuid4()
    tools, _, _ = tools_for(lab, versions, user, [])
    assert tools.offer((BUSINESS,)) == ()  # not published: no tool
    lab.publications.publish(BUSINESS, VERSION, user)
    declared = tools.offer((BUSINESS,))
    assert [t["name"] for t in declared] == [tool_name_of(BUSINESS)]
    properties = declared[0]["parameters"]["properties"]
    assert properties["metrics"]["items"]["enum"] == ["total", "rows"]
    assert "orders.created_at__month" in properties["group_by"]["items"]["enum"]
    assert (
        "orders.created_at__month"
        not in properties["filters"]["items"]["properties"]["field"]["enum"]
    )  # no grain pseudo-fields
    assert declared[0]["parameters"]["additionalProperties"] is False
    description = declared[0]["description"]
    assert (
        "订单问数" in description
        and "合计" in description
        and "Asia/Shanghai" in description
        and "不得把多次查询" in description
    )
    lab.publications.publish(BUSINESS, uuid.UUID(int=77), user)  # a new version is published
    assert tools.offer((BUSINESS,))[0]["parameters"]["properties"]["metrics"]["items"]["enum"] == [
        "total",
        "rows",
        "max_amount",
    ]


def test_run_as_the_end_user_with_row_rules_ledger_and_errors(lab: SimpleNamespace) -> None:
    user, other, conversation = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    regions = sorted({r[0] for r in source(lab, "SELECT DISTINCT region FROM public.orders")})
    truth = {
        r: float(v)
        for r, v in source(lab, "SELECT region, sum(amount) FROM public.orders GROUP BY 1")
    }
    blueprint = blueprint_with(lab, [rule("person", user, regions[0])])
    lab.publications.publish(BUSINESS, VERSION, user)
    allowed = [reader_rule({"kind": "person", "user_ids": [str(user), str(other)]})]
    tools, _, results = tools_for(lab, {VERSION: blueprint}, user, allowed)
    name = tool_name_of(BUSINESS)
    offered = {name: BUSINESS}
    args = {"metrics": ["total"], "group_by": ["orders.created_at__month"]}
    result, ledger = tools.run(name, args, user_subject(user), offered, 0, None, conversation)
    assert (
        result["行数"] == ledger["rows"]
        and result["列"][-1] == {"列键": "total", "名称": "合计"}
        and result["问数模型"] == "订单问数"
        and result["口径"]["指标"] == ["合计"]
    )
    assert FORBIDDEN.isdisjoint(flat_keys(result))  # the model sees Chinese keys only
    assert (
        result["数据权限"] == "已按你的数据权限过滤（只包含你可查看的数据）"
        and "说明" not in result
    )
    assert "null" not in repr(result).lower() and "None" not in repr(result)
    assert (
        "请始终用中文回复，包括调用工具之前的简短说明。"
        in tools.offer((BUSINESS,))[0]["description"]
    )
    assert (
        ledger["kind"] == "data_qa" and "data" not in ledger
    )  # the ledger summary never carries values
    stored = results.get(uuid.UUID(result["结果编号"]), user)
    assert (
        stored is not None
        and stored.result.caption["data_as_of_text"]
        and stored.result.caption["metrics"] == ["合计"]
    )
    total = sum(float(r[-1]) for r in result["数据"])
    assert total == pytest.approx(truth[regions[0]])  # the user's row rule restricts rows
    other_tools, _, _ = tools_for(lab, {VERSION: blueprint}, other, allowed)
    nothing, _ = other_tools.run(name, args, user_subject(other), offered, 0, None, conversation)
    assert nothing["数据"] == [] and nothing["行数"] == 0
    assert nothing["数据权限"].startswith("已按你的数据权限过滤")
    assert (
        nothing["说明"] == "结果为空可能是因为数据权限限制，不代表数据不存在"
    )  # rules exist, none matches
    with psycopg.connect(lab.meta) as c:
        entry = c.execute(
            "SELECT caller_id, conversation_id, error_code, row_rules_applied FROM platform_dataqa.query_ledger WHERE conversation_id = %s ORDER BY created_at",
            (conversation,),
        ).fetchall()
    assert (
        [e[0] for e in entry] == [user, other]
        and all(e[1] == conversation for e in entry)
        and all(e[3] for e in entry)
    )
    denied_tools, _, _ = tools_for(lab, {VERSION: blueprint}, other, [])
    with pytest.raises(AgentError, match="dataqa_access_denied：你没有使用这个问数模型的权限"):
        denied_tools.run(name, args, user_subject(other), offered, 0, None, conversation)
    with pytest.raises(
        AgentError, match="dataqa_invalid_selection：选择了无效的过滤字段 orders.created_at__year"
    ):
        tools.run(
            name,
            {
                "metrics": ["total"],
                "filters": [{"field": "orders.created_at__year", "op": "eq", "value": 2026}],
            },
            user_subject(user),
            offered,
            0,
            None,
            None,
        )
    with pytest.raises(AgentError, match="dataqa_invalid_selection：选择了无效的指标 zzz"):
        tools.run(name, {"metrics": ["zzz"]}, user_subject(user), offered, 0, None, None)
    with pytest.raises(
        AgentError, match="dataqa_model_unavailable：该问数模型不在当前智能体的装配范围内"
    ):
        tools.run("query_data_00000000", args, user_subject(user), offered, 0, None, None)
    with pytest.raises(AgentError, match="dataqa_call_limit：本轮问数查询次数已达上限"):
        tools.run(name, args, user_subject(user), offered, 6, None, None)
    with pytest.raises(AgentError, match="dataqa_input_invalid：查询参数不符合要求"):
        tools.run(
            name, {"metrics": ["total"], "bogus": 5}, user_subject(user), offered, 0, None, None
        )
    with psycopg.connect(lab.meta, autocommit=True) as c:
        c.execute("ALTER TABLE platform_dataqa.publication DISABLE TRIGGER publication_guard")
        c.execute("DELETE FROM platform_dataqa.publication")
    with pytest.raises(AgentError, match="dataqa_not_published"):
        tools.run(name, args, user_subject(user), offered, 0, None, None)
    chart, spec = tools.chart(
        {
            "result_id": result["结果编号"],
            "type": "bar",
            "x": "qa__orders_created_at__month",
            "y": ["total"],
        },
        user_subject(user),
    )
    assert chart == {
        "图表": "图表已生成，页面将按查询结果绘制。",
        "类型": "bar",
        "横轴": "qa__orders_created_at__month",
        "纵轴": ["total"],
    }
    assert spec["y"] == ["total"] and spec["type"] == "bar"  # the page keeps its own spec
    assert FORBIDDEN.isdisjoint(flat_keys(chart))
    with pytest.raises(AgentError, match="dataqa_chart_invalid：图表参数不正确"):
        tools.chart(
            {"result_id": result["结果编号"], "type": "pie", "x": "nope", "y": ["total"]},
            user_subject(user),
        )
    with pytest.raises(
        AgentError, match="dataqa_result_unavailable：查询结果已过期或不属于当前用户"
    ):
        tools.chart(
            {
                "result_id": result["结果编号"],
                "type": "bar",
                "x": "qa__orders_created_at__month",
                "y": ["total"],
            },
            user_subject(other),
        )  # results are owner-bound


def test_values_of_sensitive_columns_never_reach_the_model_and_cells_are_json_safe() -> None:
    from agent_platform_api.dataqa.agent_tools import _plain

    assert _plain(Decimal("3")) == 3 and _plain(Decimal("2.5")) == 2.5
    assert (
        _plain(datetime(2026, 11, 1, 8, tzinfo=UTC)) == "2026-11-01T08:00:00+00:00"
        and _plain(None) is None
    )

    class Canned:
        def __init__(self) -> None:
            self.publications = SimpleNamespace(active=lambda m: {"version_id": VERSION})
            blueprint = SimpleNamespace(data_qa=None)
            self.modeling = SimpleNamespace(
                service=SimpleNamespace(version=lambda b, v: SimpleNamespace(blueprint=blueprint))
            )
            self.facts = SimpleNamespace()

        def query(self, *a: Any, **k: Any) -> dict[str, Any]:
            return {
                "columns": [{"key": "qa__x_secret", "label": "密级", "kind": "dimension", "unit": None}, {"key": "total", "label": "合计", "kind": "metric", "unit": None}],
                "rows": [["绝密甲", Decimal("1.5")], ["绝密乙", Decimal("2")]], "masked_columns": ["qa__x_secret"], "row_count": 2,
                "caption": {"data_as_of": datetime(2026, 12, 3, tzinfo=UTC), "data_as_of_text": "2026年12月3日 08:00", "model_version_id": str(VERSION)},
            }  # fmt: skip

    from agent_platform_api.dataqa.domain import DataQaModel

    model = DataQaModel.model_validate(
        {
            "datasets": [{"alias": "x", "dataset_id": str(uuid.uuid4()), "revision": 1}],
            "metrics": [{"name": "total", "label": "合计", "kind": "count", "dataset": "x"}],
        }
    )
    app = Canned()
    app.modeling.service.version = lambda b, v: SimpleNamespace(
        blueprint=SimpleNamespace(data_qa=model)
    )
    results = ResultStore()
    tools = DataQaTools(lambda: app, results, lambda m: "模型")  # type: ignore[arg-type,return-value]
    tools._facts = lambda m: {}  # type: ignore[method-assign,assignment]  # noqa: SLF001
    import agent_platform_api.dataqa.agent_tools as module

    original = module.validate_choice  # type: ignore[attr-defined]
    module.validate_choice = lambda *a, **k: None  # type: ignore[attr-defined]
    try:
        result, ledger = tools.run(
            tool_name_of(BUSINESS),
            {"metrics": ["total"]},
            user_subject(uuid.uuid4()),
            {tool_name_of(BUSINESS): BUSINESS},
            0,
        )
    finally:
        module.validate_choice = original  # type: ignore[attr-defined]
    assert result["数据"] == [["已屏蔽", 1.5], ["已屏蔽", 2]] and result["已屏蔽列"] == ["密级"]
    payload = repr(result) + repr(ledger)
    assert "绝密" not in payload
    assert FORBIDDEN.isdisjoint(flat_keys(result)) and "2026-12-03T00:00:00" not in repr(
        result
    )  # no ISO instant for the model
    assert result["口径"]["数据截至"] == "2026年12月3日 08:00"
    assert ledger["caption"]["data_as_of"] == "2026-12-03T00:00:00+00:00"


def test_an_agent_with_only_published_data_qa_models_freezes_and_builds_its_context() -> None:
    from contextlib import nullcontext

    from agent_platform_api.agent.context import ContextBuilder
    from agent_platform_api.agent.domain import Agent
    from agent_platform_api.business.domain import ResourceReference

    policy = ResourceReference.model_validate({"resource_id": str(uuid.uuid4()), "version": "1"})
    configuration = config(
        data_qa_models=[str(MODEL_A)], model_policy=policy.model_dump(mode="json")
    )
    stored: list[Any] = []
    now = datetime.now(UTC)
    agent = Agent(
        id=uuid.uuid4(),
        revision=4,
        configuration=configuration,
        created_by=uuid.uuid4(),
        created_at=now,
        updated_at=now,
    )
    service = AgentAssemblyService.__new__(AgentAssemblyService)
    service.repository = SimpleNamespace(
        transaction=lambda: nullcontext(),
        get=lambda _id: agent,
        versions=lambda _id: [],
        store_version=stored.append,
    )
    service.authority = SimpleNamespace(require_platform=lambda *a, **k: None)  # type: ignore[assignment]
    service.knowledge = None
    service.publications = SimpleNamespace(
        resolve_available=lambda _id: pytest.fail("no business capability is resolved")
    )  # type: ignore[assignment]
    service.data_qa_published = lambda model: model == MODEL_A
    version = service.freeze(agent.id, 4, subject=user_subject(uuid.uuid4()), trace_id=uuid.uuid4())
    assert (
        version.capabilities == ()
        and version.configuration.data_qa_models == (MODEL_A,)
        and stored == [version]
    )
    layered = ContextBuilder().build(agent=version, capabilities=(), user_input="各类别设备数")
    assert layered.layers[1].data_qa_models == (MODEL_A,) and layered.layers[2].items == ()
    service.data_qa_published = lambda model: False  # the model was unpublished before freezing
    with pytest.raises(AgentError, match="data_qa_model_not_published"):
        service.freeze(agent.id, 4, subject=user_subject(uuid.uuid4()), trace_id=uuid.uuid4())
    nothing = Agent(
        id=agent.id,
        revision=4,
        configuration=config(model_policy=policy.model_dump(mode="json")),
        created_by=agent.created_by,
        created_at=now,
        updated_at=now,
    )
    service.repository.get = lambda _id: nothing
    with pytest.raises(AgentError, match="published_capability_required"):
        service.freeze(agent.id, 4, subject=user_subject(uuid.uuid4()), trace_id=uuid.uuid4())
