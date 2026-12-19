"""问数 model views, MetricFlow manifest and scoped read-only query execution.

Every dataset gets a *flattened* view `vf_<alias>`: its own fields plus every descendant reachable
along many-to-one relations (LEFT JOIN, row count asserted unchanged), all columns named
`<dataset alias>_<column>`. MetricFlow then never plans a join (no hop limit, no fan-out) and the
same dimension name reaches every fact that includes it, so cross-table measures share group-by
names. Row rules and filters become structured conditions on those columns, which also removes
out-of-scope rows from the fact side (no NULL-group leak); `ScopeGuard` still checks the result."""

from __future__ import annotations

import logging
import re
import textwrap
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

import psycopg
import yaml  # type: ignore[import-untyped]
from metricflow.engine.metricflow_engine import MetricFlowEngine, MetricFlowQueryRequest
from metricflow_semantic_interfaces.parsing.dir_to_model import (
    parse_yaml_files_to_semantic_manifest,
)
from metricflow_semantic_interfaces.parsing.objects import YamlConfigFile
from metricflow_semantic_interfaces.transformations.semantic_manifest_transformer import (
    PydanticSemanticManifestTransformer,
)
from metricflow_semantic_interfaces.validations.semantic_manifest_validator import (
    SemanticManifestValidator,
)
from metricflow_semantics.model.semantic_manifest_lookup import SemanticManifestLookup
from psycopg import sql

from agent_platform_api.analytics.multi_scope import (
    Condition,
    Scope,
    ScopeGuard,
    ScopeInjector,
    condition_expression,
)
from agent_platform_api.analytics.semantic import _PlanOnlyClient
from agent_platform_api.datasets.domain import DatasetDefinition
from agent_platform_api.datasets.storage import TableInfo

from .domain import DataQaModel, ModelDataset, ModelMetric, ProcessSource, split_field

logger = logging.getLogger(__name__)
KIND_SQL = {
    "integer": "bigint",
    "decimal": "numeric",
    "boolean": "boolean",
    "date": "date",
    "datetime": "timestamptz",
}
AGG = {
    "sum": "sum",
    "avg": "average",
    "max": "max",
    "min": "min",
    "count_distinct": "count_distinct",
}


class QaError(Exception):
    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(code)
        self.code, self.message = code, message or code


@dataclass(frozen=True)
class DatasetFacts:
    alias: str
    definition: DatasetDefinition
    table: TableInfo


def _platform_naive(value: datetime | None) -> datetime | None:
    """MetricFlow time constraints are wall-clock times of the platform time zone."""
    if value is None or value.tzinfo is None:
        return value
    return value.astimezone(ZoneInfo("Asia/Shanghai")).replace(tzinfo=None)


def entity_name(alias: str) -> str:
    """MetricFlow entity name: at least two characters, so one-letter aliases stay valid."""
    return "t_" + alias


def vcol(alias: str, source: str) -> str:
    """`<alias>_<name>`: lowercase letters, digits and single underscores (MetricFlow names)."""
    name = re.sub(r"_+", "_", re.sub(r"[^a-z0-9_]", "_", source.lower())).strip("_")[:40]
    return alias + "_" + (name.strip("_") or "x")


def flat_view(alias: str) -> str:
    return "vf_" + alias


def descendants(model: DataQaModel) -> dict[str, list[str]]:
    """alias → all aliases reachable along relations (itself excluded), each exactly once."""
    out: dict[str, list[str]] = {}
    edges: dict[str, list[str]] = {}
    for relation in model.relations:
        edges.setdefault(relation.from_alias, []).append(relation.to_alias)
    holders: list[ModelDataset | ProcessSource] = [*model.datasets, *model.processes]
    for dataset in holders:
        order: list[str] = []
        stack = list(reversed(edges.get(dataset.alias, [])))
        while stack:
            current = stack.pop()
            if current == dataset.alias:
                raise QaError("relation_cycle", "引用关系出现了循环")
            if current in order:
                raise QaError("relation_ambiguous", "同一个数据集经多条路径被引用，请保留一条关系")
            order.append(current)
            stack.extend(reversed(edges.get(current, [])))
        out[dataset.alias] = order
    return out


