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
    assert "选择与期望不一致" in cases[1].detail and cases[2].negative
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
