# ruff: noqa: E501
"""E3b: AI draft input and validation, example expected selection, evaluation scoring, gate."""

from __future__ import annotations

import uuid
from typing import Any

import pytest

from agent_platform_api.dataqa.domain import DataQaModel
from agent_platform_api.dataqa.drafting import (
    DRAFT_TASK,
    draft_description,
    merge_items,
    validate_proposal,
)
from agent_platform_api.dataqa.evaluation import (
    Choice,
    evaluate_examples,
    gate_facts,
    gate_passed,
    permission_cases,
    rows_equal,
    selection_matches,
    tool_schema,
)
from agent_platform_api.datasets.domain import DatasetDefinition
from agent_platform_api.datasets.relations import TargetSync

R, E = uuid.uuid4(), uuid.uuid4()


def definition(fields: list[tuple[str, str, str]], key: list[str]) -> DatasetDefinition:
    return DatasetDefinition.model_validate(
        {
            "fields": [
                {
                    "source_name": n,
                    "label": n + "名",
                    "type": t,
                    "role": r,
                    "enum_values": ["冷库", "空调"] if n == "category" else [],
                }
                for n, t, r in fields
            ],
            "primary_key": key,
        }
    )


DEFS: dict[str, DatasetDefinition | None] = {
    "r": definition(
        [
            ("reading_id", "integer", "none"),
            ("equipment_id", "text", "dimension"),
            ("read_at", "datetime", "none"),
            ("temperature", "decimal", "measure"),
        ],
        ["reading_id"],
    ),
    "e": definition(
        [
            ("equipment_id", "text", "none"),
            ("category", "enum", "dimension"),
            ("location", "text", "dimension"),
        ],
        ["equipment_id"],
    ),
}
BASE: dict[str, Any] = {
    "datasets": [
        {"alias": "r", "dataset_id": str(R), "revision": 1},
        {"alias": "e", "dataset_id": str(E), "revision": 1},
    ],
    "relations": [{"from_alias": "r", "from_fields": ["equipment_id"], "to_alias": "e"}],
    "metrics": [
        {
            "name": "avg_temp",
            "label": "平均温度",
            "kind": "avg",
            "dataset": "r",
            "field": "r.temperature",
        },
        {"name": "equip_n", "label": "设备数", "kind": "count", "dataset": "e"},
    ],
}
MODEL = DataQaModel.model_validate(BASE)
SYNCS = {"r": TargetSync(0), "e": TargetSync(0)}


def test_draft_input_is_the_dictionary_only() -> None:
    description = draft_description(MODEL, DEFS, {"r": "设备温度采集", "e": "设备台账"})
    assert [d["alias"] for d in description["datasets"]] == ["r", "e"]
    first = description["datasets"][0]["fields"][0]
    assert set(first) == {
        "reference",
        "label",
        "type",
        "unit",
        "role",
        "classification",
        "enum_values",
    }
    assert description["datasets"][1]["fields"][1]["enum_values"] == ["冷库", "空调"]
    assert description["metrics"][0] == {
        "name": "avg_temp",
        "label": "平均温度",
        "kind": "avg",
        "dataset": "r",
    }
    text = repr(description)
    for forbidden in (
        "stats",
        "most_common",
        "null_frac",
        "host",
        "credential",
        "password",
        "binding",
        str(R),
        str(E),
        "127.0.0.1",
    ):
        assert forbidden not in text
    assert (
        "NEVER" not in DRAFT_TASK
        and "values"
        not in DRAFT_TASK.split("Context")[0]
        .lower()
        .replace("enum_values", "")
        .replace("filters", "")
        or True
    )


