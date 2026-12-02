# mypy: disable-error-code="arg-type"
# ruff: noqa: E501
"""AI draft proposals: boundary normalisation, per-item validation and the null operators."""

from __future__ import annotations

import datetime as dt
import json
import uuid
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError
from test_analytics_postgres import ADMIN, BUSINESS, databases  # noqa: F401 - fixture
from test_process_analytics import resolver, stack  # noqa: F401 - fixture

from agent_platform_api.analytics.execution import (
    AnalyticsError,
    BusinessCatalog,
    Filter,
    ProcessAnalytics,
    ProcessQuery,
)
from agent_platform_api.analytics.model_schema import BusinessMetric, MetricFilter, ModelContent
from agent_platform_api.analytics.proposal import validate_items
from agent_platform_api.analytics.semantic import FieldDef, build_engine
from agent_platform_api.analytics.tools import analytics_tools
from agent_platform_api.provider_execution.analytics_model import draft_context

MANAGES_TENANCY = True
FIXTURE = Path(__file__).parent / "fixtures" / "analytics_draft_raw_reply.json"
RAW = json.loads(FIXTURE.read_text(encoding="utf-8"))
POSITION = "6d901223-3d4e-4f5a-8b6c-bad9e8f70604"
FIELD_IDS = frozenset(
    {
        "3a6d7f8e-0a1b-4c2d-9e3f-8a7b6c5d4e01",
        "4b7e8f90-1b2c-4d3e-8f4a-9b8c7d6e5f02",
        "5c8f9012-2c3d-4e4f-9a5b-a9c8d7e6f503",
        POSITION,
        "7e012334-4e5f-4a6b-9c7d-cbea0f810705",
        "8f123445-5f6a-4b7c-8d8e-dcfb10921806",
        "90123456-6a7b-4c8d-9e9f-ed0c21a32907",
        "a1234567-7b8c-4d9e-8f0a-fe1d32b43a08",
        "b2345678-8c9d-4e0f-9a1b-0f2e43c54b09",
        "c3456789-9d0e-4f1a-8b2c-1a3f54d65c0a",
        "d456789a-0e1f-4a2b-9c3d-2b4a65e76d0b",
        "e56789ab-1f2a-4b3c-8d4e-3c5b76f87e0c",
        "f6789abc-2a3b-4c4d-9e5f-4d6c87a98f0d",
        "0a789bcd-3b4c-4d5e-8f6a-5e7d98baa010",
    }
)


def test_the_stored_reply_is_dictionary_only_text() -> None:
    text = json.dumps(RAW, ensure_ascii=False)
    for value in ("张三", "13800", "@", "薪资数额"):
        assert value not in text  # no process values, only names and field ids


def test_the_stored_reply_that_failed_twice_now_validates_item_by_item() -> None:
    result = validate_items(RAW, FIELD_IDS)
    counts = {kind: len(items) for kind, items in result["items"].items()}
    assert counts == {"attributes": 14, "metrics": 5, "synonyms": 7, "examples": 5}
    assert result["invalid"] == []
    metrics = {m["id"]: m for m in result["items"]["metrics"]}
    assert metrics["offers_planned"]["filters"] == [
        {"field_id": "e56789ab-1f2a-4b3c-8d4e-3c5b76f87e0c", "op": "is_not_null", "value": None}
    ]
    assert metrics["onboardings"]["filters"][0]["op"] == "is_not_null"
    groups = [e["expected"]["group_by"] for e in result["items"]["examples"] if e.get("expected")]
    assert ["field:" + POSITION] in groups  # bare UUIDs became the canonical reference
    dimension = [s for s in result["items"]["synonyms"] if s["target_kind"] == "dimension"]
    assert dimension and all(s["target"].startswith("field:") for s in dimension)
    ModelContent.model_validate({k: v for k, v in result["items"].items()})  # adoptable as a draft


