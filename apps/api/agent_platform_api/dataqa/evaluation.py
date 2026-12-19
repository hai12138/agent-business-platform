# ruff: noqa: E501
"""准确性测试 of a frozen 问数 model version: selection correctness, numeric consistency,
negatives, permission cases and the publish gate."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from .domain import DataQaModel, ExpectedSelection, RowRule

ACCURACY_THRESHOLD = 0.9
MIN_POSITIVE_EXAMPLES = 10
TOOL_NAME = "query_data_qa"
PLATFORM_TIMEZONE = "Asia/Shanghai"
TIME_RULE = "时间按 Asia/Shanghai（+08:00）解释；起止时间含当天；可只写日期；请使用 +08:00 偏移。"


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


def filter_fields_of(dimensions: Sequence[str]) -> list[str]:
    """Real fields a filter may use: offered dimensions without grain pseudo-fields."""
    found: list[str] = []
    for item in dimensions:
        base = item.partition("__")[0]
        if base not in found:
            found.append(base)
    return found


def is_grain_reference(reference: str) -> bool:
    return "__" in reference


def tool_schema(
    model: DataQaModel, dimensions: Sequence[str], filter_fields: Sequence[str] | None = None
) -> dict[str, Any]:
    """The one tool the agent gets for this version: enums of its metrics / dimensions. Filter
    fields are real fields only (no grain pseudo-fields); periods go through start / end."""
    fields = (
        list(filter_fields)
        if filter_fields is not None
        else sorted({d for d in dimensions if not is_grain_reference(d)})
    )
    return {
        "name": TOOL_NAME,
        "description": TIME_RULE,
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
                            "field": {"enum": fields},
                            "op": {"enum": ["eq", "ne", "lt", "lte", "gt", "gte", "in"]},
                            "value": {},
                        },
                        "required": ["field", "op", "value"],
                    },
                },
                "start": {"type": "string", "description": TIME_RULE},
                "end": {"type": "string", "description": TIME_RULE},
                "order_by": {
                    "type": "array",
                    "description": "排序：key 是已选的指标名或分组字段，direction 为 asc 或 desc",
                    "items": {
                        "type": "object",
                        "properties": {
                            "key": {"enum": [*(m.name for m in model.metrics), *dimensions]},
                            "direction": {"enum": ["asc", "desc"]},
                        },
                        "required": ["key"],
                    },
                },
                "top_n": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 100,
                    "description": "只返回排序后的前 N 行（如“前 10 名”）；需要同时给出 order_by",
                },
            },
            "required": ["metrics"],
        },
    }


def validate_choice(
    selection: Mapping[str, Any],
    metrics: Sequence[str],
    dimensions: Sequence[str],
    filter_fields: Sequence[str],
) -> str | None:
    """A Chinese reason when the chosen selection uses anything the tool did not offer."""
    for name in selection.get("metrics") or ():
        if str(name) not in metrics:
            return f"选择了无效的指标 {name}"
    for item in selection.get("group_by") or ():
        if str(item) not in dimensions:
            return f"选择了无效的分组字段 {item}"
    for condition in selection.get("filters") or ():
        field_name = str(condition.get("field")) if isinstance(condition, Mapping) else ""
        if field_name not in filter_fields:
            return f"选择了无效的过滤字段 {field_name}"
    asked = {
        *(str(n) for n in selection.get("metrics") or ()),
        *(str(g) for g in selection.get("group_by") or ()),
    }
    for item in selection.get("order_by") or ():
        key = str(item.get("key")) if isinstance(item, Mapping) else ""
        if key not in asked:
            return f"排序字段 {key} 必须是已选的指标或分组字段"
    if selection.get("top_n") and not selection.get("order_by"):
        return "前 N 名需要同时给出排序（order_by）"
    for key in ("start", "end"):
        if selection.get(key) and parse_instant(selection.get(key), key == "end") is None:
            return f"选择了无效的{'开始' if key == 'start' else '结束'}时间"
    return None


def _norm_value(value: Any) -> Any:
    if isinstance(value, list | tuple):
        return tuple(sorted(str(v) for v in value))
    if isinstance(value, bool):
        return value
    if isinstance(value, int | float | Decimal):
        return str(Decimal(str(value)).normalize())
    return str(value)


def parse_instant(value: Any, end: bool = False) -> datetime | None:
    """An aware instant: naive values and date-only values are platform time (Asia/Shanghai);
    a date-only end means the end of that day."""
    if value is None or value == "":
        return None
    zone = ZoneInfo(PLATFORM_TIMEZONE)
    if isinstance(value, datetime):
        parsed = value
    else:
        text = str(value).strip().replace("Z", "+00:00").replace("z", "+00:00")
        try:
            if len(text) == 10:
                day = date.fromisoformat(text)
                return datetime.combine(day, time(23, 59, 59) if end else time.min, tzinfo=zone)
            parsed = datetime.fromisoformat(text)
        except ValueError:
            return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=zone)


def normalize_selection(selection: Mapping[str, Any]) -> dict[str, Any]:
    """The selection with start / end as +08:00 ISO instants (unparseable values kept)."""
    body = dict(selection)
    for key in ("start", "end"):
        if body.get(key):
            parsed = parse_instant(body[key], key == "end")
            if parsed is not None:
                body[key] = parsed.astimezone(ZoneInfo(PLATFORM_TIMEZONE)).isoformat()
    return body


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


def _names(values: Any, labels: Mapping[str, str]) -> str:
    return "、".join(labels.get(str(v), str(v)) for v in sorted(map(str, values or ()))) or "无"


def _filter_text(items: Any) -> str:
    return "；".join(f"{f}{o}{v}" for f, o, v in _filters(items)) or "无"


def mismatch_reasons(
    expected: ExpectedSelection,
    chosen: Mapping[str, Any] | None,
    labels: Mapping[str, str] | None = None,
) -> list[str]:
    """Why a chosen selection differs from the expected one, one Chinese reason per aspect."""
    names = labels or {}
    if not isinstance(chosen, Mapping):
        return ["模型没有选择查询"]
    reasons: list[str] = []
    if set(map(str, chosen.get("metrics") or ())) != set(expected.metrics):
        reasons.append(
            f"指标不一致（期望 {_names(expected.metrics, names)}；选择 {_names(chosen.get('metrics'), names)}）"
        )
    if set(map(str, chosen.get("group_by") or ())) != set(expected.group_by):
        reasons.append(
            f"分组不一致（期望 {_names(expected.group_by, names)}；选择 {_names(chosen.get('group_by'), names)}）"
        )
    if _filters(chosen.get("filters")) != _filters(expected.filters):
        reasons.append(
            f"过滤不一致（期望 {_filter_text(expected.filters)}；选择 {_filter_text(chosen.get('filters'))}）"
        )
    for key, label in (("start", "开始"), ("end", "结束")):
        wanted = getattr(expected, key)
        if wanted is None:
            continue
        want, got = (
            parse_instant(wanted, key == "end"),
            parse_instant(chosen.get(key), key == "end"),
        )
        if want != got:
            shown = got.astimezone(ZoneInfo(PLATFORM_TIMEZONE)).isoformat() if got else "未设置"
            reasons.append(
                f"时间范围不一致（{label}时间期望 {want.astimezone(ZoneInfo(PLATFORM_TIMEZONE)).isoformat() if want else wanted}；选择 {shown}）"
            )
    return reasons


def selection_matches(expected: ExpectedSelection, chosen: Mapping[str, Any] | None) -> bool:
    """Metrics set, group-by set and filters equal; a time range only when expected sets one."""
    return not mismatch_reasons(expected, chosen)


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


def evaluate_examples(
    model: DataQaModel,
    choose: Choose,
    execute: Execute,
    validate: Callable[[Mapping[str, Any]], str | None] | None = None,
    labels: Mapping[str, str] | None = None,
    volatile: bool = False,
) -> list[CaseResult]:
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
        chosen = normalize_selection(choice.selection) if choice.selection is not None else None
        invalid = validate(chosen) if validate is not None and chosen is not None else None
        if invalid is not None:
            results.append(CaseResult(example.question, False, False, None, invalid, chosen))
            continue
        reasons = mismatch_reasons(example.expected, chosen, labels)
        ok = not reasons
        numeric: bool | None = None
        detail = "；".join(reasons)
        if chosen is not None:
            expected_body = normalize_selection(_selection_body(example.expected))
            try:
                expected_cols, expected_rows = execute(expected_body)
                chosen_cols, chosen_rows = execute(chosen)
                numeric = expected_cols == chosen_cols and rows_equal(expected_rows, chosen_rows)
                if not numeric and volatile:
                    # live data: when the expected query itself returns something else a moment
                    # later, the source changed between the executions, so nothing is compared
                    again_cols, again_rows = execute(expected_body)
                    if again_cols != expected_cols or not rows_equal(expected_rows, again_rows):
                        numeric = None
                        detail = "源数据变化，数值未比较"
            except Exception as error:  # noqa: BLE001
                numeric = False
                detail = (
                    (detail + "；" if detail else "")
                    + "执行失败："
                    + str(getattr(error, "code", type(error).__name__))
                )
        else:
            numeric = False
        if numeric is False and ok and not detail:
            detail = "选择一致但数值不一致"
        results.append(CaseResult(example.question, False, ok, numeric, detail, chosen))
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
