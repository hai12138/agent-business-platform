# ruff: noqa: E501
"""准确性测试 of a frozen 问数 model version: selection correctness, numeric consistency,
negatives, permission cases and the publish gate."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from .domain import DataQaModel, ExpectedSelection, RowRule

ACCURACY_THRESHOLD = 0.9
MIN_POSITIVE_EXAMPLES = 10
TOOL_NAME = "query_data_qa"


@dataclass(frozen=True)
class Choice:
    """What the model chose: a selection (tool call) or a decline with a short text."""

    selection: dict[str, Any] | None
    text: str = ""


@dataclass
class CaseResult:
    question: str
    negative: bool
    selection_ok: bool
    numeric_ok: bool | None
    detail: str = ""
    chosen: dict[str, Any] | None = None


@dataclass
class EvaluationOutcome:
    cases: list[CaseResult] = field(default_factory=list)
    permission_ok: bool = True
    permission_detail: list[str] = field(default_factory=list)

    @property
    def accuracy(self) -> float:
        return sum(c.selection_ok for c in self.cases) / len(self.cases) if self.cases else 0.0

    @property
    def numeric_ok(self) -> bool:
        return all(c.numeric_ok is not False for c in self.cases)


def tool_schema(model: DataQaModel, dimensions: Sequence[str]) -> dict[str, Any]:
    """The one tool the agent gets for this version: enums of its metrics / dimensions."""
    return {
        "name": TOOL_NAME,
        "parameters": {
            "type": "object",
            "properties": {
                "metrics": {"type": "array", "items": {"enum": [m.name for m in model.metrics]}},
                "group_by": {"type": "array", "items": {"enum": list(dimensions)}},
                "filters": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "field": {"enum": list(dimensions)},
                            "op": {"enum": ["eq", "ne", "lt", "lte", "gt", "gte", "in"]},
                            "value": {},
                        },
                        "required": ["field", "op", "value"],
                    },
                },
                "start": {"type": "string"},
                "end": {"type": "string"},
            },
            "required": ["metrics"],
        },
    }


def _norm_value(value: Any) -> Any:
    if isinstance(value, list | tuple):
        return tuple(sorted(str(v) for v in value))
    if isinstance(value, bool):
        return value
    if isinstance(value, int | float | Decimal):
        return str(Decimal(str(value)).normalize())
    return str(value)


def _instant(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _filters(items: Any) -> list[tuple[Any, ...]]:
    found = []
    for item in items or ():
        data = (
            item
            if isinstance(item, dict)
            else {k: getattr(item, k, None) for k in ("field", "op", "value")}
        )
        found.append((str(data.get("field")), str(data.get("op")), _norm_value(data.get("value"))))
    return sorted(found, key=repr)


def selection_matches(expected: ExpectedSelection, chosen: Mapping[str, Any] | None) -> bool:
    """Metrics set, group-by set and filters equal; a time range only when expected sets one."""
    if not isinstance(chosen, Mapping):
        return False
    if set(map(str, chosen.get("metrics") or ())) != set(expected.metrics):
        return False
    if set(map(str, chosen.get("group_by") or ())) != set(expected.group_by):
        return False
    if _filters(chosen.get("filters")) != _filters(expected.filters):
        return False
    for key in ("start", "end"):
        wanted = getattr(expected, key)
        if wanted is not None and _instant(chosen.get(key)) != _instant(wanted):
            return False
    return True


def rows_equal(left: Sequence[Sequence[Any]], right: Sequence[Sequence[Any]]) -> bool:
    def cell(value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, int | float | Decimal) and not isinstance(value, bool):
            return round(float(value), 6)
        return str(value)

    def table(rows: Sequence[Sequence[Any]]) -> list[tuple[Any, ...]]:
        return sorted((tuple(cell(v) for v in row) for row in rows), key=repr)

    return table(left) == table(right)


Choose = Callable[[str], Choice]
Execute = Callable[[Mapping[str, Any]], tuple[list[str], list[Sequence[Any]]]]


def evaluate_examples(model: DataQaModel, choose: Choose, execute: Execute) -> list[CaseResult]:
    results: list[CaseResult] = []
    for example in model.examples:
        try:
            choice = choose(example.question)
        except Exception as error:  # noqa: BLE001 - the case fails, the run continues
            code = str(getattr(error, "code", None) or type(error).__name__)
            results.append(
                CaseResult(
                    example.question, example.negative, False, None, "model_call_failed:" + code
                )
            )
            continue
        if example.negative or example.expected is None:
            declined = choice.selection is None
            results.append(
                CaseResult(example.question, example.negative, declined if example.negative else False, None,
                           "" if declined or not example.negative else "应当拒绝回答，但模型选择了查询", choice.selection)
            )  # fmt: skip
            continue
        ok = selection_matches(example.expected, choice.selection)
        numeric: bool | None = None
        detail = "" if ok else "选择与期望不一致"
        if choice.selection is not None:
            expected_body = _selection_body(example.expected)
            try:
                expected_cols, expected_rows = execute(expected_body)
                chosen_cols, chosen_rows = execute(choice.selection)
                numeric = expected_cols == chosen_cols and rows_equal(expected_rows, chosen_rows)
            except Exception as error:  # noqa: BLE001
                numeric = False
                detail = (
                    (detail + "；" if detail else "")
                    + "执行失败："
                    + str(getattr(error, "code", type(error).__name__))
                )
        else:
            numeric = False
        if numeric is False and ok:
            detail = "选择一致但数值不一致"
        results.append(CaseResult(example.question, False, ok, numeric, detail, choice.selection))
    return results


def _selection_body(expected: ExpectedSelection) -> dict[str, Any]:
    body: dict[str, Any] = json.loads(expected.model_dump_json())
    return body


def permission_cases(
    model: DataQaModel,
    run: Callable[[RowRule, bool], tuple[list[str], list[Sequence[Any]]]],
    value_column: Callable[[RowRule], int | None],
) -> tuple[bool, list[str]]:
    """For each row rule: a matching caller gets only rows whose rule field is allowed, a
    non-matching caller gets no rows. `run(rule, matching)` executes as that synthetic caller;
    `value_column(rule)` is the result column holding the rule field."""
    details: list[str] = []
    for rule in model.row_rules:
        label = rule.field
        columns, rows = run(rule, True)
        position = value_column(rule)
        if position is None or any(row[position] not in rule.values for row in rows):
            details.append(f"{label}：匹配规则的人看到了规则之外的行")
        if not rows:
            details.append(f"{label}：匹配规则的人没有查到任何行")
        _, others = run(rule, False)
        if others:
            details.append(f"{label}：不匹配规则的人看到了行")
        del columns
    return (not details, details)


@dataclass(frozen=True)
class GateFact:
    key: str
    ok: bool
    detail: str


def gate_facts(model: DataQaModel, run: Mapping[str, Any] | None) -> list[GateFact]:
    """The publish gate of a version: example coverage, then accuracy evidence of that version."""
    positives = [e for e in model.examples if not e.negative and e.expected is not None]
    covered = {name for e in positives for name in (e.expected.metrics if e.expected else ())}
    missing = [m.label for m in model.metrics if m.name not in covered]
    facts = [
        GateFact("examples", len(positives) >= MIN_POSITIVE_EXAMPLES, f"带期望选择的正例 {len(positives)}/{MIN_POSITIVE_EXAMPLES}"),
        GateFact("metric_coverage", not missing, "每个指标至少 1 个正例" if not missing else "尚无正例的指标：" + "、".join(missing)),
        GateFact("negative", any(e.negative for e in model.examples), "至少 1 个反例"),
    ]  # fmt: skip
    finished = run is not None and run.get("state") == "completed"
    facts.append(
        GateFact(
            "evidence",
            finished,
            "已有该版本的准确性测试" if finished else "该版本还没有完成的准确性测试",
        )
    )
    if finished and run is not None:
        accuracy = run.get("selection_accuracy")
        facts.append(
            GateFact(
                "accuracy",
                accuracy is not None and accuracy >= ACCURACY_THRESHOLD,
                f"选择正确率 {0 if accuracy is None else round(accuracy * 100)}%（需 ≥ 90%）",
            )
        )
        facts.append(
            GateFact(
                "numeric",
                run.get("numeric_ok") is True,
                "数值一致" if run.get("numeric_ok") is True else "存在数值不一致",
            )
        )
        facts.append(
            GateFact(
                "permission",
                run.get("permission_ok") is True,
                "权限用例通过" if run.get("permission_ok") is True else "权限用例未通过",
            )
        )
    return facts


def gate_passed(model: DataQaModel, run: Mapping[str, Any] | None) -> bool:
    facts = gate_facts(model, run)
    return len(facts) == 7 and all(f.ok for f in facts)