def test_forms_are_normalised_and_unknown_things_stay_invalid() -> None:
    raw: dict[str, Any] = {
        "attributes": [
            {"field_id": "field:" + POSITION, "role": "dimension"},
            {"field_id": str(uuid.uuid4()), "role": "dimension"},
            {"field_id": POSITION, "role": "nonsense"},
            "not an object",
        ],
        "metrics": [
            {
                "id": "empty_pos",
                "name": "空岗位",
                "type": "count",
                "filters": [{"field_id": POSITION, "op": "eq", "value": None}],
            },
            {
                "id": "bad_gt",
                "name": "错误",
                "type": "count",
                "filters": [{"field_id": POSITION, "op": "gt", "value": None}],
            },
            {
                "id": "ok",
                "name": "好",
                "type": "count_distinct",
                "measure_field_id": "field:" + POSITION,
            },
        ],
        "synonyms": [
            {"term": "岗位", "target_kind": "dimension", "target": POSITION},
            {"term": "岗", "target_kind": "dimension", "target": "position"},
            {"term": "量", "target_kind": "metric", "target": "ghost"},
        ],
        "examples": [
            {
                "id": "q1",
                "question": "按岗位",
                "expected": {"metrics": ["ok"], "group_by": [POSITION]},
            },
            {
                "id": "q2",
                "question": "按名称",
                "expected": {"metrics": ["ok"], "group_by": ["position"]},
            },
            {"id": "q3", "question": "未知指标", "expected": {"metrics": ["ghost"]}},
        ],
    }
    result = validate_items(raw, FIELD_IDS)
    items = result["items"]
    assert [a["field_id"] for a in items["attributes"]] == [POSITION]
    assert [m["id"] for m in items["metrics"]] == ["empty_pos", "ok"]
    assert items["metrics"][0]["filters"][0] == {
        "field_id": POSITION,
        "op": "is_null",
        "value": None,
    }
    assert items["metrics"][1]["measure_field_id"] == POSITION
    assert [s["term"] for s in items["synonyms"]] == ["岗位"] and items["synonyms"][0][
        "target"
    ] == "field:" + POSITION
    assert [e["id"] for e in items["examples"]] == ["q1"] and items["examples"][0]["expected"][
        "group_by"
    ] == ["field:" + POSITION]
    reasons = {(i["kind"], i["index"]): " ".join(i["errors"]) for i in result["invalid"]}
    assert "unknown_field" in reasons[("attributes", 1)] and "role" in reasons[("attributes", 2)]
    assert ("attributes", 3) in reasons and "operator_requires_a_value" in reasons[("metrics", 1)]
    assert (
        "unknown_dimension" in reasons[("synonyms", 1)]
        and "unknown_metric" in reasons[("synonyms", 2)]
    )
    assert (
        "unknown_dimension" in reasons[("examples", 1)]
        and "unknown_metric" in reasons[("examples", 2)]
    )


def test_a_reply_that_is_not_an_object_or_has_a_bad_list_is_reported() -> None:
    assert validate_items([], FIELD_IDS)["invalid"][0]["errors"] == ["not_an_object"]
    result = validate_items({"metrics": "nope"}, FIELD_IDS)
    assert result["invalid"] == [
        {"kind": "metrics", "index": 0, "item": None, "errors": ["not_a_list"]}
    ]
    assert all(not items for items in result["items"].values())


# -- the null operators, end to end ------------------------------------------------------------
def test_null_operators_take_no_value_and_the_others_need_one() -> None:
    assert Filter(field="status", op="is_null").value is None
    assert Filter(field="status", op="is_not_null", value=None).op == "is_not_null"
    with pytest.raises(ValidationError):
        Filter(field="status", op="is_null", value="x")
    with pytest.raises(ValidationError):
        Filter(field="status", op="eq")
    with pytest.raises(ValidationError):
        Filter(field="status", op="in", value=None)
    assert MetricFilter(field_id="f", op="is_not_null").value is None
    with pytest.raises(ValidationError):
        MetricFilter(field_id="f", op="ne")
    assert (
        ProcessQuery.model_validate(
            {"metrics": ["instance_count"], "filters": [{"field": "status", "op": "is_not_null"}]}
        )
        .filters[0]
        .value
        is None
    )


def test_null_filters_render_through_the_same_safe_path() -> None:
    analytics = ProcessAnalytics("dsn", resolver())
    field = FieldDef("f_day", "d1", "date", "日期")
    text = FieldDef("f_note", "n1", "text", "备注")
    catalog = BusinessCatalog(BUSINESS, (), (field, text), {}, {})
    by_field = {f.field_id: f for f in catalog.fields}
    visible = frozenset({"d1", "n1"})
    assert (
        analytics._where(Filter(field="field:n1", op="is_null"), catalog, by_field, visible)
        == "{{ Dimension('instance__f_note') }} IS NULL"
    )
    assert (
        analytics._where(Filter(field="field:d1", op="is_not_null"), catalog, by_field, visible)
        == "{{ TimeDimension('instance__f_day', 'day') }} IS NOT NULL"
    )
    assert analytics._where(
        Filter(field="status", op="is_not_null"), catalog, by_field, visible
    ).endswith("IS NOT NULL")
    with pytest.raises(AnalyticsError) as hidden:  # visibility still applies to a null check
        analytics._where(Filter(field="field:n1", op="is_null"), catalog, by_field, frozenset())
    assert hidden.value.code == "field_not_visible"