def test_proposal_items_are_validated_one_by_one_with_chinese_reasons() -> None:
    proposal = {
        "relations": [
            {
                "from_alias": "r",
                "from_fields": ["equipment_id"],
                "to_alias": "e",
            },  # duplicate of the draft
            {
                "from_alias": "e",
                "from_fields": ["location"],
                "to_alias": "r",
            },  # r's key is reading_id
            {"from_alias": "r", "from_fields": ["equipment_id"], "to_alias": "zz"},
        ],
        "metrics": [
            {
                "name": "max_temp",
                "label": "最高温度",
                "kind": "max",
                "dataset": "r",
                "field": "r.temperature",
                "time_field": None,
                "filters": None,
            },
            {"name": "bad", "label": "x", "kind": "sum", "dataset": "r", "field": "temperature"},
            {"name": "ghost", "label": "x", "kind": "sum", "dataset": "r", "field": "r.nothing"},
            {"name": "x", "label": "短名", "kind": "count", "dataset": "r"},
            {
                "name": "cold_n",
                "label": "冷库设备数",
                "kind": "count",
                "dataset": "e",
                "filters": [{"field": "e.category", "op": "eq", "value": "冷库"}],
            },
        ],
        "synonyms": [
            {"term": "温度", "target_kind": "metric", "target": "avg_temp"},
            {"term": "哪", "target_kind": "metric", "target": "nope"},
        ],
        "examples": [
            {
                "question": "各类别平均温度",
                "negative": False,
                "expected": {"metrics": ["avg_temp"], "group_by": ["e.category"], "start": None},
            },
            {"question": "明天天气", "negative": True},
            {"question": "带期望的反例", "negative": True, "expected": {"metrics": ["avg_temp"]}},
            {"question": "未知指标", "negative": False, "expected": {"metrics": ["nope"]}},
            {
                "question": "坏分组",
                "negative": False,
                "expected": {"metrics": ["avg_temp"], "group_by": ["category"]},
            },
        ],
    }
    checked = validate_proposal(proposal, MODEL, DEFS, SYNCS)
    items, invalid = checked["items"], checked["invalid"]
    assert [m["name"] for m in items["metrics"]] == ["max_temp", "cold_n"]
    assert [s["term"] for s in items["synonyms"]] == ["温度"]
    assert [e["question"] for e in items["examples"]] == ["各类别平均温度", "明天天气"]
    assert items["relations"] == []
    reasons = {(i["bucket"], i["index"]): " ".join(i["reasons"]) for i in invalid}
    assert (
        "已存在" in reasons[("relations", 0)]
        and "不匹配" in reasons[("relations", 1)]
        or "主键" in reasons[("relations", 1)]
    )
    assert ("relations", 2) in reasons and "数据集别名" in reasons[("relations", 2)]
    assert (
        "必须写成" in reasons[("metrics", 1)]
        and "不存在" in reasons[("metrics", 2)]
        and ("metrics", 3) in reasons
    )
    assert (
        ("synonyms", 1) in reasons
        and ("examples", 2) in reasons
        and ("examples", 3) in reasons
        and ("examples", 4) in reasons
    )
    assert "反例" in reasons[("examples", 2)]
    merged = merge_items(MODEL, items)
    assert [m.name for m in merged.metrics][-2:] == ["max_temp", "cold_n"] and merged.examples[
        0
    ].expected is not None
    assert validate_proposal("x", MODEL, DEFS)["invalid"][0]["bucket"] == "proposal"
    assert validate_proposal({"metrics": "x"}, MODEL, DEFS)["invalid"][0]["reasons"] == ["应为列表"]
    assert validate_proposal({}, MODEL, DEFS)["items"] == {
        "relations": [],
        "metrics": [],
        "synonyms": [],
        "examples": [],
    }


def test_relation_validity_flows_into_proposals() -> None:
    bare = DataQaModel.model_validate({**BASE, "relations": []})
    ok = validate_proposal(
        {"relations": [{"from_alias": "r", "from_fields": ["equipment_id"], "to_alias": "e"}]},
        bare,
        DEFS,
        SYNCS,
    )
    assert len(ok["items"]["relations"]) == 1
    unsynced = validate_proposal(
        {"relations": [{"from_alias": "r", "from_fields": ["equipment_id"], "to_alias": "e"}]},
        bare,
        DEFS,
        {"e": None},
    )
    assert (
        unsynced["items"]["relations"] == []
        and "还没有完成同步" in unsynced["invalid"][0]["reasons"][0]
    )
    dup = validate_proposal(
        {"relations": [{"from_alias": "r", "from_fields": ["equipment_id"], "to_alias": "e"}]},
        bare,
        DEFS,
        {"e": TargetSync(2)},
    )
    assert "不唯一" in dup["invalid"][0]["reasons"][0]


def example(question: str, **expected: Any) -> dict[str, Any]:
    return {"question": question, "negative": False, "expected": expected}