def _quote(name: str) -> sql.Identifier:
    return sql.Identifier(name)


def view_sql(
    schema: str, alias: str, model: DataQaModel, facts: Mapping[str, DatasetFacts]
) -> tuple[sql.Composed, dict[str, str]]:
    """CREATE VIEW statement and its column → kind map for the flattened view of `alias`."""
    below = descendants(model)[alias]
    members = [alias, *below]
    relation_of = {(r.from_alias, r.to_alias): r for r in model.relations}
    parents: dict[str, str] = {}
    for member in below:
        parent = next(
            (
                r.from_alias
                for r in model.relations
                if r.to_alias == member and (r.from_alias == alias or r.from_alias in below)
            ),
            None,
        )
        if parent is None:
            raise QaError("relation_ambiguous", "引用关系不连通")
        parents[member] = parent
    selects: list[sql.Composable] = []
    kinds: dict[str, str] = {}
    for member in members:
        item = facts[member]
        for f in item.definition.fields:
            column = item.table.columns.get(f.source_name)
            if column is None or not column.get("active", True):
                continue
            selects.append(
                sql.SQL("{}.{} AS {}").format(
                    _quote(member), _quote(column["column"]), _quote(vcol(member, f.source_name))
                )
            )
            kinds[vcol(member, f.source_name)] = f.type
    own = facts[alias]
    selects.append(
        sql.SQL("{}._synced_at AS {}").format(_quote(alias), _quote(alias + "_loadedat"))
    )
    kinds[alias + "_loadedat"] = "datetime"
    joins: list[sql.Composable] = []
    for member in below:
        relation = relation_of[(parents[member], member)]
        target = facts[member]
        keys = target.definition.primary_key
        on = (
            sql.SQL(" AND ").format()
            if False
            else sql.SQL(" AND ").join(
                sql.SQL("{}.{} = {}.{}").format(
                    _quote(parents[member]),
                    _quote(facts[parents[member]].table.columns[source]["column"]),
                    _quote(member),
                    _quote(target.table.columns[key]["column"]),
                )
                for source, key in zip(relation.from_fields, keys, strict=True)
            )
        )
        joins.append(
            sql.SQL(" LEFT JOIN {} AS {} ON {} AND {}._deleted_at IS NULL").format(
                sql.Identifier(target.table.schema, target.table.table),
                _quote(member),
                on,
                _quote(member),
            )
        )
    statement = sql.SQL(
        "CREATE OR REPLACE VIEW {} AS SELECT {} FROM {} AS {}{} WHERE {}._deleted_at IS NULL"
    ).format(
        sql.Identifier(schema, flat_view(alias)),
        sql.SQL(", ").join(selects),
        sql.Identifier(own.table.schema, own.table.table),
        _quote(alias),
        sql.SQL("").join(joins),
        _quote(alias),
    )
    return statement, kinds


def create_views(
    connection: psycopg.Connection[Any],
    schema: str,
    reader_role: str,
    model: DataQaModel,
    facts: Mapping[str, DatasetFacts],
) -> dict[str, dict[str, str]]:
    """Create the schema (definer function) and every flattened view; assert many-to-one safety."""
    connection.execute("SELECT analytics.create_qa_schema(%s, %s)", (schema, reader_role))
    created: dict[str, dict[str, str]] = {}
    for dataset in model.datasets:
        statement, kinds = view_sql(schema, dataset.alias, model, facts)
        connection.execute(statement)
        connection.execute(
            sql.SQL("GRANT SELECT ON {} TO {}").format(
                sql.Identifier(schema, flat_view(dataset.alias)), sql.Identifier(reader_role)
            )
        )
        own = facts[dataset.alias].table
        counts = connection.execute(
            sql.SQL(
                "SELECT (SELECT count(*) FROM {} WHERE _deleted_at IS NULL),"
                " (SELECT count(*) FROM {})"
            ).format(
                sql.Identifier(own.schema, own.table),
                sql.Identifier(schema, flat_view(dataset.alias)),
            )
        ).fetchone()
        if counts is None or counts[0] != counts[1]:
            raise QaError("relation_target_not_unique", "被引用数据集的键不唯一，关联会放大结果")
        created[dataset.alias] = kinds
    return created


