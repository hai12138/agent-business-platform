# ruff: noqa: E501
"""Structured explore queries over a 问数 model: ad-hoc aggregate, distribution, detail, pivot.

Every statement is built by the platform from validated field references (never caller text) over
the flattened many-to-one view of one base dataset, and runs through the same scope injection (row
rules, structured conditions), null-group guard, row cap and live paths as published queries."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

import sqlglot
from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator
from sqlglot import exp

from agent_platform_api.analytics.multi_scope import Condition
from agent_platform_api.datasets.domain import DatasetDefinition, DatasetField

from .domain import GRAINS, DataQaModel, ModelMetric, split_field
from .engine import QaError, QueryFilter, QueryOutcome, descendants, flat_view, vcol
from .evaluation import parse_instant

Aggregation = Literal["count", "count_distinct", "sum", "avg", "max", "min"]
AGGREGATION_LABELS = {
    "count": "计数",
    "count_distinct": "去重计数",
    "sum": "求和",
    "avg": "平均",
    "max": "最大",
    "min": "最小",
}
GRAIN_LABELS = {"day": "日", "week": "周", "month": "月", "quarter": "季", "year": "年"}
KIND_LABELS = {"aggregate": "汇总", "distribution": "分布", "detail": "明细", "pivot": "透视"}
NUMERIC = ("integer", "decimal")
ORDERED = ("integer", "decimal", "date", "datetime")
ROW_LIMIT = 1000
MAX_PIVOT_COLUMNS = 50
MAX_PAGES = 10
FUNCTIONS = ("width_bucket",)
Scalar = str | int | float | bool


class ExploreFilter(BaseModel):
    model_config = ConfigDict(extra="forbid")
    field: str = Field(min_length=3, max_length=240)
    op: Literal["eq", "ne", "lt", "lte", "gt", "gte", "in", "between"]
    value: Scalar | list[Scalar]


class SortItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    field: str = Field(min_length=3, max_length=240)
    direction: Literal["asc", "desc"] = "asc"


class ExploreInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["aggregate", "distribution", "detail", "pivot"]
    dataset: str = Field(min_length=1, max_length=40)  # base dataset alias
    measure: str | None = Field(default=None, max_length=240)  # "<alias>.<field>"; None counts rows
    aggregation: Aggregation = "count"
    group_by: list[str] = Field(default=[], max_length=3)
    field: str | None = Field(default=None, max_length=240)  # distribution field
    top_n: int = Field(default=20, ge=1, le=100)
    buckets: int = Field(default=10, ge=2, le=50)
    fields: list[str] = Field(default=[], max_length=30)
    sort: list[SortItem] = Field(default=[], max_length=3)
    filters: list[ExploreFilter] = Field(default=[], max_length=20)
    time_field: str | None = Field(default=None, max_length=240)
    start: datetime | None = None
    end: datetime | None = None
    page: int = Field(default=1, ge=1, le=MAX_PAGES)
    page_size: int = Field(default=100, ge=1, le=ROW_LIMIT)

    @field_validator("start", "end", mode="before")
    @classmethod
    def _platform_time(cls, value: Any, info: ValidationInfo) -> Any:
        if value is None or (isinstance(value, datetime) and value.tzinfo is not None):
            return value
        parsed = parse_instant(value, info.field_name == "end")
        if parsed is None:
            raise ValueError("time_invalid")
        return parsed

    @model_validator(mode="after")
    def _shape(self) -> ExploreInput:
        if (
            self.kind == "aggregate"
            and not self.group_by
            and self.aggregation != "count"
            and not self.measure
        ):
            raise ValueError("measure_required")
        if self.kind in ("aggregate", "pivot") and self.aggregation != "count" and not self.measure:
            raise ValueError("measure_required")
        if self.kind == "pivot" and len(self.group_by) != 2:
            raise ValueError("pivot_needs_two_dimensions")
        if self.kind == "distribution" and not self.field:
            raise ValueError("distribution_field_required")
        if self.kind == "detail" and not self.fields:
            raise ValueError("detail_fields_required")
        if (self.start or self.end) and not self.time_field:
            raise ValueError("time_field_required")
        return self


def _split(reference: str) -> tuple[str, str, str]:
    base, _, grain = reference.partition("__")
    alias, name = split_field(base)
    return alias, name, grain


class Plan:
    """A validated explore request: field facts, conditions, SQL and result shape."""

    def __init__(
        self,
        model: DataQaModel,
        definitions: Mapping[str, DatasetDefinition],
        request: ExploreInput,
    ) -> None:
        self.model, self.definitions, self.request = model, definitions, request
        self.base = request.dataset
        aliases = {d.alias for d in model.datasets}
        if self.base not in aliases:
            raise QaError("explore_dataset_unknown", "所选数据集不在这个问数模型里")
        self.reach = {self.base, *descendants(model)[self.base]}
        self.fields: dict[str, DatasetField] = {}
        refs = [r for r in (request.measure, request.field, request.time_field) if r]
        refs += (
            request.group_by
            + request.fields
            + [s.field for s in request.sort]
            + [f.field for f in request.filters]
        )
        for ref in refs:
            self._field(ref)
        self._validate()

    # -- validation -------------------------------------------------------------------------
    def _field(self, reference: str) -> DatasetField:
        alias, name, grain = _split(reference)
        if alias not in self.definitions or alias not in {d.alias for d in self.model.datasets}:
            raise QaError(
                "explore_field_unknown", f"字段 {reference.partition('__')[0]} 不在这个问数模型里"
            )
        if alias not in self.reach:
            raise QaError(
                "query_unreachable",
                f"字段 {reference.partition('__')[0]} 与数据集 {self.base} 之间没有引用关系，或需要一对多展开，不能一起查询",
            )
        found = next((f for f in self.definitions[alias].fields if f.source_name == name), None)
        if found is None:
            raise QaError("explore_field_unknown", f"字段 {alias}.{name} 不存在")
        if grain and (grain not in GRAINS or found.type not in ("date", "datetime")):
            raise QaError(
                "grain_invalid", "时间粒度只能用于日期或时间字段，且必须是 日/周/月/季/年"
            )
        self.fields[reference] = found
        return found

    def _validate(self) -> None:
        r = self.request
        if r.measure:
            alias, _, grain = _split(r.measure)
            field = self.fields[r.measure]
            if alias != self.base or grain:
                raise QaError(
                    "query_unreachable",
                    "度量字段必须属于所选数据集本身（来自关联数据集的字段只能当分组维度）",
                )
            if r.aggregation in ("sum", "avg") and field.type not in NUMERIC:
                raise QaError(
                    "aggregation_invalid", f"“{AGGREGATION_LABELS[r.aggregation]}”只能用于数值字段"
                )
            if r.aggregation in ("max", "min") and field.type not in ORDERED:
                raise QaError(
                    "aggregation_invalid",
                    f"“{AGGREGATION_LABELS[r.aggregation]}”只能用于数值、日期或时间字段",
                )
        if r.kind == "distribution" and r.field:
            if _split(r.field)[2] and self.fields[r.field].type not in ("date", "datetime"):
                raise QaError("grain_invalid", "时间粒度只能用于日期或时间字段")
        if r.time_field and self.fields[r.time_field].type not in ("date", "datetime"):
            raise QaError("time_field_invalid", "时间范围必须选日期或时间字段")
        for flt in r.filters:
            if _split(flt.field)[2]:
                raise QaError("filter_field_unknown", "过滤字段不能带时间粒度")

    # -- conditions -------------------------------------------------------------------------
    def coerce(self, reference: str, value: Any) -> Any:
        kind = self.fields[reference].type
        try:
            if kind == "integer":
                if isinstance(value, bool) or (isinstance(value, float) and not value.is_integer()):
                    raise ValueError
                return int(value)
            if kind == "decimal":
                if isinstance(value, bool):
                    raise ValueError
                return Decimal(str(value))
            if kind == "boolean":
                if not isinstance(value, bool):
                    raise ValueError
                return value
            if kind == "date":
                return date.fromisoformat(str(value)[:10])
            if kind == "datetime":
                parsed = parse_instant(str(value), False)
                if parsed is None:
                    raise ValueError
                return parsed
            return str(value)
        except (ValueError, ArithmeticError):
            raise QaError(
                "filter_value_invalid", f"过滤值与字段“{self.fields[reference].label}”的类型不符"
            ) from None

    def filters(self) -> tuple[QueryFilter, ...]:
        """Structured filters as engine filters (between becomes a pair)."""
        out: list[QueryFilter] = []
        for flt in self.request.filters:
            if flt.op == "between":
                if not isinstance(flt.value, list) or len(flt.value) != 2:
                    raise QaError("filter_value_invalid", "区间过滤需要两个值：起、止")
                out.append(QueryFilter(flt.field, "gte", self.coerce(flt.field, flt.value[0])))
                out.append(QueryFilter(flt.field, "lte", self.coerce(flt.field, flt.value[1])))
            elif flt.op == "in":
                values = flt.value if isinstance(flt.value, list) else [flt.value]
                if not values or len(values) > 200:
                    raise QaError("filter_value_invalid", "“包含于”需要 1–200 个值")
                out.append(
                    QueryFilter(flt.field, "in", [self.coerce(flt.field, v) for v in values])
                )
            else:
                if isinstance(flt.value, list):
                    raise QaError("filter_value_invalid", "该比较只接受一个值")
                out.append(QueryFilter(flt.field, flt.op, self.coerce(flt.field, flt.value)))
        return tuple(out)

    def conditions(self) -> tuple[Condition, ...]:
        found: list[Condition] = []
        for item in self.filters():
            value = list(item.value) if isinstance(item.value, list) else item.value
            found.append(Condition(vcol(*split_field(item.field)), item.op, value))  # type: ignore[arg-type]
        r = self.request
        if r.time_field and r.start:
            found.append(Condition(vcol(*split_field(r.time_field)), "gte", r.start))
        if r.time_field and r.end:
            found.append(Condition(vcol(*split_field(r.time_field)), "lte", r.end))
        return tuple(found)

    # -- what the live paths need -----------------------------------------------------------
    def touched(self) -> set[str]:
        return set(self.reach)

    def needs(self) -> dict[str, set[str]]:
        need: dict[str, set[str]] = {a: set() for a in self.reach}
        for reference in self.fields:
            alias, name, _ = _split(reference)
            need[alias].add(name)
        return need

    # -- SQL --------------------------------------------------------------------------------
    def _table(self, schema: str) -> exp.Table:
        return exp.Table(
            this=exp.to_identifier(flat_view(self.base), quoted=True),
            db=exp.to_identifier(schema, quoted=True),
        )

    def _expr(self, reference: str) -> Any:
        alias, name, grain = _split(reference)
        column = exp.column(vcol(alias, name), quoted=True)
        if grain:
            return exp.func("DATE_TRUNC", exp.Literal.string(grain), column)
        return column

    def _aggregate(self) -> Any:
        r = self.request
        measure = exp.column(vcol(*split_field(r.measure)), quoted=True) if r.measure else None
        if r.aggregation == "count":
            return exp.Count(this=measure if measure is not None else exp.Star())
        assert measure is not None
        if r.aggregation == "count_distinct":
            return exp.Count(this=exp.Distinct(expressions=[measure]))
        return {"sum": exp.Sum, "avg": exp.Avg, "max": exp.Max, "min": exp.Min}[r.aggregation](
            this=measure
        )

    def select(self, schema: str) -> exp.Select:
        r = self.request
        table = self._table(schema)
        if r.kind in ("aggregate", "pivot"):
            dims = [
                exp.alias_(self._expr(g), f"d{i}", quoted=True) for i, g in enumerate(r.group_by)
            ]
            query = exp.select(*dims, exp.alias_(self._aggregate(), "value", quoted=True)).from_(
                table
            )
            if dims:
                query = query.group_by(*[self._expr(g) for g in r.group_by])
                query = query.order_by(
                    *[exp.column(f"d{i}", quoted=True) for i in range(len(dims))]
                )
            return query.limit(ROW_LIMIT + 1)
        if r.kind == "detail":
            query = exp.select(
                *[exp.alias_(self._expr(f), f"f{i}", quoted=True) for i, f in enumerate(r.fields)]
            ).from_(table)
            order = [
                exp.Ordered(this=self._expr(s.field), desc=s.direction == "desc") for s in r.sort
            ]
            if not order:
                keys = self.definitions[self.base].primary_key or (
                    self.definitions[self.base].fields[0].source_name,
                )
                order = [
                    exp.Ordered(this=exp.column(vcol(self.base, k), quoted=True), desc=False)
                    for k in keys
                ]
            return query.order_by(*order).limit(r.page_size + 1).offset((r.page - 1) * r.page_size)
        assert r.field is not None
        column = self._expr(r.field)
        if self.fields[r.field].type in NUMERIC and not _split(r.field)[2]:
            c = exp.column(vcol(*split_field(r.field)), quoted=True).sql(dialect="postgres")
            n = r.buckets
            text = (
                f"SELECT b, COUNT(*) AS n, MIN(mn) AS gmin, MAX(mx) AS gmax FROM ("
                f"SELECT LEAST(WIDTH_BUCKET(v, mn, CASE WHEN mx = mn THEN mn + 1 ELSE mx END, {n}), {n}) AS b, v, mn, mx FROM ("
                f"SELECT {c} AS v, MIN({c}) OVER () AS mn, MAX({c}) OVER () AS mx FROM {table.sql(dialect='postgres')} WHERE {c} IS NOT NULL"
                f") AS t) AS u GROUP BY b ORDER BY b"
            )
            parsed = sqlglot.parse_one(text, read="postgres")
            assert isinstance(parsed, exp.Select)
            return parsed
        text = (
            f"SELECT {column.sql(dialect='postgres')} AS value, COUNT(*) AS n, SUM(COUNT(*)) OVER () AS total "
            f"FROM {table.sql(dialect='postgres')} GROUP BY {column.sql(dialect='postgres')} ORDER BY n DESC, value LIMIT {r.top_n}"
        )
        parsed = sqlglot.parse_one(text, read="postgres")
        assert isinstance(parsed, exp.Select)
        return parsed

    @property
    def row_limit(self) -> int:
        r = self.request
        if r.kind == "detail":
            return r.page_size + 1
        if r.kind == "distribution":
            return max(r.top_n, r.buckets) + 1
        return ROW_LIMIT

    def strict(self) -> list[str]:
        """Group columns that come from a joined dataset: a NULL there is a lost join row."""
        r = self.request
        if r.kind not in ("aggregate", "pivot"):
            return []
        return [f"d{i}" for i, g in enumerate(r.group_by) if _split(g)[0] != self.base]

    def run(
        self,
        executor: Any,
        model: DataQaModel,
        kinds: Mapping[str, Mapping[str, str]],
        row_values: Mapping[str, Mapping[str, list[Any]]],
        no_rows: bool,
        *,
        null_groups: bool = False,
    ) -> QueryOutcome:
        if no_rows:
            return QueryOutcome([], [], [], None, 0)
        outcome: QueryOutcome = executor.run_structured(
            model, kinds, self.base, self.select, row_values=row_values, conditions=self.conditions(),
            limit=self.row_limit, strict_columns=() if null_groups else self.strict(),
            functions=FUNCTIONS,
        )  # fmt: skip
        return outcome

    # -- result shape -----------------------------------------------------------------------
    def label(self, reference: str) -> str:
        field = self.fields[reference]
        grain = _split(reference)[2]
        return field.label + ("（按" + GRAIN_LABELS[grain] + "）" if grain else "")

    def _dimension(self, key: str, reference: str) -> dict[str, Any]:
        return {"key": key, "label": self.label(reference), "kind": "dimension", "unit": None}

    def value_label(self) -> str:
        r = self.request
        if not r.measure:
            return "行数"
        return f"{self.fields[r.measure].label}（{AGGREGATION_LABELS[r.aggregation]}）"

    def value_unit(self) -> str | None:
        r = self.request
        if r.measure and r.aggregation in ("sum", "avg", "max", "min"):
            return self.fields[r.measure].unit
        return None

    def shape(self, outcome: QueryOutcome) -> dict[str, Any]:
        r = self.request
        rows = [list(row) for row in outcome.rows]
        if r.kind == "aggregate":
            columns = [self._dimension(f"d{i}", g) for i, g in enumerate(r.group_by)]
            columns.append(
                {
                    "key": "value",
                    "label": self.value_label(),
                    "kind": "measure",
                    "unit": self.value_unit(),
                }
            )
            return {"columns": columns, "rows": rows, "row_count": len(rows)}
        if r.kind == "pivot":
            row_ref, col_ref = r.group_by
            heads: list[Any] = sorted({row[1] for row in rows}, key=str)
            if len(heads) > MAX_PIVOT_COLUMNS:
                raise QaError(
                    "pivot_too_wide",
                    f"列方向的取值超过 {MAX_PIVOT_COLUMNS} 个，请先过滤或换一个维度",
                )
            cells = {(row[0], row[1]): row[2] for row in rows}
            lines = sorted({row[0] for row in rows}, key=str)
            columns = [self._dimension("row", row_ref)] + [
                {
                    "key": f"c{i}",
                    "label": "" if head is None else str(head),
                    "kind": "measure",
                    "unit": self.value_unit(),
                }
                for i, head in enumerate(heads)
            ]
            empty = 0 if r.aggregation in ("count", "count_distinct") else None
            table = [[line, *[cells.get((line, head), empty) for head in heads]] for line in lines]
            return {
                "columns": columns,
                "rows": table,
                "row_count": len(table),
                "pivot": {
                    "rows": self.label(row_ref),
                    "columns": self.label(col_ref),
                    "value": self.value_label(),
                },
            }
        if r.kind == "detail":
            more = len(rows) > r.page_size
            rows = rows[: r.page_size]
            columns = [
                {
                    "key": f"f{i}",
                    "label": self.label(f),
                    "kind": "dimension" if self.fields[f].role != "measure" else "measure",
                    "unit": self.fields[f].unit,
                }
                for i, f in enumerate(r.fields)
            ]
            return {
                "columns": columns,
                "rows": rows,
                "row_count": len(rows),
                "page": r.page,
                "has_more": more and r.page < MAX_PAGES,
                "detail_rows": len(rows),
            }
        assert r.field is not None
        if self.fields[r.field].type in NUMERIC and not _split(r.field)[2]:
            total = sum(int(row[1]) for row in rows) or 1
            out = _bucket_rows(rows, r.buckets, total)
            head = {
                "key": "range",
                "label": self.label(r.field) + "（分段）",
                "kind": "dimension",
                "unit": self.fields[r.field].unit,
            }
        else:
            total = int(rows[0][2]) if rows else 0
            out = [[row[0], int(row[1]), int(row[1]) / total if total else 0.0] for row in rows]
            rest = total - sum(int(item[1]) for item in out)
            if rest > 0:
                out.append(["其他", rest, rest / total])
            head = self._dimension("value", r.field)
        columns = [
            head,
            {"key": "n", "label": "行数", "kind": "measure", "unit": None},
            {"key": "share", "label": "占比", "kind": "measure", "unit": "ratio"},
        ]
        return {"columns": columns, "rows": out, "row_count": len(out)}

    def ledger_fields(self) -> dict[str, list[str]]:
        """Field names and the aggregation only; never values."""
        r = self.request
        metrics = (
            [f"{r.aggregation}:{r.measure or '*'}"] if r.kind in ("aggregate", "pivot") else []
        )
        if r.kind == "distribution":
            metrics = [f"distribution:{r.field}"]
        if r.kind == "detail":
            metrics = [f"detail:{f}" for f in r.fields]
        return {
            "metrics": metrics,
            "group_by": list(r.group_by),
            "filters": [f.field for f in r.filters],
        }

    def metric_suggestion(self) -> dict[str, Any]:
        """The aggregate as a draft metric of the model (name and label are generated, editable)."""
        r = self.request
        if r.kind != "aggregate":
            raise QaError("explore_not_metric", "只有汇总可以沉淀为指标")
        existing = {m.name for m in self.model.metrics} | {m.label for m in self.model.metrics}
        field = self.fields[r.measure] if r.measure else None
        base = f"{r.aggregation}_{split_field(r.measure)[1] if r.measure else self.base}"
        slug = "".join(c if c.isalnum() or c == "_" else "_" for c in base.lower())[:36] or "metric"
        name = (
            slug
            if slug not in existing
            else next(f"{slug}_{n}" for n in range(2, 100) if f"{slug}_{n}" not in existing)
        )
        label = (field.label + AGGREGATION_LABELS[r.aggregation]) if field else (self.base + "行数")
        label = label[:40]
        spec: dict[str, Any] = {
            "name": name,
            "label": label,
            "kind": r.aggregation,
            "dataset": self.base,
        }
        if r.measure:
            spec["field"] = r.measure
        if r.time_field:
            spec["time_field"] = r.time_field
        spec["filters"] = [
            {"field": f.field, "op": f.op, "value": f.value}
            for f in r.filters
            if f.op in ("eq", "ne", "lt", "lte", "gt", "gte", "in")
        ]
        try:
            ModelMetric.model_validate(spec)
        except ValueError as error:
            raise QaError(
                "explore_not_metric", "这个汇总暂时不能沉淀为指标：" + str(error)[:80]
            ) from None
        return spec


def sequence_of(value: Sequence[Any] | None) -> list[Any]:
    return list(value or [])


def assist_tool(
    model: DataQaModel, definitions: Mapping[str, DatasetDefinition | None]
) -> dict[str, Any]:
    """The explore selection as the model's tool: parameter schema plus the references it may use."""
    references = [
        f"{d.alias}.{f.source_name}"
        for d in model.datasets
        if (definition := definitions.get(d.alias)) is not None
        for f in definition.fields
    ]
    return {
        "name": "query_data_qa",
        "description": "结构化探索选择：汇总、分布、明细或透视；只能使用列出的数据集与字段",
        "parameters": ExploreInput.model_json_schema(),
        "references": references,
        "aggregations": list(AGGREGATION_LABELS),
        "grains": list(GRAINS),
    }