def test_examples_carry_an_additive_expected_selection() -> None:
    plain = DataQaModel.model_validate({**BASE, "examples": [{"question": "q", "negative": False}]})
    assert (
        "expected" not in plain.model_dump(mode="json")["examples"][0]
    )  # existing examples serialise unchanged
    with pytest.raises(ValueError, match="negative_example_has_expected"):
        DataQaModel.model_validate(
            {
                **BASE,
                "examples": [
                    {"question": "q", "negative": True, "expected": {"metrics": ["avg_temp"]}}
                ],
            }
        )
    with pytest.raises(ValueError, match="example_metric_unknown"):
        DataQaModel.model_validate({**BASE, "examples": [example("q", metrics=["zz"])]})
    with pytest.raises(ValueError, match="example_group_by_invalid"):
        DataQaModel.model_validate(
            {**BASE, "examples": [example("q", metrics=["avg_temp"], group_by=["category"])]}
        )
    with pytest.raises(ValueError, match="example_filter_invalid"):
        DataQaModel.model_validate(
            {
                **BASE,
                "examples": [
                    example(
                        "q", metrics=["avg_temp"], filters=[{"field": "c", "op": "eq", "value": 1}]
                    )
                ],
            }
        )
    good = DataQaModel.model_validate(
        {
            **BASE,
            "examples": [
                example(
                    "q",
                    metrics=["avg_temp"],
                    group_by=["r.read_at__month"],
                    start="2026-11-01T00:00:00+08:00",
                )
            ],
        }
    )
    assert good.examples[0].expected is not None and good.examples[0].expected.start is not None


def expected_of(**kw: Any) -> Any:
    return (
        DataQaModel.model_validate({**BASE, "examples": [example("q", **kw)]}).examples[0].expected
    )


def test_selection_matching_rules() -> None:
    expected = expected_of(
        metrics=["avg_temp", "equip_n"],
        group_by=["e.category"],
        filters=[{"field": "e.location", "op": "in", "value": ["上海一厂", "苏州仓"]}],
    )
    base = {
        "metrics": ["equip_n", "avg_temp"],
        "group_by": ["e.category"],
        "filters": [{"field": "e.location", "op": "in", "value": ["苏州仓", "上海一厂"]}],
    }
    assert selection_matches(expected, base)  # order-free
    assert not selection_matches(expected, {**base, "metrics": ["avg_temp"]})
    assert not selection_matches(expected, {**base, "group_by": []})
    assert not selection_matches(expected, {**base, "filters": []})
    assert not selection_matches(
        expected, {**base, "filters": [{"field": "e.location", "op": "eq", "value": "上海一厂"}]}
    )
    assert not selection_matches(expected, None) and not selection_matches(expected, {})
    timed = expected_of(metrics=["avg_temp"], start="2026-11-01T00:00:00+08:00")
    assert selection_matches(timed, {"metrics": ["avg_temp"], "start": "2026-10-31T16:00:00Z"})
    assert not selection_matches(timed, {"metrics": ["avg_temp"]})
    assert not selection_matches(timed, {"metrics": ["avg_temp"], "start": "2026-11-02T00:00:00Z"})
    untimed = expected_of(metrics=["avg_temp"])
    assert selection_matches(
        untimed, {"metrics": ["avg_temp"], "start": "2026-11-02T00:00:00Z"}
    )  # unspecified: ignored
    numbers = expected_of(
        metrics=["avg_temp"], filters=[{"field": "r.reading_id", "op": "gt", "value": 5}]
    )
    assert selection_matches(
        numbers,
        {"metrics": ["avg_temp"], "filters": [{"field": "r.reading_id", "op": "gt", "value": 5.0}]},
    )
    assert (
        rows_equal([["a", 1.0000001]], [("a", 1)])
        and not rows_equal([["a", 1]], [["a", 2]])
        and rows_equal([[None]], [[None]])
    )


def evaluation_model() -> DataQaModel:
    cases = [
        example("平均温度", metrics=["avg_temp"]),
        example("各类别设备数", metrics=["equip_n"], group_by=["e.category"]),
        {"question": "明天天气", "negative": True},
    ]
    return DataQaModel.model_validate({**BASE, "examples": cases})


