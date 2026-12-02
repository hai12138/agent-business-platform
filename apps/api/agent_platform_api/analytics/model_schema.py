"""Content of a Business's process analytics model: strict schema, reference checks and the
selection helpers shared by freezing, evaluation and runtime."""

from __future__ import annotations

import datetime as dt
import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from agent_platform_api.business.version import snapshot_hash

from .execution import NULL_OPERATORS, Filter, ProcessQuery, TimeRange
from .semantic import LIMIT_METRICS, METRICS

TimeBasis = Literal["started", "completed"]
MetricType = Literal["count", "count_distinct", "sum", "avg", "max", "min", "ratio"]
RELATIVE_RANGES = ("this_month", "last_month", "last_30_days", "this_year", "last_year")
RelativeName = Literal["this_month", "last_month", "last_30_days", "this_year", "last_year"]
IDENTIFIER = r"^[a-z][a-z0-9_]{1,30}$"
STANDARD_METRIC_NAMES = frozenset(name for name, _l, _d, _n in (*METRICS, *LIMIT_METRICS))
NUMERIC_TYPES = frozenset({"integer", "decimal"})


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class FieldAttribute(_Strict):
    field_id: str = Field(min_length=1, max_length=80, description="字段 ID（UUID，不加前缀）")
    role: Literal["dimension", "measure", "forbidden"]
    unit: str | None = Field(default=None, max_length=20)


class MetricFilter(_Strict):
    field_id: str = Field(min_length=1, max_length=80, description="字段 ID（UUID，不加前缀）")
    op: Literal["eq", "ne", "gt", "ge", "lt", "le", "in", "is_null", "is_not_null"]
    value: str | int | float | bool | list[str | int | float] | None = Field(
        default=None,
        description="is_null / is_not_null take no value; every other operator needs one",
    )

    @model_validator(mode="after")
    def _value_matches_operator(self) -> MetricFilter:
        if self.op in NULL_OPERATORS:
            if self.value is not None:
                raise ValueError("null_operator_takes_no_value")
        elif self.value is None:
            raise ValueError("operator_requires_a_value")
        return self


class BusinessMetric(_Strict):
    id: str = Field(pattern=IDENTIFIER)
    name: str = Field(min_length=1, max_length=40)
    type: MetricType
    measure_field_id: str | None = Field(
        default=None, max_length=80, description="字段 ID（UUID，不加前缀）；count 与 ratio 不填"
    )
    numerator: str | None = Field(default=None, pattern=IDENTIFIER)
    denominator: str | None = Field(default=None, pattern=IDENTIFIER)
    filters: list[MetricFilter] = Field(default_factory=list, max_length=5)
    time_basis: TimeBasis = "started"

    @model_validator(mode="after")
    def _shape(self) -> BusinessMetric:
        if self.type == "ratio":
            if not self.numerator or not self.denominator or self.measure_field_id:
                raise ValueError("ratio_requires_numerator_and_denominator")
        elif self.numerator or self.denominator:
            raise ValueError("only_ratio_has_numerator_and_denominator")
        elif self.type != "count" and not self.measure_field_id:
            raise ValueError("measure_field_required")
        return self


class Synonym(_Strict):
    term: str = Field(min_length=1, max_length=20)
    target_kind: Literal["metric", "dimension"]
    target: str = Field(
        min_length=1,
        max_length=80,
        description=(
            "指标 ID；维度写 time、department、applicant、status、current_node、node"
            " 或 field:<字段ID>"
        ),
    )


class RelativeRange(_Strict):
    relative: RelativeName


class ExpectedSelection(_Strict):
    metrics: list[str] = Field(min_length=1, max_length=4)
    group_by: list[str] = Field(
        default_factory=list,
        max_length=4,
        description="time、department、applicant、status、current_node、node 或 field:<字段ID>",
    )
    grain: Literal["day", "week", "month", "quarter", "year"] | None = None
    time_basis: TimeBasis = "started"
    time_range: Annotated[TimeRange | RelativeRange, Field(union_mode="left_to_right")] | None = (
        None
    )
    filters: list[Filter] = Field(default_factory=list, max_length=8)


class Example(_Strict):
    id: str = Field(pattern=IDENTIFIER)
    question: str = Field(min_length=2, max_length=200)
    expected: ExpectedSelection | None = None
    negative: bool = False

    @model_validator(mode="after")
    def _one_kind(self) -> Example:
        if self.negative == (self.expected is not None):
            raise ValueError("example_is_positive_or_negative")
        return self


class ModelContent(_Strict):
    attributes: list[FieldAttribute] = Field(default_factory=list, max_length=200)
    default_time_basis: TimeBasis = "started"
    metrics: list[BusinessMetric] = Field(default_factory=list, max_length=30)
    synonyms: list[Synonym] = Field(default_factory=list, max_length=100)
    examples: list[Example] = Field(default_factory=list, max_length=100)


def content_hash(content: ModelContent) -> str:
    return snapshot_hash(content.model_dump(mode="json"))


def forbidden_field_ids(content: ModelContent | None) -> frozenset[str]:
    if content is None:
        return frozenset()
    return frozenset(a.field_id for a in content.attributes if a.role == "forbidden")


def metric_names(content: ModelContent | None) -> frozenset[str]:
    return frozenset(m.id for m in content.metrics) if content else frozenset()


def field_refs_of_selection(selection: ExpectedSelection) -> set[str]:
    refs = {g[6:] for g in selection.group_by if g.startswith("field:")}
    return refs | {f.field[6:] for f in selection.filters if f.field.startswith("field:")}