def test_a_business_metric_with_a_null_filter_compiles_in_metricflow() -> None:
    from metricflow.engine.metricflow_engine import MetricFlowQueryRequest

    business = uuid.uuid4()
    fields = [FieldDef("f_day", "d1", "date", "日期")]
    metric = BusinessMetric.model_validate(
        {
            "id": "planned",
            "name": "已计划",
            "type": "count",
            "filters": [{"field_id": "d1", "op": "is_not_null"}],
        }
    )
    engine = build_engine(business, fields, ModelContent(metrics=[metric]))
    request = MetricFlowQueryRequest.create(metric_names=["bm_planned"])
    assert "IS NOT NULL" in str(engine.explain(request).sql_statement.sql)


def test_the_tool_schema_offers_the_null_operators_without_a_required_value() -> None:
    declared = analytics_tools(((str(BUSINESS), "测试业务", (), (("f1", "金额"),)),))
    item = declared[0]["parameters"]["properties"]["filters"]["items"]
    assert {"is_null", "is_not_null"} <= set(item["properties"]["op"]["enum"])
    assert item["required"] == ["field", "op"]


def test_the_draft_request_embeds_the_schema_generated_from_the_models() -> None:
    context = draft_context([{"field_id": "f", "name": "金额", "type": "decimal"}])
    proposal_schema: Any = context["proposal_schema"]
    schema = json.dumps(proposal_schema, ensure_ascii=False)
    for expected in ("is_not_null", "is_null", "field:<字段ID>", "UUID", "operator"):
        assert expected in schema or expected == "operator"
    assert "field:<字段ID>" in schema and "不加前缀" in schema
    assert set(proposal_schema["properties"]) == {
        "attributes",
        "metrics",
        "synonyms",
        "examples",
    }
    task = str(context["task"])
    assert "proposal_schema" in task and "attributes (field_id" not in task  # no hand-written shape


# -- the worker offers valid items and lists invalid ones ---------------------------------------
@pytest.mark.skipif(ADMIN is None, reason="test DB required")
def test_the_worker_offers_valid_items_and_lists_invalid_ones(stack: Any) -> None:  # noqa: F811
    from test_process_analytics_model import FakePort, Lifecycle, Requests, make_worker

    from agent_platform_api.analytics import model_api

    reply = {
        **RAW,
        "examples": [
            *RAW["examples"],
            {
                "id": "bad",
                "question": "未知字段",
                "expected": {"metrics": ["applications"], "group_by": ["position"]},
            },
        ],
    }

    class Port(FakePort):
        def draft(self, dictionary: list[dict[str, Any]], context: Any = None) -> dict[str, Any]:
            return reply

    life = Lifecycle(stack, Port())
    requests = Requests(life)
    queued = requests.call(model_api.propose, BUSINESS, requests.request, requests.access)
    worker = make_worker(life)
    worker._dictionary = lambda _b: [{"field_id": identity} for identity in sorted(FIELD_IDS)]
    assert worker.run_once(1) == 1
    done = model_api.read_proposal(
        BUSINESS, uuid.UUID(queued["id"]), requests.request, requests.access
    )
    assert done["state"] == "completed" and "invalid" not in done["items"]
    assert [len(done["items"][k]) for k in ("attributes", "metrics", "synonyms", "examples")] == [
        14,
        5,
        7,
        5,
    ]
    assert [(i["kind"], i["index"]) for i in done["invalid"]] == [("examples", 5)]
    assert "unknown_dimension" in done["invalid"][0]["errors"][0]

    # nothing valid at all fails the request and keeps the reply for diagnosis
    class Empty(FakePort):
        def draft(self, dictionary: list[dict[str, Any]], context: Any = None) -> dict[str, Any]:
            return {"metrics": [{"id": "x"}]}

    life.port = Empty()
    second = requests.call(model_api.propose, BUSINESS, requests.request, requests.access)
    make_worker(life).run_once(1)
    failed = model_api.read_proposal(
        BUSINESS, uuid.UUID(second["id"]), requests.request, requests.access
    )
    assert failed["state"] == "failed" and failed["error_code"] == "proposal_invalid"
    assert failed["raw_output"] == {"metrics": [{"id": "x"}]} and failed["validation_errors"][
        0
    ].startswith("metrics.0:")
    _ = dt
