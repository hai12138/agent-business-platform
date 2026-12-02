"""Structured process-data queries: validated, compiled by MetricFlow, permission-rewritten with
sqlglot and run on the read-only analytics account. The model never submits SQL."""

from __future__ import annotations

import datetime as dt
import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

import psycopg
import sqlglot
from metricflow.engine.metricflow_engine import MetricFlowEngine, MetricFlowQueryRequest
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlglot import exp

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.authorization.errors import AccessDeniedError

from .scope import ProcessScope, ProcessScopeResolver, VersionScope
from .semantic import (
    LIMIT_METRICS,
    METRICS,
    NODE_METRICS,
    FieldDef,
    build_engine,
    business_metric_name,
    metrics_for,
)
from .views import HEADER, NODE_FACT_COLUMNS, node_fact_view, participant_view, view_name

GRAINS = ("day", "week", "month", "quarter", "year")
NULL_OPERATORS = ("is_null", "is_not_null")
OPERATORS = ("eq", "ne", "gt", "ge", "lt", "le", "in", *NULL_OPERATORS)
STANDARD_DIMENSIONS: dict[str, tuple[str, str, bool]] = {
    # key: (metricflow name, label, node metrics only)
    "department": ("instance__applicant_unit_name", "发起人部门", False),
    "applicant": ("instance__applicant_id", "发起人", False),
    "status": ("instance__status_label", "状态", False),
    "current_node": ("instance__current_node_name", "当前节点", False),
    "node": ("node_task__node_name", "节点", True),
}
_METRIC_LABELS = {name: label for name, label, _d, _n in (*METRICS, *LIMIT_METRICS)}
GRAIN_LABELS = {"day": "日", "week": "周", "month": "月", "quarter": "季度", "year": "年"}


@dataclass(frozen=True)
class PublishedModel:
    """The latest published analytics model version of a Business."""

    version_id: UUID
    content: Any  # ModelContent; typed loosely to keep this module import-cycle free
    content_hash: str


ModelProvider = Callable[[UUID], PublishedModel | None]


def caption_time(value: dt.datetime | None, zone: str) -> str | None:
    """2026年12月2日 09:44 in the platform zone."""
    if value is None:
        return None
    local = value.astimezone(ZoneInfo(zone))
    return f"{local.year}年{local.month}月{local.day}日 {local:%H:%M}"


_FORBIDDEN_TEXT = re.compile(r"[{}\\\x00-\x1f\x7f]")


class AnalyticsError(Exception):
    def __init__(self, code: str, status: int = 422) -> None:
        super().__init__(code)
        self.code, self.status = code, status