def _filter_expression(metric: ModelMetric, alias: str) -> str | None:
    if not metric.filters:
        return None
    parts = []
    for item in metric.filters:
        target_alias, name = split_field(item.field)
        value: Any = list(item.value) if isinstance(item.value, tuple) else item.value
        condition = Condition(vcol(target_alias, name), item.op, value)
        parts.append(condition_expression(condition).sql(dialect="postgres"))
    return " AND ".join(parts)


def manifest_documents(
    schema: str,
    model: DataQaModel,
    facts: Mapping[str, DatasetFacts],
    kinds: Mapping[str, Mapping[str, str]],
) -> list[dict[str, Any]]:
    docs: list[dict[str, Any]] = [
        {
            "project_configuration": {
                "time_spine_table_configurations": [
                    {"location": "analytics_views.time_spine", "column_name": "ds", "grain": "day"}
                ]
            }
        }
    ]
    measures_of: dict[str, list[dict[str, Any]]] = {d.alias: [] for d in model.datasets}
    metric_docs: list[dict[str, Any]] = []
    simple = [m for m in model.metrics if m.kind != "ratio"]
    for metric in simple:
        if metric.dataset not in measures_of:
            raise QaError("metric_dataset_unknown", "指标引用了未选用的数据集")
        condition = _filter_expression(metric, metric.dataset)
        if metric.kind == "count":
            expr = f"CASE WHEN {condition} THEN 1 ELSE 0 END" if condition else "1"
            agg = "sum"
        else:
            assert metric.field is not None
            alias, name = split_field(metric.field)
            column = vcol(alias, name)
            if column not in kinds[metric.dataset]:
                raise QaError(
                    "metric_field_unreachable",
                    f"指标“{metric.name}”的字段 {metric.field} 不在所属数据集或其引用的数据集中",
                )
            expr = f"CASE WHEN {condition} THEN {column} END" if condition else column
            agg = AGG[metric.kind]
        time_column = (
            vcol(*split_field(metric.time_field))
            if metric.time_field
            else effective_time_column(metric.dataset, facts, kinds)
        )
        measures_of[metric.dataset].append(
            {
                "name": "m_" + metric.name,
                "expr": expr,
                "agg": agg,
                "agg_time_dimension": time_column,
            }
        )
        metric_docs.append(
            {
                "metric": {
                    "name": metric.name,
                    "label": metric.label,
                    "type": "simple",
                    "type_params": {"measure": "m_" + metric.name},
                }
            }
        )
    for metric in model.metrics:
        if metric.kind == "ratio":
            metric_docs.append(
                {
                    "metric": {
                        "name": metric.name,
                        "label": metric.label,
                        "type": "ratio",
                        "type_params": {
                            "numerator": {"name": metric.numerator},
                            "denominator": {"name": metric.denominator},
                        },
                    }
                }
            )
    for dataset in model.datasets:
        alias = dataset.alias
        columns = kinds[alias]
        dims: list[dict[str, Any]] = []
        for column, kind in columns.items():
            if kind in ("date", "datetime"):
                dims.append(
                    {"name": column, "type": "time", "type_params": {"time_granularity": "day"}}
                )
            else:
                dims.append({"name": column, "type": "categorical"})
        key = facts[alias].definition.primary_key
        entity = (
            {"name": entity_name(alias), "type": "primary", "expr": vcol(alias, key[0])}
            if len(key) == 1
            else {
                "name": entity_name(alias),
                "type": "natural",
                "expr": vcol(alias, facts[alias].definition.fields[0].source_name),
            }
        )
        document: dict[str, Any] = {
            "name": "sm_" + alias,
            "node_relation": {"schema_name": schema, "alias": flat_view(alias)},
            "entities": [entity],
            "dimensions": dims,
        }
        if measures_of[alias]:
            document["measures"] = measures_of[alias]
            document["defaults"] = {"agg_time_dimension": alias + "_loadedat"}
        docs.append({"semantic_model": document})
    return docs + metric_docs