def structural_issues(content: ModelContent, field_types: dict[str, str]) -> list[str]:
    """Reference and consistency problems that do not need the analytics database."""
    issues: list[str] = []
    ids = [m.id for m in content.metrics]
    if len(set(ids)) != len(ids):
        issues.append("metric_id_duplicate")
    if set(ids) & STANDARD_METRIC_NAMES:
        issues.append("metric_id_collides_with_standard")
    seen_attr: set[str] = set()
    for attribute in content.attributes:
        if attribute.field_id not in field_types:
            issues.append(f"attribute_field_unknown:{attribute.field_id}")
        if attribute.field_id in seen_attr:
            issues.append(f"attribute_duplicate:{attribute.field_id}")
        seen_attr.add(attribute.field_id)
    forbidden = forbidden_field_ids(content)
    measures = {a.field_id for a in content.attributes if a.role == "measure"}
    for metric in content.metrics:
        used = {f.field_id for f in metric.filters}
        if metric.measure_field_id:
            used.add(metric.measure_field_id)
            if metric.type in ("sum", "avg", "max", "min") and (
                field_types.get(metric.measure_field_id) not in NUMERIC_TYPES
            ):
                issues.append(f"metric_measure_not_numeric:{metric.id}")
            if (
                measures
                and metric.type in ("sum", "avg", "max", "min")
                and metric.measure_field_id not in measures
            ):
                issues.append(f"metric_measure_not_marked:{metric.id}")
        for identity in used:
            if identity not in field_types:
                issues.append(f"metric_field_unknown:{metric.id}")
            if identity in forbidden:
                issues.append(f"forbidden_field_used:{metric.id}")
        if metric.type == "ratio":
            for part in (metric.numerator, metric.denominator):
                if part not in ids and part not in STANDARD_METRIC_NAMES:
                    issues.append(f"ratio_part_unknown:{metric.id}")
            if metric.id in (metric.numerator, metric.denominator):
                issues.append(f"ratio_self_reference:{metric.id}")
    known = set(ids) | STANDARD_METRIC_NAMES
    for synonym in content.synonyms:
        if synonym.target_kind == "metric" and synonym.target not in known:
            issues.append(f"synonym_target_unknown:{synonym.term}")
        if synonym.target_kind == "dimension" and synonym.target.startswith("field:"):
            if synonym.target[6:] not in field_types or synonym.target[6:] in forbidden:
                issues.append(f"synonym_target_unusable:{synonym.term}")
    example_ids = [e.id for e in content.examples]
    if len(set(example_ids)) != len(example_ids):
        issues.append("example_id_duplicate")
    for example in content.examples:
        if example.expected is None:
            continue
        for asked in example.expected.metrics:
            if asked not in known:
                issues.append(f"example_metric_unknown:{example.id}")
        for identity in field_refs_of_selection(example.expected):
            if identity not in field_types:
                issues.append(f"example_field_unknown:{example.id}")
            if identity in forbidden:
                issues.append(f"forbidden_field_used:{example.id}")
    return sorted(set(issues))


def resolve_time_range(value: TimeRange | RelativeRange | None, today: dt.date) -> TimeRange | None:
    """Relative names are resolved against `today` in the platform zone.

    this_month: first day of the month to today. last_month: the whole previous month.
    last_30_days: today minus 29 days to today. this_year: January 1 to today.
    last_year: the whole previous calendar year."""
    if value is None or isinstance(value, TimeRange):
        return value
    first = today.replace(day=1)
    if value.relative == "this_month":
        return TimeRange(start=first, end=today)
    if value.relative == "last_month":
        end = first - dt.timedelta(days=1)
        return TimeRange(start=end.replace(day=1), end=end)
    if value.relative == "last_30_days":
        return TimeRange(start=today - dt.timedelta(days=29), end=today)
    if value.relative == "this_year":
        return TimeRange(start=today.replace(month=1, day=1), end=today)
    return TimeRange(start=dt.date(today.year - 1, 1, 1), end=dt.date(today.year - 1, 12, 31))


def to_process_query(expected: ExpectedSelection, today: dt.date) -> ProcessQuery:
    return ProcessQuery.model_validate(
        {
            "metrics": expected.metrics,
            "group_by": expected.group_by,
            "grain": expected.grain,
            "time_basis": expected.time_basis,
            "time_range": resolve_time_range(expected.time_range, today),
            "filters": [f.model_dump() for f in expected.filters],
        }
    )


def coverage_issues(content: ModelContent) -> list[str]:
    """Gate coverage: at least 10 examples, every business metric used, at least one negative."""
    issues = []
    if len(content.examples) < 10:
        issues.append("examples_fewer_than_10")
    used = {m for e in content.examples if e.expected for m in e.expected.metrics}
    # a ratio is also covered through its parts only when asked for directly
    for metric in content.metrics:
        if metric.id not in used:
            issues.append(f"metric_without_example:{metric.id}")
    if not any(e.negative for e in content.examples):
        issues.append("no_negative_example")
    return issues


_TERM = re.compile(r"\s+")


def normalize_term(term: str) -> str:
    return _TERM.sub("", term).lower()


class DraftProposalItems(_Strict):
    """AI-drafted items, validated like draft content; a person confirms each item."""

    attributes: list[FieldAttribute] = Field(default_factory=list, max_length=200)
    metrics: list[BusinessMetric] = Field(default_factory=list, max_length=30)
    synonyms: list[Synonym] = Field(default_factory=list, max_length=100)
    examples: list[Example] = Field(default_factory=list, max_length=100)