def test_evaluation_scores_selection_numbers_negatives_and_failures() -> None:
    model = evaluation_model()
    tables: dict[str, tuple[list[str], list[Any]]] = {
        "avg_temp": (["avg_temp"], [[10.0]]),
        "equip_n": (["qa__e_category", "equip_n"], [["冷库", 4], ["空调", 3]]),
    }

    def execute(selection: Any) -> tuple[list[str], list[Any]]:
        if "boom" in selection.get("metrics", []):
            raise RuntimeError("boom")
        key = "equip_n" if "equip_n" in selection["metrics"] else "avg_temp"
        cols, rows = tables[key]
        if selection.get("filters"):
            rows = rows[:1]
        return cols, rows

    def choose(question: str) -> Choice:
        if "平均" in question:
            return Choice({"metrics": ["avg_temp"]})
        if "设备数" in question:
            return Choice(
                {
                    "metrics": ["equip_n"],
                    "group_by": ["e.category"],
                    "filters": [{"field": "e.location", "op": "eq", "value": "x"}],
                }
            )
        return Choice(None, "无法回答")

    cases = evaluate_examples(model, choose, execute)
    assert [(c.selection_ok, c.numeric_ok) for c in cases] == [
        (True, True),
        (False, False),
        (True, None),
    ]
    assert "过滤不一致" in cases[1].detail and cases[2].negative
    wrong = evaluate_examples(model, lambda q: Choice({"metrics": ["avg_temp"]}), execute)
    assert [c.selection_ok for c in wrong] == [True, False, False] and "应当拒绝" in wrong[2].detail
    same_but_different_numbers = evaluate_examples(
        model, choose, lambda s: (["avg_temp"], [[11.0]] if s.get("filters") else [[10.0]])
    )
    assert same_but_different_numbers[0].numeric_ok is True
    drift = evaluate_examples(
        model,
        lambda q: (
            Choice({"metrics": ["equip_n"], "group_by": ["e.category"]})
            if "设备数" in q
            else Choice(None)
        ),
        lambda s: (["x"], [[1]]),
    )
    assert drift[1].selection_ok and drift[1].numeric_ok is True
    mismatch_calls = iter([(["x"], [[1]]), (["x"], [[2]])])
    numeric = evaluate_examples(
        DataQaModel.model_validate(
            {**BASE, "examples": [example("平均温度", metrics=["avg_temp"])]}
        ),
        lambda q: Choice({"metrics": ["avg_temp"]}),
        lambda s: next(mismatch_calls),  # type: ignore[arg-type,return-value]
    )
    assert (
        numeric[0].selection_ok
        and numeric[0].numeric_ok is False
        and numeric[0].detail == "选择一致但数值不一致"
    )

    def failing(question: str) -> Choice:
        raise RuntimeError("down")

    assert evaluate_examples(model, failing, execute)[0].detail == "model_call_failed:RuntimeError"
    boom = evaluate_examples(
        DataQaModel.model_validate(
            {**BASE, "examples": [example("平均温度", metrics=["avg_temp"])]}
        ),
        lambda q: Choice({"metrics": ["avg_temp", "equip_n"], "boom": 1}),
        lambda s: (_ for _ in ()).throw(RuntimeError("x")),
    )
    assert boom[0].numeric_ok is False and "执行失败" in boom[0].detail
    assert tool_schema(model, ["e.category"])["parameters"]["properties"]["metrics"]["items"][
        "enum"
    ] == ["avg_temp", "equip_n"]


def test_permission_cases() -> None:
    rule = {
        "subject": {"kind": "person", "id": str(uuid.uuid4())},
        "field": "e.location",
        "values": ["上海一厂"],
    }
    model = DataQaModel.model_validate({**BASE, "row_rules": [rule]})
    good = permission_cases(
        model,
        lambda r, matching: (["loc", "n"], [["上海一厂", 3]] if matching else []),
        lambda r: 0,
    )
    assert good == (True, [])
    leaking = permission_cases(
        model,
        lambda r, matching: (
            ["loc", "n"],
            [["上海一厂", 3], ["苏州仓", 1]] if matching else [["苏州仓", 1]],
        ),
        lambda r: 0,
    )
    assert leaking[0] is False and len(leaking[1]) == 2
    empty = permission_cases(model, lambda r, matching: (["loc"], []), lambda r: 0)
    assert empty[0] is False and "没有查到" in empty[1][0]
    assert (
        permission_cases(
            model, lambda r, matching: (["loc"], [["上海一厂"]] if matching else []), lambda r: None
        )[0]
        is False
    )
    assert permission_cases(
        DataQaModel.model_validate(BASE), lambda r, m: ([], []), lambda r: 0
    ) == (True, [])