def _reason(messages: Sequence[str], names: Sequence[str]) -> str:
    """A short Chinese category for a rejected manifest; never SQL, paths or raw messages."""
    text = " ".join(messages)
    if "does not match" in text or "pattern" in text:
        category = "名称格式不符合要求（别名、指标名只用小写字母、数字、单下划线）"
    elif "primary entity" in text or "entity" in text:
        category = "数据集的主键设置不被语义引擎接受"
    elif "metric" in text.lower() or "measure" in text.lower():
        category = "指标定义不被语义引擎接受"
    elif "dimension" in text.lower():
        category = "维度定义不被语义引擎接受"
    else:
        category = "语义清单校验未通过"
    involved = sorted({n for n in names if n and n in text})
    return category + ("；涉及：" + "、".join(involved[:5]) if involved else "")


def build_engine(
    documents: Sequence[Mapping[str, Any]], names: Sequence[str] = ()
) -> MetricFlowEngine:
    text = textwrap.dedent(
        "\n---\n".join(
            yaml.safe_dump(dict(d), allow_unicode=True, sort_keys=False) for d in documents
        )
    )
    parsed = parse_yaml_files_to_semantic_manifest(
        [YamlConfigFile(filepath="dataqa.yaml", contents=text)]
    )
    if parsed.issues.has_blocking_issues:
        issues = str(parsed.issues)
        logger.warning("dataqa manifest unparsable: %s", issues[:2000])
        raise QaError("manifest_invalid", "问数模型无法生成语义清单：" + _reason([issues], names))
    manifest = PydanticSemanticManifestTransformer.transform(parsed.semantic_manifest)
    result = SemanticManifestValidator().validate_semantic_manifest(manifest)
    if result.has_blocking_issues:
        messages = [e.message for e in result.errors]
        logger.warning("dataqa manifest rejected: %s", messages)
        raise QaError(
            "manifest_invalid", "问数模型的语义清单校验未通过：" + _reason(messages, names)
        )
    return MetricFlowEngine(
        semantic_manifest_lookup=SemanticManifestLookup(manifest), sql_client=_PlanOnlyClient()
    )


@dataclass(frozen=True)
class QueryFilter:
    field: str  # "<alias>.<source name>"
    op: str
    value: Any


@dataclass(frozen=True)
class OrderItem:
    key: str  # a metric name or a group-by reference
    desc: bool = False


@dataclass(frozen=True)
class QueryRequest:
    metrics: tuple[str, ...]
    group_by: tuple[str, ...] = ()  # "<alias>.<source name>" or "<alias>.<source name>__<grain>"
    filters: tuple[QueryFilter, ...] = ()
    start: datetime | None = None
    end: datetime | None = None
    limit: int = 1000
    order_by: tuple[OrderItem, ...] = ()  # metric name or group-by reference, asc / desc
    top_n: int | None = (
        None  # keep only the first N rows after ordering (the cap above still holds)
    )


@dataclass
class QueryOutcome:
    columns: list[str]
    rows: list[tuple[Any, ...]]
    masked_columns: list[str]
    data_as_of: datetime | None
    duration_ms: int
    sql: str = field(repr=False, default="")


def column_of(reference: str) -> str:
    """Flattened view column of `<alias>.<source name>[__grain]`."""
    base = reference.partition("__")[0]
    alias, name = split_field(base)
    return vcol(alias, name)


def group_by_name(reference: str, fact: str) -> str:
    """MetricFlow group-by item for one fact: `<fact>__<column>[__grain]`."""
    _, _, grain = reference.partition("__")
    return entity_name(fact) + "__" + column_of(reference) + ("__" + grain if grain else "")


def canonical(reference: str) -> str:
    """Output column name shared by every fact: `qa__<column>[__grain]`."""
    _, _, grain = reference.partition("__")
    return "qa__" + column_of(reference) + ("__" + grain if grain else "")