def validate_assist(
    model: DataQaModel,
    definitions: Mapping[str, DatasetDefinition],
    selection: Mapping[str, Any] | None,
) -> tuple[dict[str, Any] | None, list[str]]:
    """A model-proposed selection checked like a user's: (clean selection, Chinese reasons)."""
    if not isinstance(selection, Mapping):
        return None, ["模型没有给出探索选择"]
    cleaned = {k: v for k, v in selection.items() if v is not None and v != [] and k != "draft"}
    try:
        request = ExploreInput.model_validate(cleaned)
    except ValueError as error:
        codes = sorted(
            {
                str(e["msg"]).removeprefix("Value error, ")
                for e in getattr(error, "errors", lambda: [])()
            }
        )
        return None, ["选择不符合探索格式：" + "、".join(codes or [str(error)[:80]])]
    try:
        plan = Plan(model, definitions, request)
        plan.conditions()
    except QaError as error:
        return None, [error.message]
    return request.model_dump(mode="json", exclude_defaults=True) | {
        "kind": request.kind,
        "dataset": request.dataset,
    }, []


def _bucket_rows(rows: Sequence[Sequence[Any]], buckets: int, total: int) -> list[list[Any]]:
    """Every equal-width bucket in order, labelled by its boundaries [lower, upper) (the last one
    closed), with its count (0 when empty) and share. A column of one single value is one bucket."""
    if not rows:
        return []
    low, high = float(rows[0][2]), float(rows[0][3])
    counts = {int(row[0]): int(row[1]) for row in rows}
    if high == low:
        return [[f"{low:.2f} – {high:.2f}", sum(counts.values()), 1.0]]
    width = (high - low) / buckets
    return [
        [
            f"{low + width * k:.2f} – {(high if k == buckets - 1 else low + width * (k + 1)):.2f}",
            counts.get(k + 1, 0),
            counts.get(k + 1, 0) / total,
        ]
        for k in range(buckets)
    ]