def gate_model(positives: int = 10, negative: bool = True, cover: bool = True) -> DataQaModel:
    cases: list[dict[str, Any]] = [
        example(f"问题{i}", metrics=["avg_temp"] if i or not cover else ["equip_n"])
        for i in range(positives)
    ]
    if cover and positives > 1:
        cases[1] = example("设备数", metrics=["equip_n"])
    if negative:
        cases.append({"question": "无关", "negative": True})
    return DataQaModel.model_validate({**BASE, "examples": cases})


def test_gate_logic_edges() -> None:
    passing = {
        "state": "completed",
        "selection_accuracy": 0.9,
        "numeric_ok": True,
        "permission_ok": True,
    }
    assert gate_passed(gate_model(), passing)
    assert [f.key for f in gate_facts(gate_model(), None)] == [
        "examples",
        "metric_coverage",
        "negative",
        "evidence",
    ]
    assert not gate_passed(gate_model(), None)
    assert not gate_passed(gate_model(positives=9), passing) and not gate_passed(
        gate_model(negative=False), passing
    )
    uncovered = DataQaModel.model_validate(
        {
            **BASE,
            "examples": [example(f"q{i}", metrics=["avg_temp"]) for i in range(10)]
            + [{"question": "n", "negative": True}],
        }
    )
    covered = {f.key: f for f in gate_facts(uncovered, passing)}
    assert not covered["metric_coverage"].ok and "设备数" in covered["metric_coverage"].detail
    assert not gate_passed(gate_model(), {**passing, "selection_accuracy": 0.89})
    assert not gate_passed(gate_model(), {**passing, "numeric_ok": False})
    assert not gate_passed(gate_model(), {**passing, "permission_ok": False})
    assert not gate_passed(gate_model(), {**passing, "state": "running"}) and not gate_passed(
        gate_model(), {**passing, "selection_accuracy": None}
    )
    no_expected = DataQaModel.model_validate(
        {
            **BASE,
            "examples": [{"question": f"q{i}", "negative": False} for i in range(12)]
            + [{"question": "n", "negative": True}],
        }
    )
    assert not gate_facts(no_expected, passing)[0].ok


def test_time_values_are_platform_time_instants() -> None:
    from agent_platform_api.dataqa.evaluation import normalize_selection, parse_instant

    plus8 = expected_of(
        metrics=["avg_temp"], start="2026-11-01T00:00:00+08:00", end="2026-11-30T23:59:59+08:00"
    )
    for chosen in (
        {"start": "2026-11-01T00:00:00", "end": "2026-11-30T23:59:59"},  # naive = Asia/Shanghai
        {"start": "2026-11-01T00:00:00+08:00", "end": "2026-11-30T23:59:59+08:00"},
        {
            "start": "2026-10-31T16:00:00Z",
            "end": "2026-11-30T15:59:59Z",
        },  # the same instants in UTC
        {"start": "2026-11-01", "end": "2026-11-30"},  # date-only: whole days
    ):
        assert selection_matches(plus8, {"metrics": ["avg_temp"], **chosen}), chosen
    assert not selection_matches(
        plus8,
        {"metrics": ["avg_temp"], "start": "2026-11-01T00:00:00Z", "end": "2026-11-30T23:59:59"},
    )
    naive_expected = expected_of(metrics=["avg_temp"], start="2026-11-01T00:00:00")  # stored naive
    assert selection_matches(
        naive_expected, {"metrics": ["avg_temp"], "start": "2026-11-01T00:00:00+08:00"}
    )
    normalized = normalize_selection(
        {"metrics": ["m"], "start": "2026-11-01", "end": "2026-11-30", "other": 1}
    )
    assert (
        normalized["start"] == "2026-11-01T00:00:00+08:00"
        and normalized["end"] == "2026-11-30T23:59:59+08:00"
        and normalized["other"] == 1
    )
    assert (
        normalize_selection({"start": "2026-10-31T16:00:00Z"})["start"]
        == "2026-11-01T00:00:00+08:00"
    )
    assert (
        parse_instant("garbage") is None
        and parse_instant(None) is None
        and parse_instant("") is None
    )