def scopes_for(
    model: DataQaModel,
    kinds: Mapping[str, Mapping[str, str]],
    row_values: Mapping[str, Mapping[str, list[str | int]]],
    filters: Sequence[QueryFilter],
) -> dict[str, Scope]:
    """Structured conditions per flattened view: row rules and typed filters, on every view that
    carries the column (descendant columns are inside the fact's view)."""
    scopes: dict[str, list[Condition]] = {}
    for alias, by_field in row_values.items():
        for name, values in by_field.items():
            column = vcol(alias, name)
            for dataset in model.datasets:
                if column in kinds[dataset.alias]:
                    scopes.setdefault(flat_view(dataset.alias), []).append(
                        Condition(column, "in", list(values))
                    )
    for item in filters:
        column = column_of(item.field)
        holders = [d.alias for d in model.datasets if column in kinds[d.alias]]
        if not holders:
            raise QaError("filter_field_unknown", "过滤字段不属于所选数据集")
        value = list(item.value) if isinstance(item.value, tuple | list) else item.value
        for alias in holders:
            scopes.setdefault(flat_view(alias), []).append(Condition(column, item.op, value))  # type: ignore[arg-type]
    return {name: Scope(tuple(conditions)) for name, conditions in scopes.items()}


class QaExecutor:
    def __init__(
        self,
        reader_dsn: str,
        schema: str,
        timezone: str = "Asia/Shanghai",
        timeout: str = "15s",
        *,
        runner: Callable[[str, int], tuple[list[str], list[tuple[Any, ...]]]] | None = None,
        sources: Mapping[str, Any] | None = None,
    ) -> None:
        self._runner, self._sources = runner, dict(sources or {})
        self._dsn, self._schema, self._timezone, self._timeout = (
            reader_dsn,
            schema,
            timezone,
            timeout,
        )

    def _run(self, rewritten: str, limit: int) -> tuple[list[str], list[tuple[Any, ...]]]:
        if self._runner is not None:
            columns, rows = self._runner(rewritten, limit)
            if len(rows) > limit:
                raise QaError("row_limit", "结果超过行数上限，请缩小范围或增加过滤")
            return columns, [tuple(r) for r in rows]
        with psycopg.connect(self._dsn, options=f"-c TimeZone={self._timezone}") as connection:
            with connection.transaction():
                connection.execute("SET TRANSACTION READ ONLY")
                connection.execute(
                    sql.SQL("SET LOCAL statement_timeout = {}").format(sql.Literal(self._timeout))
                )
                cursor = connection.execute(rewritten)
                columns = [d.name for d in cursor.description or []]
                rows = cursor.fetchmany(limit + 1)
        if len(rows) > limit:
            raise QaError("row_limit", "结果超过行数上限，请缩小范围或增加过滤")
        return columns, [tuple(r) for r in rows]

    def run_structured(
        self,
        model: DataQaModel,
        kinds: Mapping[str, Mapping[str, str]],
        base: str,
        build: Callable[[str], Any],
        *,
        row_values: Mapping[str, Mapping[str, list[str | int]]] | None = None,
        conditions: Sequence[Condition] = (),
        limit: int,
        strict_columns: Sequence[str] = (),
        functions: Sequence[str] = (),
    ) -> QueryOutcome:
        """One platform-built SELECT over the flattened view of `base` (explore). Row rules and the
        structured conditions are injected as scopes; the statement carries no caller text."""
        scopes = scopes_for(model, kinds, row_values or {}, ())
        view = flat_view(base)
        if conditions:
            scopes[view] = Scope((*scopes.get(view, Scope()).all_of, *conditions))
        views = {flat_view(d.alias) for d in model.datasets}
        injector = ScopeInjector(
            self._schema, views | {"time_spine"}, scopes, allowed_functions=functions,
            sources=self._sources,
        )  # fmt: skip
        try:
            rewritten = injector.rewrite(build(self._schema).sql(dialect="postgres"))
        except QaError:
            raise
        except Exception as error:  # noqa: BLE001
            raise QaError("query_invalid", "查询未通过安全检查或无法编译") from error
        started = time.perf_counter()
        columns, rows = self._run(rewritten, limit)
        if strict_columns:
            ScopeGuard.from_nullable({c: False for c in strict_columns if c in columns}).check(
                columns, rows
            )
        return QueryOutcome(
            columns, rows, [], None, int((time.perf_counter() - started) * 1000), rewritten
        )

    def query(
        self,
        engine: MetricFlowEngine,
        model: DataQaModel,
        kinds: Mapping[str, Mapping[str, str]],
        request: QueryRequest,
        *,
        row_values: Mapping[str, Mapping[str, list[str | int]]] | None = None,
        no_rows: bool = False,
        classifications: Mapping[str, str] | None = None,
        data_as_of: datetime | None = None,
        null_groups: bool = False,
    ) -> QueryOutcome:
        """One MetricFlow query per dataset (each measure aggregates on its own table, so nothing
        fans out); results are joined on the shared dimension values."""
        by_name = {m.name: m for m in model.metrics}
        if not request.metrics or any(name not in by_name for name in request.metrics):
            raise QaError("metric_unknown", "指标不存在")
        canonical_names = [canonical(g) for g in request.group_by]
        scopes = scopes_for(model, kinds, row_values or {}, request.filters)
        views = {flat_view(d.alias) for d in model.datasets}
        injector = ScopeInjector(
            self._schema,
            views | {"time_spine"},
            scopes,
            allowed_functions=(),
            sources=self._sources,
        )
        groups: dict[str, list[str]] = {}
        for name in request.metrics:
            groups.setdefault(by_name[name].dataset, []).append(name)
        plans: list[tuple[str, list[str], str]] = []
        for fact, metrics in groups.items():
            names = [group_by_name(g, fact) for g in request.group_by]
            if any(column_of(g) not in kinds[fact] for g in request.group_by):
                raise QaError(
                    "query_unreachable",
                    "指标“" + "、".join(metrics) + "”所在的数据集无法按所选维度分组"
                    "（没有引用关系，或需要一对多展开）",
                )
            try:
                ordered = (
                    [
                        ("-" if item.desc else "")
                        + (item.key if item.key in by_name else group_by_name(item.key, fact))
                        for item in request.order_by
                    ]
                    if len(groups) == 1 and request.order_by
                    else None
                )
                flow = MetricFlowQueryRequest.create(
                    metric_names=metrics,
                    group_by_names=names,
                    time_constraint_start=_platform_naive(request.start),
                    time_constraint_end=_platform_naive(request.end),
                    order_by_names=ordered,
                    limit=(request.top_n if ordered and request.top_n else request.limit + 1),
                )
                compiled = str(engine.explain(flow).sql_statement.sql)
                plans.append((fact, metrics, injector.rewrite(compiled)))
            except QaError:
                raise
            except Exception as error:  # noqa: BLE001
                raise QaError("query_invalid", "查询未通过安全检查或无法编译") from error
        if no_rows:
            return QueryOutcome([], [], [], data_as_of, 0)
        started = time.perf_counter()
        merged: dict[tuple[Any, ...], dict[str, Any]] = {}
        for fact, metrics, rewritten in plans:
            columns, rows = self._run(rewritten, request.limit)
            dims = [group_by_name(g, fact) for g in request.group_by]
            if not null_groups:
                ScopeGuard.from_nullable({c: False for c in columns if c in dims}).check(
                    columns, rows
                )
            for row in rows:
                record = dict(zip(columns, row, strict=True))
                key = tuple(record[d] for d in dims)
                target = merged.setdefault(key, {})
                for metric in metrics:
                    target[metric] = record[metric]
        if len(merged) > request.limit:
            raise QaError("row_limit", "结果超过行数上限，请缩小范围或增加过滤")
        out_columns = [*canonical_names, *request.metrics]
        out_rows = [
            (*key, *(values.get(m) for m in request.metrics))
            for key, values in sorted(merged.items(), key=lambda item: _group_order(item[0]))
        ]
        if not request.group_by:
            if not out_rows:
                out_rows = [tuple(None for _ in request.metrics)]
            out_rows = [
                tuple(
                    0 if value is None and by_name[name].kind in ZERO_WHEN_EMPTY else value
                    for name, value in zip(request.metrics, row, strict=True)
                )
                for row in out_rows
            ]
        elif request.order_by:
            out_rows = _ordered(out_rows, out_columns, request, canonical_names)
        if request.top_n:
            out_rows = out_rows[: request.top_n]
        masked = [
            c for c in out_columns if (classifications or {}).get(c) in ("Sensitive", "Restricted")
        ]
        return QueryOutcome(
            out_columns,
            out_rows,
            masked,
            data_as_of,
            int((time.perf_counter() - started) * 1000),
            "\n".join(p[2] for p in plans),
        )