class Filter(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    field: str = Field(min_length=1, max_length=80)
    op: Literal["eq", "ne", "gt", "ge", "lt", "le", "in", "is_null", "is_not_null"]
    value: str | int | float | bool | list[str | int | float] | None = Field(
        default=None,
        description="is_null / is_not_null take no value; every other operator needs one",
    )

    @model_validator(mode="after")
    def _value_matches_operator(self) -> Filter:
        if self.op in NULL_OPERATORS:
            if self.value is not None:
                raise ValueError("null_operator_takes_no_value")
        elif self.value is None:
            raise ValueError("operator_requires_a_value")
        return self


class TimeRange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start: dt.date
    end: dt.date


class ProcessQuery(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    metrics: list[str] = Field(min_length=1, max_length=4)
    group_by: list[str] = Field(default_factory=list, max_length=4)
    grain: Literal["day", "week", "month", "quarter", "year"] | None = None
    time_basis: Literal["started", "completed"] = "started"
    time_range: TimeRange | None = None
    filters: list[Filter] = Field(default_factory=list, max_length=8)


@dataclass(frozen=True)
class QueryResult:
    columns: list[dict[str, str]]
    rows: list[list[Any]]
    caption: dict[str, Any]
    field_columns: dict[str, str] = field(default_factory=dict)  # column key -> field id
    model_version_id: str | None = None


@dataclass(frozen=True)
class BusinessCatalog:
    business_id: UUID
    version_ids: tuple[UUID, ...]
    fields: tuple[FieldDef, ...]
    node_fields: dict[str, tuple[str, ...]]  # node id -> field ids editable there
    node_names: dict[str, str]
    node_limits: bool = False
    process_limit: bool = False


def start_fields(catalog: BusinessCatalog) -> frozenset[str]:
    owned = {f for fields in catalog.node_fields.values() for f in fields}
    return frozenset(f.field_id for f in catalog.fields if f.field_id not in owned)


def literal(value: object, kind: str) -> str:
    """A SQL literal typed by the field's type; anything that does not fit is refused."""
    try:
        if kind in ("integer",):
            if isinstance(value, bool) or not isinstance(value, int | str):
                raise ValueError
            return str(int(value))
        if kind == "decimal":
            if isinstance(value, bool) or not isinstance(value, int | float | str):
                raise ValueError
            number = Decimal(str(value))
            if not number.is_finite():
                raise ValueError
            return format(number, "f")
        if kind == "boolean":
            if not isinstance(value, bool):
                raise ValueError
            return "true" if value else "false"
        if kind in ("date", "datetime"):
            return "'" + dt.date.fromisoformat(str(value)[:10]).isoformat() + "'"
        text = str(value)
        if (
            isinstance(value, bool | list)
            or not text
            or len(text) > 200
            or _FORBIDDEN_TEXT.search(text)
        ):
            raise ValueError
        return "'" + text.replace("'", "''") + "'"
    except (ValueError, InvalidOperation, OverflowError) as error:
        raise AnalyticsError("filter_value_invalid") from error


def visible_fields(
    scope: ProcessScope,
    catalog: BusinessCatalog,
    handled_nodes: frozenset[str],
    applicant: bool,
) -> frozenset[str]:
    ids = frozenset(f.field_id for f in catalog.fields)
    if scope.administrator or scope.sees_all_fields:
        return ids
    own = {f for node in handled_nodes for f in catalog.node_fields.get(node, ())}
    if applicant:
        own |= start_fields(catalog)
    return frozenset(own) & ids


def _instance_predicate(scope: ProcessScope, alias: str, participants: str, caller: str) -> str:
    parts = []
    for version in scope.versions:
        if version.instances == "none":
            continue
        inside = (
            "TRUE"
            if version.instances == "all"
            else f"{alias}.instance_id IN (SELECT instance_id FROM analytics_views.{participants}"
            f" WHERE user_id = '{caller}')"
        )
        parts.append(f"({alias}.version_id = '{version.version_id}' AND {inside})")
    return "(" + " OR ".join(parts) + ")" if parts else "FALSE"


def process_subquery(scope: ProcessScope, catalog: BusinessCatalog, visible: frozenset[str]) -> str:
    caller = str(scope.subject_id)
    pa = participant_view(scope.business_id)
    wide = [str(v.version_id) for v in scope.versions if v.fields == "all_nodes"]
    columns = list(HEADER)
    selected = [f"p.{c}" for c in columns]
    if catalog.process_limit:
        selected += ["p.time_limit_seconds", "p.overdue"]
    owner_nodes = {f: n for n, fields in catalog.node_fields.items() for f in fields}
    starters = start_fields(catalog)
    for item in catalog.fields:
        if item.field_id not in visible:
            continue
        if scope.administrator or (len(wide) == len(scope.versions) and wide):
            selected.append(f"p.{item.column}")
            continue
        nodes = [n for n, fields in catalog.node_fields.items() if item.field_id in fields]
        handled = (
            "pa.handled_nodes && ARRAY["
            + ", ".join("'" + n.replace("'", "''") + "'" for n in nodes)
            + "]::text[]"
            if nodes
            else "FALSE"
        )
        if item.field_id in starters and item.field_id not in owner_nodes:
            handled = "pa.is_applicant"
        versions = ", ".join(f"'{v}'" for v in wide) or "NULL"
        selected.append(
            f"CASE WHEN p.version_id IN ({versions}) OR EXISTS (SELECT 1 FROM"
            f" analytics_views.{pa} pa WHERE pa.instance_id = p.instance_id AND"
            f" pa.user_id = '{caller}' AND {handled}) THEN p.{item.column} END AS {item.column}"
        )
    predicate = _instance_predicate(scope, "p", pa, caller)
    return (
        f"SELECT {', '.join(selected)} FROM analytics_views.{view_name(scope.business_id)} p"
        f" WHERE {predicate}"
    )


def node_subquery(scope: ProcessScope, catalog: BusinessCatalog | None = None) -> str:
    caller = str(scope.subject_id)
    pa = participant_view(scope.business_id)
    wide = [str(v.version_id) for v in scope.versions if v.fields == "all_nodes"]
    versions = ", ".join(f"'{v}'" for v in wide) or "NULL"
    names = [
        *NODE_FACT_COLUMNS,
        *(["time_limit_seconds"] if catalog and catalog.node_limits else []),
    ]
    columns = ", ".join(f"n.{c}" for c in names)
    predicate = _instance_predicate(scope, "n", pa, caller)
    return (
        f"SELECT {columns} FROM analytics_views.{node_fact_view(scope.business_id)} n"
        f" WHERE {predicate} AND (n.version_id IN ({versions}) OR n.handler_id = '{caller}')"
    )


def _subquery(text: str, alias: str) -> exp.Expression:
    parsed = sqlglot.parse_one(text, read="postgres")
    assert isinstance(parsed, exp.Select)
    return parsed.subquery(alias)


def rewrite_sql(
    compiled: str, scope: ProcessScope, catalog: BusinessCatalog, visible: frozenset[str]
) -> str:
    """Single read-only SELECT over this Business's views; base views become scoped subqueries."""
    try:
        statements = sqlglot.parse(compiled, read="postgres")
    except sqlglot.errors.SqlglotError as error:
        raise AnalyticsError("query_invalid") from error
    if len(statements) != 1 or not isinstance(statements[0], exp.Select | exp.With):
        raise AnalyticsError("query_invalid")
    tree = statements[0]
    if (
        tree.find(
            exp.Insert,
            exp.Update,
            exp.Delete,
            exp.Create,
            exp.Drop,
            exp.Command,
            exp.Anonymous,
            exp.Set,
        )
        is not None
    ):
        raise AnalyticsError("query_invalid")
    allowed = {
        view_name(scope.business_id),
        node_fact_view(scope.business_id),
        "time_spine",
    }
    process = process_subquery(scope, catalog, visible)
    nodes = node_subquery(scope, catalog)
    ctes = {cte.alias for cte in tree.find_all(exp.CTE)}  # MetricFlow shares one CTE across metrics
    for table in list(tree.find_all(exp.Table)):
        schema = table.args.get("db")
        if schema is None and table.args.get("catalog") is None and table.name in ctes:
            continue
        if table.name not in allowed or schema is None or schema.name != "analytics_views":
            raise AnalyticsError("query_invalid")
        alias = table.alias or table.name
        if table.name == view_name(scope.business_id):
            table.replace(_subquery(process, alias))
        elif table.name == node_fact_view(scope.business_id):
            table.replace(_subquery(nodes, alias))
    return tree.sql(dialect="postgres")


class ProcessAnalytics:
    def __init__(
        self,
        reader_dsn: str,
        scopes: ProcessScopeResolver,
        *,
        timezone: str = "Asia/Shanghai",
        row_cap: int = 1000,
        statement_timeout: str = "15s",
        models: ModelProvider | None = None,
    ) -> None:
        self._dsn, self._scopes, self._models = reader_dsn, scopes, models
        self._timezone, self._cap, self._timeout = timezone, row_cap, statement_timeout
        self._engines: dict[tuple[Any, ...], MetricFlowEngine] = {}

    def published(self, business_id: UUID) -> PublishedModel | None:
        return self._models(business_id) if self._models is not None else None

    def _visible(
        self,
        scope: ProcessScope,
        catalog: BusinessCatalog,
        published: PublishedModel | None,
    ) -> frozenset[str]:
        handled, applicant = self._handled(scope)
        visible = visible_fields(scope, catalog, handled, applicant)
        if published is None:
            return visible
        return visible - frozenset(
            a.field_id for a in published.content.attributes if a.role == "forbidden"
        )

    # -- reads -------------------------------------------------------------------------------
    def _connect(self) -> psycopg.Connection[Any]:
        return psycopg.connect(self._dsn, options=f"-c TimeZone={self._timezone}")

    def load_catalog(self, business_id: UUID) -> BusinessCatalog:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT view_name, kind, node_id, version_ids, columns, generated_at::text"
                " FROM analytics_views.view_catalog WHERE business_id = %s",
                (business_id,),
            ).fetchall()
        process = next((r for r in rows if r[1] == "process"), None)
        if process is None:
            raise AnalyticsError("analytics_not_ready", 409)
        fields = tuple(
            FieldDef(c["column"], c["field_id"], c["field_type"], c["label"], c["deprecated"])
            for c in process[4]
        )
        node_fields = {r[2]: tuple(c["field_id"] for c in r[4]) for r in rows if r[1] == "node"}
        node_names = self._node_names(business_id)
        node_limits, process_limit = self._limit_columns(business_id)
        return BusinessCatalog(
            business_id,
            tuple(process[3]),
            fields,
            node_fields,
            node_names,
            node_limits,
            process_limit,
        )

    def time_limits(self, business_id: UUID) -> tuple[str, ...]:
        """('node', 'process') as far as the business's versions define handling limits."""
        try:
            catalog = self.load_catalog(business_id)
        except AnalyticsError:
            return ()
        return (("node",) if catalog.node_limits else ()) + (
            ("process",) if catalog.process_limit else ()
        )

    def _limit_columns(self, business_id: UUID) -> tuple[bool, bool]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT table_name FROM information_schema.columns"
                " WHERE table_schema = 'analytics_views' AND column_name = 'time_limit_seconds'"
                " AND table_name IN (%s, %s)",
                (node_fact_view(business_id), view_name(business_id)),
            ).fetchall()
        names = {r[0] for r in rows}
        return node_fact_view(business_id) in names, view_name(business_id) in names

    def _node_names(self, business_id: UUID) -> dict[str, str]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT DISTINCT node_id, node_name FROM analytics_views."
                + node_fact_view(business_id)
            ).fetchall()
        return {r[0]: r[1] or r[0] for r in rows}

    def data_as_of(self) -> tuple[dt.datetime | None, str | None]:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT min(data_as_of), max(last_error) FROM analytics_views.projection_state"
            ).fetchone()
        return (row[0], row[1]) if row else (None, None)

    def _handled(self, scope: ProcessScope) -> tuple[frozenset[str], bool]:
        if scope.administrator:
            return frozenset(), True
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT handled_nodes, is_applicant FROM analytics_views."
                + participant_view(scope.business_id)
                + " WHERE user_id = %s",
                (scope.subject_id,),
            ).fetchall()
        nodes = frozenset(n for r in rows for n in r[0])
        return nodes, any(r[1] for r in rows)

    # -- public ------------------------------------------------------------------------------
    def catalog(self, subject: Subject, business_id: UUID) -> dict[str, Any]:
        scope = self._scopes.resolve(subject, business_id)
        as_of, error = self.data_as_of()
        if not scope.sees_any:
            raise AccessDeniedError()
        try:
            catalog = self.load_catalog(business_id)
        except AnalyticsError as failure:
            if failure.code != "analytics_not_ready":
                raise
            return {
                "ready": False,
                "metrics": [],
                "dimensions": [],
                "fields": [],
                "data_as_of": as_of,
                "projection_status": "error" if error else "pending",
            }
        published = self.published(business_id)
        visible = self._visible(scope, catalog, published)
        content = published.content if published is not None else None
        return {
            "ready": True,
            "model_version_id": str(published.version_id) if published else None,
            "synonyms": [s.model_dump() for s in content.synonyms] if content else [],
            "metrics": [
                {"name": n, "label": label, "description": d, "node": node}
                for n, label, d, node in metrics_for(catalog.node_limits, catalog.process_limit)
            ]
            + [
                {"name": m.id, "label": m.name, "description": "业务指标", "node": False}
                for m in (content.metrics if content else [])
            ],
            "dimensions": [
                {"key": k, "label": label, "node_metrics_only": node}
                for k, (_m, label, node) in STANDARD_DIMENSIONS.items()
            ]
            + [{"key": "time", "label": "时间", "node_metrics_only": False}],
            "grains": list(GRAINS),
            "fields": [
                {
                    "id": f.field_id,
                    "label": f.label,
                    "type": f.field_type,
                    "deprecated": f.deprecated,
                }
                for f in catalog.fields
                if f.field_id in visible
            ],
            "data_as_of": as_of,
            "data_as_of_text": caption_time(as_of, self._timezone),
            "projection_status": "error" if error else "ok",
        }

    def query(self, subject: Subject, business_id: UUID, query: ProcessQuery) -> QueryResult:
        scope = self._scopes.resolve(subject, business_id)
        if not scope.sees_any:
            raise AccessDeniedError()
        return self.execute(scope, query, self.published(business_id))

    def administrator_scope(
        self, business_id: UUID, subject_id: UUID | None = None
    ) -> ProcessScope:
        """Everything of the Business, as an all-tenant administrator would see it."""
        catalog = self.load_catalog(business_id)
        return ProcessScope(
            business_id,
            UUID(int=0),
            subject_id or UUID(int=0),
            True,
            tuple(VersionScope(v, "all", "all_nodes") for v in catalog.version_ids),
        )

    def usable_fields(self, subject: Subject, business_id: UUID) -> tuple[tuple[str, str], ...]:
        """Fields the caller may use (scope, published forbidden fields removed); none when the
        caller has no access or analytics is not ready."""
        try:
            scope = self._scopes.resolve(subject, business_id)
            if not scope.sees_any:
                return ()
            catalog = self.load_catalog(business_id)
        except (AccessDeniedError, AnalyticsError):
            return ()
        visible = self._visible(scope, catalog, self.published(business_id))
        return tuple((f.field_id, f.label) for f in catalog.fields if f.field_id in visible)

    def administrator_fields(
        self, business_id: UUID, published: PublishedModel | None
    ) -> tuple[tuple[str, str], ...]:
        """The fields an all-tenant administrator may use under a given model."""
        catalog = self.load_catalog(business_id)
        scope = self.administrator_scope(business_id)
        visible = self._visible(scope, catalog, published)
        return tuple((f.field_id, f.label) for f in catalog.fields if f.field_id in visible)

    def sample_applicant(self, business_id: UUID) -> UUID | None:
        """The applicant with the most instances: a stand-in participant for permission tests."""
        with self._connect() as connection:
            row = connection.execute(
                "SELECT applicant_id FROM analytics_views."
                + view_name(business_id)
                + " GROUP BY applicant_id ORDER BY count(*) DESC, applicant_id LIMIT 1"
            ).fetchone()
        return None if row is None else UUID(str(row[0]))

    def hidden_field(self, scope: ProcessScope, published: PublishedModel | None) -> str | None:
        """A Business field this scope may not use, if there is one."""
        catalog = self.load_catalog(scope.business_id)
        visible = self._visible(scope, catalog, published)
        return next((f.field_id for f in catalog.fields if f.field_id not in visible), None)

    def execute(
        self, scope: ProcessScope, query: ProcessQuery, published: PublishedModel | None
    ) -> QueryResult:
        """Run one structured query under an already resolved scope and model."""
        catalog = self.load_catalog(scope.business_id)
        visible = self._visible(scope, catalog, published)
        request, labels, dimension_labels = self._request(query, catalog, visible, published)
        by_column = {f"instance__{f.column}": f.field_id for f in catalog.fields}
        sql = self._compile(catalog, request, published)
        scoped = rewrite_sql(sql, scope, catalog, visible)
        columns, rows = self._run(scoped)
        as_of, _error = self.data_as_of()
        names = {**labels}
        return QueryResult(
            columns=[{"key": c, "label": names.get(c, c)} for c in columns],
            field_columns={c: by_column[c] for c in columns if c in by_column},
            rows=rows,
            model_version_id=str(published.version_id) if published else None,
            caption={
                "metrics": [labels[self._metric_name(m, published)] for m in query.metrics],
                "dimensions": dimension_labels,
                "time_range": None
                if query.time_range is None
                else [query.time_range.start.isoformat(), query.time_range.end.isoformat()],
                "time_basis": "发起时间" if query.time_basis == "started" else "完成时间",
                "grain": query.grain,
                "grain_label": "按" + GRAIN_LABELS[query.grain] if query.grain else None,
                "filters": [f"{f.field} {f.op} {f.value}" for f in query.filters],
                "data_as_of": as_of.isoformat() if as_of else None,
                "data_as_of_text": caption_time(as_of, self._timezone),
            },
        )

    # -- internals ---------------------------------------------------------------------------
    @staticmethod
    def _metric_name(metric: str, published: PublishedModel | None) -> str:
        own = {m.id for m in published.content.metrics} if published else set()
        return business_metric_name(metric) if metric in own else metric

    def _request(
        self,
        query: ProcessQuery,
        catalog: BusinessCatalog,
        visible: frozenset[str],
        published: PublishedModel | None = None,
    ) -> tuple[MetricFlowQueryRequest, dict[str, str], list[str]]:
        own = {m.id: m.name for m in published.content.metrics} if published else {}
        offered = {n for n, _l, _d, _n in metrics_for(catalog.node_limits, catalog.process_limit)}
        if any(m not in offered and m not in own for m in query.metrics):
            raise AnalyticsError("metric_unknown")
        node_metrics = [m for m in query.metrics if m in NODE_METRICS]
        if node_metrics and len(node_metrics) != len(query.metrics):
            raise AnalyticsError("metrics_cannot_be_mixed")
        by_field = {f.field_id: f for f in catalog.fields}
        labels = {
            self._metric_name(m, published): own.get(m) or _METRIC_LABELS[m] for m in query.metrics
        }
        groups: list[str] = []
        dimension_labels: list[str] = []
        for key in query.group_by:
            if key == "time":
                grain = query.grain or "month"
                if query.time_basis == "completed":
                    if node_metrics:
                        raise AnalyticsError("query_invalid")
                    name = f"instance__completed_at__{grain}"
                else:
                    name = f"metric_time__{grain}"
                groups.append(name)
                labels[name] = "时间"
                dimension_labels.append(f"时间（按{GRAIN_LABELS[grain]}）")
            elif key in STANDARD_DIMENSIONS:
                name, label, node_only = STANDARD_DIMENSIONS[key]
                if node_only and not node_metrics:
                    raise AnalyticsError("query_invalid")
                groups.append(name)
                labels[name] = label
                dimension_labels.append(label)
            elif key.startswith("field:"):
                item = by_field.get(key[6:])
                if item is None:
                    raise AnalyticsError("dimension_unknown")
                if item.field_id not in visible:
                    raise AnalyticsError("field_not_visible", 403)
                name = f"instance__{item.column}"
                groups.append(name)
                labels[name] = item.label
                dimension_labels.append(item.label)
            else:
                raise AnalyticsError("dimension_unknown")
        wheres = [self._where(f, catalog, by_field, visible) for f in query.filters]
        start = end = None
        if query.time_range is not None:
            if query.time_range.start > query.time_range.end:
                raise AnalyticsError("query_invalid")
            start = dt.datetime.combine(query.time_range.start, dt.time.min)
            end = dt.datetime.combine(query.time_range.end, dt.time.min)
        request = MetricFlowQueryRequest.create(
            metric_names=[self._metric_name(m, published) for m in query.metrics],
            group_by_names=groups,
            where_constraints=wheres or None,
            time_constraint_start=start,
            time_constraint_end=end,
            order_by_names=groups[:1] or None,
        )
        return request, labels, dimension_labels

    def _where(
        self,
        item: Filter,
        catalog: BusinessCatalog,
        by_field: dict[str, FieldDef],
        visible: frozenset[str],
    ) -> str:
        standard = {k: v for k, v in STANDARD_DIMENSIONS.items() if k != "node"}
        kind = "text"
        if item.field in standard:
            name = standard[item.field][0]
            if item.field == "applicant":
                kind = "text"
        elif item.field.startswith("field:"):
            field = by_field.get(item.field[6:])
            if field is None:
                raise AnalyticsError("dimension_unknown")
            if field.field_id not in visible:
                raise AnalyticsError("field_not_visible", 403)
            name, kind = f"instance__{field.column}", field.field_type
        else:
            raise AnalyticsError("dimension_unknown")
        template = (
            f"{{{{ TimeDimension('{name}', 'day') }}}}"
            if kind in ("date", "datetime")
            else f"{{{{ Dimension('{name}') }}}}"
        )
        symbol = {"eq": "=", "ne": "<>", "gt": ">", "ge": ">=", "lt": "<", "le": "<="}
        if item.op in NULL_OPERATORS:
            return f"{template} IS {'NOT ' if item.op == 'is_not_null' else ''}NULL"
        if item.op == "in":
            if not isinstance(item.value, list) or not 1 <= len(item.value) <= 50:
                raise AnalyticsError("filter_value_invalid")
            return f"{template} IN ({', '.join(literal(v, kind) for v in item.value)})"
        if item.value is None or isinstance(item.value, list):
            raise AnalyticsError("filter_value_invalid")
        if item.op in ("gt", "ge", "lt", "le") and kind not in (
            "integer",
            "decimal",
            "date",
            "datetime",
        ):
            raise AnalyticsError("filter_value_invalid")
        return f"{template} {symbol[item.op]} {literal(item.value, kind)}"

    def _compile(
        self,
        catalog: BusinessCatalog,
        request: MetricFlowQueryRequest,
        published: PublishedModel | None = None,
    ) -> str:
        engine = self._engine(catalog, published)
        try:
            return str(engine.explain(request).sql_statement.sql)
        except Exception as error:  # noqa: BLE001 - MetricFlow reports bad combinations by raising
            raise AnalyticsError("query_invalid") from error

    def _engine(
        self, catalog: BusinessCatalog, published: PublishedModel | None = None
    ) -> MetricFlowEngine:
        key = (
            catalog.business_id,
            catalog.version_ids,
            ",".join(f.column for f in catalog.fields),
            published.content_hash if published else "",
            catalog.node_limits,
            catalog.process_limit,
        )
        engine = self._engines.get(key)
        if engine is None:
            engine = build_engine(
                catalog.business_id,
                list(catalog.fields),
                published.content if published else None,
                catalog.node_limits,
                catalog.process_limit,
            )
            self._engines[key] = engine
        return engine

    def _run(self, sql: str) -> tuple[list[str], list[list[Any]]]:
        with self._connect() as connection:
            connection.execute(f"SET LOCAL statement_timeout = '{self._timeout}'")
            cursor = connection.execute(sql)  # type: ignore[call-overload,unused-ignore]
            columns = [d.name for d in cursor.description or ()]
            fetched = cursor.fetchmany(self._cap + 1)
        if len(fetched) > self._cap:
            raise AnalyticsError("result_too_large")
        return columns, [[_plain(v) for v in row] for row in fetched]


def _plain(value: Any) -> Any:
    if isinstance(value, Decimal):
        return None if not value.is_finite() else float(value)
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dt.datetime | dt.date):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    return value


ResolverFactory = Callable[[], ProcessScopeResolver]