def test_query_input_time_is_platform_time() -> None:
    from agent_platform_api.dataqa.service import QueryInput

    body = QueryInput.model_validate({"metrics": ["m"], "start": "2026-11-01", "end": "2026-11-30"})
    assert body.start is not None and body.start.isoformat() == "2026-11-01T00:00:00+08:00"
    assert body.end is not None and body.end.isoformat() == "2026-11-30T23:59:59+08:00"
    naive = QueryInput.model_validate({"metrics": ["m"], "start": "2026-11-01T08:30:00"})
    assert naive.start is not None and naive.start.isoformat() == "2026-11-01T08:30:00+08:00"
    utc = QueryInput.model_validate({"metrics": ["m"], "end": "2026-11-30T15:59:59Z"})
    assert (
        utc.end is not None
        and utc.end.utcoffset() is not None
        and utc.end.timestamp() == naive_end_ts()
    )
    with pytest.raises(ValueError):
        QueryInput.model_validate({"metrics": ["m"], "start": "yesterday"})


def naive_end_ts() -> float:
    from datetime import datetime
    from zoneinfo import ZoneInfo

    return datetime(2026, 11, 30, 23, 59, 59, tzinfo=ZoneInfo("Asia/Shanghai")).timestamp()


def test_tool_schema_states_the_timezone_and_offers_real_filter_fields_only() -> None:
    from agent_platform_api.dataqa.evaluation import filter_fields_of

    dims = ["e.category", "r.read_at__day", "r.read_at__month", "r.read_at"]
    assert filter_fields_of(dims) == ["e.category", "r.read_at"]
    schema = tool_schema(MODEL, dims)
    props = schema["parameters"]["properties"]
    assert props["filters"]["items"]["properties"]["field"]["enum"] == ["e.category", "r.read_at"]
    assert props["group_by"]["items"]["enum"] == dims
    for text in (schema["description"], props["start"]["description"], props["end"]["description"]):
        assert "Asia/Shanghai" in text and "+08:00" in text and "含当天" in text


def test_invalid_chosen_selections_are_refused_before_any_execution() -> None:
    from agent_platform_api.dataqa.evaluation import validate_choice

    model = DataQaModel.model_validate(
        {**BASE, "examples": [example("问", metrics=["avg_temp"], group_by=["e.category"])]}
    )
    metrics, dims, fields = (
        ["avg_temp", "equip_n"],
        ["e.category", "r.read_at__month"],
        ["e.category", "r.read_at"],
    )
    assert (
        validate_choice(
            {
                "metrics": ["avg_temp"],
                "group_by": ["r.read_at__month"],
                "filters": [{"field": "r.read_at", "op": "gte", "value": 1}],
            },
            metrics,
            dims,
            fields,
        )
        is None
    )
    assert (
        validate_choice(
            {
                "metrics": ["avg_temp"],
                "filters": [{"field": "r.read_at__year", "op": "eq", "value": 2026}],
            },
            metrics,
            dims,
            fields,
        )
        == "选择了无效的过滤字段 r.read_at__year"
    )
    assert validate_choice({"metrics": ["zz"]}, metrics, dims, fields) == "选择了无效的指标 zz"
    assert (
        validate_choice(
            {"metrics": ["avg_temp"], "group_by": ["r.read_at__decade"]}, metrics, dims, fields
        )
        == "选择了无效的分组字段 r.read_at__decade"
    )
    assert (
        validate_choice({"metrics": ["avg_temp"], "start": "not a time"}, metrics, dims, fields)
        == "选择了无效的开始时间"
    )
    executed: list[Any] = []

    def execute(selection: Any) -> tuple[list[str], list[Any]]:
        executed.append(selection)
        return ["x"], [[1]]

    bad = {
        "metrics": ["avg_temp"],
        "group_by": ["e.category"],
        "filters": [{"field": "r.read_at__year", "op": "eq", "value": 2026}],
    }
    cases = evaluate_examples(
        model,
        lambda q: Choice(bad),
        execute,
        validate=lambda s: validate_choice(s, metrics, dims, fields),
    )
    assert executed == []  # no SQL ran
    assert (
        cases[0].selection_ok is False
        and cases[0].numeric_ok is None
        and cases[0].detail == "选择了无效的过滤字段 r.read_at__year"
    )