ZERO_WHEN_EMPTY = ("count", "count_distinct", "sum")


def effective_time_column(
    alias: str,
    facts: Mapping[str, DatasetFacts],
    kinds: Mapping[str, Mapping[str, str]] | None = None,
) -> str:
    """The dataset's own time field when it has one; the load time only as an internal default
    that a time-filtered question never uses (see `metric_time_field`)."""
    item = facts.get(alias)
    field = item.definition.time_field if item is not None else None
    if field and (kinds is None or vcol(alias, field) in kinds.get(alias, {})):
        return vcol(alias, field)
    return alias + "_loadedat"


def metric_time_field(
    model: DataQaModel, name: str, definitions: Mapping[str, DatasetDefinition]
) -> str | None:
    """The time field a metric is cut by: its own, else its dataset's; ratios need both parts."""
    by_name = {m.name: m for m in model.metrics}
    metric = by_name.get(name)
    if metric is None:
        return None
    if metric.kind == "ratio":
        parts = [
            metric_time_field(model, part, definitions)
            for part in (metric.numerator, metric.denominator)
            if part
        ]
        return parts[0] if parts and all(parts) else None
    if metric.time_field:
        return metric.time_field
    definition = definitions.get(metric.dataset)
    return (
        f"{metric.dataset}.{definition.time_field}"
        if definition and definition.time_field
        else None
    )