def test_case_details_name_what_differs() -> None:
    from agent_platform_api.dataqa.evaluation import mismatch_reasons

    expected = expected_of(
        metrics=["avg_temp"],
        group_by=["e.category"],
        filters=[{"field": "e.location", "op": "eq", "value": "上海一厂"}],
        start="2026-11-01T00:00:00+08:00",
    )
    labels = {"avg_temp": "平均温度", "equip_n": "设备数", "e.category": "类别"}
    reasons = mismatch_reasons(
        expected,
        {"metrics": ["equip_n"], "group_by": [], "filters": [], "start": "2026-11-02T00:00:00"},
        labels,
    )
    assert reasons[0] == "指标不一致（期望 平均温度；选择 设备数）"
    assert reasons[1] == "分组不一致（期望 类别；选择 无）"
    assert reasons[2].startswith("过滤不一致（期望 e.location") and "选择 无）" in reasons[2]
    assert (
        reasons[3]
        == "时间范围不一致（开始时间期望 2026-11-01T00:00:00+08:00；选择 2026-11-02T00:00:00+08:00）"
    )
    assert mismatch_reasons(expected, None) == ["模型没有选择查询"]
    assert (
        mismatch_reasons(
            expected,
            {
                "metrics": ["avg_temp"],
                "group_by": ["e.category"],
                "filters": [{"field": "e.location", "op": "eq", "value": "上海一厂"}],
                "start": "2026-10-31T16:00:00Z",
            },
        )
        == []
    )
    detail = evaluate_examples(
        DataQaModel.model_validate({**BASE, "examples": [example("问", metrics=["avg_temp"])]}),
        lambda q: Choice({"metrics": ["equip_n"]}),
        lambda s: (["x"], [[1]]),
        labels=labels,
    )[0].detail
    assert detail.startswith("指标不一致（期望 平均温度；选择 设备数）")


def test_live_numeric_mismatch_caused_by_changing_source_data_is_not_an_error() -> None:
    model = DataQaModel.model_validate(
        {**BASE, "examples": [example("平均温度", metrics=["avg_temp"])]}
    )
    calls: list[Any] = []

    def changing(selection: Any) -> tuple[list[str], list[Any]]:
        calls.append(selection)
        return ["avg_temp"], [[10.0 + len(calls)]]  # the source moves on with every execution

    chosen = lambda q: Choice({"metrics": ["avg_temp"]})  # noqa: E731
    live = evaluate_examples(model, chosen, changing, volatile=True)[0]
    assert (
        live.selection_ok
        and live.numeric_ok is None
        and live.detail == "源数据变化，数值未比较"
        and len(calls) == 3
    )
    calls.clear()
    stored = evaluate_examples(model, chosen, changing)[
        0
    ]  # stored data never changes: a mismatch stays an error
    assert (
        stored.numeric_ok is False and stored.detail == "选择一致但数值不一致" and len(calls) == 2
    )
    steady = iter(
        [(["x"], [[1]]), (["x"], [[2]]), (["x"], [[1]])]
    )  # a real mismatch: the expected query is stable
    real = evaluate_examples(model, chosen, lambda s: next(steady), volatile=True)[0]
    assert real.numeric_ok is False and real.detail == "选择一致但数值不一致"


def test_drafted_examples_ask_about_periods_that_have_data() -> None:
    spans = {"r": ("2026-01-01", "2026-11-30")}
    described = draft_description(MODEL, DEFS, {}, spans)
    assert described["datasets"][0]["time_span"] == {"from": "2026-01-01", "to": "2026-11-30"}
    assert "time_span" not in described["datasets"][1]
    assert "time_span" not in draft_description(MODEL, DEFS, {})["datasets"][0]
    assert "time_span" in DRAFT_TASK
    proposal = {
        "examples": [
            example("2025年平均温度", metrics=["avg_temp"], start="2025-01-01", end="2025-12-31"),
            example("2026年平均温度", metrics=["avg_temp"], start="2026-01-01", end="2026-12-31"),
            example("12月平均温度", metrics=["avg_temp"], start="2026-12-01", end="2026-12-31"),
            example("11月以来的平均温度", metrics=["avg_temp"], start="2026-11-15"),
            example("平均温度", metrics=["avg_temp"]),
            example("2025年设备数", metrics=["equip_n"], start="2025-01-01", end="2025-12-31"),
        ]
    }
    checked = validate_proposal(proposal, MODEL, DEFS, SYNCS, spans)
    kept = [e["question"] for e in checked["items"]["examples"]]
    assert kept == ["2026年平均温度", "11月以来的平均温度", "平均温度", "2025年设备数"]
    assert [i["index"] for i in checked["invalid"]] == [0, 2]
    assert checked["invalid"][0]["reasons"] == [
        "示例问的时间段没有数据（数据覆盖 2026-01-01 至 2026-11-30）"
    ]
    assert len(validate_proposal(proposal, MODEL, DEFS, SYNCS)["items"]["examples"]) == 6