def require_time_fields(
    model: DataQaModel, request: QueryRequest, definitions: Mapping[str, DatasetDefinition]
) -> None:
    """A question that filters or groups by time needs a time field for every metric it asks."""
    timed = (
        request.start is not None
        or request.end is not None
        or any("__" in g for g in request.group_by)
    )
    if not timed:
        return
    missing = [m for m in request.metrics if metric_time_field(model, m, definitions) is None]
    if missing:
        raise QaError(
            "time_field_missing",
            "指标“"
            + "、".join(missing)
            + "”没有统计时间字段，数据集也没有时间字段，不能按时间筛选或分组；"
            + "请在指标或数据集上设置时间字段",
        )


def _group_order(key: tuple[Any, ...]) -> tuple[Any, ...]:
    """Dates and datetimes sort as time; every other value keeps the text order."""
    return tuple(
        (0, value) if isinstance(value, datetime | date) else (1, str(value)) for value in key
    )


def _ordered(
    rows: list[tuple[Any, ...]],
    columns: list[str],
    request: QueryRequest,
    canonical_names: list[str],
) -> list[tuple[Any, ...]]:
    result = list(rows)
    for item in reversed(request.order_by):
        name = item.key if item.key in request.metrics else canonical(item.key)
        if name not in columns:
            raise QaError("order_unknown", "排序字段必须是已选的指标或分组字段")
        index = columns.index(name)
        present = [row for row in result if row[index] is not None]
        absent = [row for row in result if row[index] is None]
        present.sort(
            key=lambda row: (
                row[index]
                if isinstance(row[index], int | float | Decimal | date)
                else str(row[index])
            ),
            reverse=item.desc,
        )
        result = present + absent
    return result


def dataqa_schema(model_version_id: UUID) -> str:
    return "qa_" + model_version_id.hex[:16]
