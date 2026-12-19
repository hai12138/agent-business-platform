# ruff: noqa: E501
"""Live 问数: queries over datasets read from their source at query time.

Path A (source pushdown): every touched dataset is live and from one PostgreSQL binding. The
flattened relations become inline subqueries of the compiled MetricFlow SQL and the scoped SELECT
runs on the source (read-only, bounded); nothing is created there.
Path B (temp tables): anything else. Only the needed columns are fetched (predicates pushed where
they are also enforced by the engine), loaded into session TEMP tables on the analytics writer
connection, queried through the normal engine, and dropped with the session."""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from zoneinfo import ZoneInfo

import psycopg
import sqlglot
from psycopg import sql
from sqlglot import exp

from agent_platform_api.capability.errors import CapabilityConflict
from agent_platform_api.datasets.domain import Dataset, DatasetDefinition
from agent_platform_api.datasets.key_integrity import duplicate_keys
from agent_platform_api.datasets.rest_plan import rest_plan
from agent_platform_api.datasets.storage import META, TableInfo, column_name, sql_type
from agent_platform_api.datasets.sync_rest import parse_temporal

from .domain import DataQaModel, split_field
from .engine import (
    DatasetFacts,
    QaError,
    QaExecutor,
    QueryOutcome,
    QueryRequest,
    _platform_naive,
    build_engine,
    descendants,
    flat_view,
    manifest_documents,
    vcol,
    view_sql,
)
from .live_guard import MAX_ROWS_PER_DATASET, TOO_LARGE, Deadline, SourceGuard

Path = Literal["stored", "pushdown", "temp", "process"]
StructuredJob = Callable[[QaExecutor, DataQaModel, dict[str, dict[str, str]]], QueryOutcome]
PUSHDOWN_SCHEMA = "qa_live"


@dataclass(frozen=True)
class LiveDataset:
    alias: str
    dataset: Dataset
    definition: DatasetDefinition
    reader: Any  # PostgresRowReader | RestRowReader
    page_size: int = 100  # REST page size from the dataset's live / sync config

    @property
    def source_key(self) -> str:
        return f"{self.dataset.source_id}:{self.dataset.binding_id}"

    @property
    def is_rest(self) -> bool:
        return self.dataset.kind == "rest_endpoint"


@dataclass(frozen=True)
class TimeWindow:
    """`start <= time field < end` in absolute time (the platform zone's day boundaries)."""

    field: str
    start: datetime | None
    end: datetime | None

    def as_range(self, field_type: str) -> tuple[str, Any, Any]:
        """The bounds typed for the source column (a date column compares with dates)."""
        if field_type == "date":
            return (
                self.field,
                self.start.date() if self.start else None,
                self.end.date() if self.end else None,
            )
        return (self.field, self.start, self.end)


@dataclass
class LiveReport:
    path: Path = "stored"
    fetched_rows: dict[str, int] = field(default_factory=dict)
    source_ms: int = 0


def touched_aliases(model: DataQaModel, request: QueryRequest) -> set[str]:
    below = descendants(model)
    by_name = {m.name: m for m in model.metrics}
    wanted = set(request.metrics)
    for name in list(wanted):
        metric = by_name.get(name)
        if metric is not None and metric.kind == "ratio":
            wanted |= {metric.numerator or "", metric.denominator or ""}
    touched: set[str] = set()
    for name in wanted:
        metric = by_name.get(name)
        if metric is not None:
            touched |= {metric.dataset, *below.get(metric.dataset, [])}
    return touched


def choose_path(touched: set[str], live: Mapping[str, LiveDataset]) -> Path:
    live_touched = [live[a] for a in touched if a in live]
    if not live_touched:
        return "stored"
    if len(live_touched) == len(touched) and not any(item.is_rest for item in live_touched):
        if len({item.source_key for item in live_touched}) == 1:
            return "pushdown"
    return "temp"


def needed_columns(
    model: DataQaModel,
    touched: set[str],
    request: QueryRequest,
    row_values: Mapping[str, Mapping[str, list[Any]]],
    definitions: Mapping[str, DatasetDefinition],
) -> dict[str, set[str]]:
    """Source columns each touched dataset must supply: metric fields, group-by, filters, row-rule
    fields, relation keys and the primary key."""
    need: dict[str, set[str]] = {a: set() for a in touched}

    def add(reference: str | None) -> None:
        if not reference:
            return
        alias, name = split_field(reference.partition("__")[0])
        if alias in need:
            need[alias].add(name)

    by_name = {m.name: m for m in model.metrics}
    wanted = set(request.metrics)
    for name in list(wanted):
        metric = by_name.get(name)
        if metric is not None and metric.kind == "ratio":
            wanted |= {metric.numerator or "", metric.denominator or ""}
    for name in wanted:
        metric = by_name.get(name)
        if metric is None:
            continue
        add(metric.field)
        add(metric.time_field)
        for condition in metric.filters:
            add(condition.field)
    for reference in request.group_by:
        add(reference)
    for query_filter in request.filters:
        add(query_filter.field)
    return complete_needs(model, need, row_values, definitions)


def complete_needs(
    model: DataQaModel,
    need: dict[str, set[str]],
    row_values: Mapping[str, Mapping[str, list[Any]]],
    definitions: Mapping[str, DatasetDefinition],
) -> dict[str, set[str]]:
    """Add row-rule fields, relation keys and the primary keys every flattened view needs."""
    for alias, fields in row_values.items():
        if alias in need:
            need[alias] |= set(fields)
    for relation in model.relations:
        if relation.from_alias in need and relation.to_alias in need:
            need[relation.from_alias] |= set(relation.from_fields)
            need[relation.to_alias] |= set(definitions[relation.to_alias].primary_key)
    for alias in need:
        definition = definitions[alias]
        need[alias] |= set(definition.primary_key) or {definition.fields[0].source_name}
        if len(definition.primary_key) != 1:
            need[alias].add(definition.fields[0].source_name)
    return need


def wanted_metrics(model: DataQaModel, request: QueryRequest) -> set[str]:
    """The requested metrics and the metrics a requested ratio is made of."""
    by_name = {m.name: m for m in model.metrics}
    wanted = set(request.metrics)
    for name in list(wanted):
        metric = by_name.get(name)
        if metric is not None and metric.kind == "ratio":
            wanted |= {metric.numerator or "", metric.denominator or ""}
    return wanted


def restricted_model(
    model: DataQaModel, touched: set[str], metrics: set[str] | None = None
) -> DataQaModel:
    """The model reduced to the touched datasets (and what only refers to them); with `metrics`,
    only those metrics, so no column is needed for a metric the query does not use."""
    data = model.model_dump(mode="json")
    data["datasets"] = [d for d in data["datasets"] if d["alias"] in touched]
    data["relations"] = [
        r for r in data["relations"] if r["from_alias"] in touched and r["to_alias"] in touched
    ]
    data["metrics"] = [
        m
        for m in data["metrics"]
        if m["dataset"] in touched and (metrics is None or m["name"] in metrics)
    ]
    data["synonyms"], data["examples"], data["row_rules"] = [], [], []
    return DataQaModel.model_validate(data)


def predicates_for(
    alias: str, request: QueryRequest, row_values: Mapping[str, Mapping[str, list[Any]]]
) -> dict[str, list[Any]]:
    """`field IN values` predicates of one dataset that the engine enforces anyway (query equality
    filters and row-rule allowed values), so pushing them to the source only saves rows."""
    found: dict[str, list[Any]] = {}
    for condition in request.filters:
        owner, name = split_field(condition.field)
        if owner != alias:
            continue
        if condition.op == "eq":
            found[name] = [condition.value]
        elif condition.op == "in" and isinstance(condition.value, list | tuple):
            found[name] = list(condition.value)
    for name, values in row_values.get(alias, {}).items():
        found[name] = [v for v in values if v in found[name]] if name in found else list(values)
    return found


class LiveRunner:
    def __init__(
        self,
        writer_dsn: str,
        guard: SourceGuard,
        *,
        timezone: str = "Asia/Shanghai",
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._writer, self._guard, self._timezone, self._clock = writer_dsn, guard, timezone, clock

    # -- fetching ---------------------------------------------------------------------------
    def _fetch(
        self,
        item: LiveDataset,
        columns: list[str],
        predicates: dict[str, list[Any]],
        window: TimeWindow | None,
        deadline: Deadline,
    ) -> list[tuple[Any, ...]]:
        deadline.check()
        started = self._clock()
        try:
            if item.is_rest:
                rows = self._fetch_rest(item, columns, deadline, window)
            else:
                rows = item.reader.read_filtered(
                    str(item.dataset.locator["schema"]),
                    str(item.dataset.locator["relation"]),
                    columns,
                    [(name, values) for name, values in predicates.items()],
                    MAX_ROWS_PER_DATASET,
                    int(max(1.0, deadline.remaining()) * 1000),
                    window.as_range(_type_of(item.definition, window.field)) if window else None,
                )
        except CapabilityConflict as error:
            code = str(error.args[0]) if error.args else "source_failed"
            if code == "page_limit":
                raise QaError("live_too_large", TOO_LARGE) from None
            if code == "rate_limited":
                raise QaError("source_failed", "数据源限流，请稍后再试") from None
            raise QaError("source_failed", "数据源暂时不可用，实时取数失败") from None
        if len(rows) > MAX_ROWS_PER_DATASET:
            raise QaError("live_too_large", TOO_LARGE)
        deadline.check()
        del started
        return [tuple(r) for r in rows]

    def _fetch_rest(
        self, item: LiveDataset, columns: list[str], deadline: Deadline, window: TimeWindow | None
    ) -> list[tuple[Any, ...]]:
        rest = item.definition.rest
        params = {p.purpose: p.name for p in rest.params} if rest else {}
        lower = (
            (params["time_from"], window.start.isoformat())
            if window and window.start and "time_from" in params
            else None
        )
        upper = (
            (params["time_to"], (window.end - timedelta(seconds=1)).isoformat())
            if window and window.end and "time_to" in params
            else None
        )
        kinds = {f.source_name: f.type for f in item.definition.fields}
        out: list[tuple[Any, ...]] = []
        for batch in item.reader.read_pages(
            str(item.dataset.locator["path"]),
            {},
            rest.list_path if rest else "",
            columns,
            page_size=item.page_size,
            time_window=(lower, upper),
            plan=rest_plan(item.definition, item.dataset.locator),
        ):
            out.extend(
                tuple(parse_temporal(v, kinds[c]) for v, c in zip(row, columns, strict=True))
                for row in batch
            )
            deadline.check()
            if len(out) > MAX_ROWS_PER_DATASET:
                raise QaError("live_too_large", TOO_LARGE)
        return out

    def _window(
        self, item: LiveDataset, model: DataQaModel, request: QueryRequest
    ) -> TimeWindow | None:
        """The query's days as a window on the dataset's declared time field, only when every
        metric on this dataset filters by that field. The engine compares the DAY of the time
        value (DATE_TRUNC) with the start and end dates in the platform zone, so the window is
        the start day's 00:00 up to (exclusive) the day after the end day, never narrower."""
        time_field = item.definition.time_field
        if not time_field or (request.start is None and request.end is None):
            return None
        metrics = [
            m for m in model.metrics if m.dataset == item.alias and m.name in request.metrics
        ]
        if not metrics or any(m.time_field != f"{item.alias}.{time_field}" for m in metrics):
            return None
        zone = ZoneInfo(self._timezone)
        start = _platform_naive(request.start)
        end = _platform_naive(request.end)
        return TimeWindow(
            time_field,
            datetime.combine(start.date(), datetime.min.time(), tzinfo=zone) if start else None,
            datetime.combine(end.date() + timedelta(days=1), datetime.min.time(), tzinfo=zone)
            if end
            else None,
        )

    # -- path B -----------------------------------------------------------------------------
    def run_temp(
        self,
        model: DataQaModel,
        request: QueryRequest,
        live: Mapping[str, LiveDataset],
        synced: Mapping[str, DatasetFacts],
        definitions: Mapping[str, DatasetDefinition],
        touched: set[str],
        row_values: Mapping[str, Mapping[str, list[Any]]],
        classifications: Mapping[str, str] | None,
        data_as_of: datetime | None,
        report: LiveReport,
        structured: StructuredJob | None = None,
        needs: dict[str, set[str]] | None = None,
        process_sql: Mapping[str, str] | None = None,
    ) -> QueryOutcome:
        """With `process_sql` the model is the dataset view of a model with process data: its
        process members are the caller-scoped subqueries, joined to the fetched live tables."""
        deadline = Deadline(clock=self._clock)
        need = needs or needed_columns(model, touched, request, row_values, definitions)
        sub = restricted_model(
            model, touched, set() if structured else wanted_metrics(model, request)
        )
        started = self._clock()
        with psycopg.connect(
            self._writer, options=f"-c TimeZone={self._timezone}", autocommit=True
        ) as connection:
            facts: dict[str, DatasetFacts] = {}
            try:
                for alias in sorted(touched):
                    if alias in live:
                        item = live[alias]
                        facts[alias] = self._load(
                            connection,
                            item,
                            sorted(need[alias]),
                            request,
                            model,
                            row_values,
                            deadline,
                            report,
                        )
                    else:
                        facts[alias] = synced[alias]
                for relation in sub.relations:  # live targets: keys are checked on the fetched rows
                    if relation.to_alias in live:
                        info = facts[relation.to_alias].table
                        keys = [
                            info.columns[k]["column"]
                            for k in definitions[relation.to_alias].primary_key
                        ]
                        if duplicate_keys(connection, info.schema, info.table, keys, 1):
                            raise QaError(
                                "relation_target_not_unique",
                                "被引用数据集的键不唯一，关联会放大结果",
                            )
                kinds: dict[str, dict[str, str]] = {}
                for alias in sorted(touched):
                    if process_sql:
                        from .process_exec import flatten_analytics_select, kinds_for

                        select = flatten_analytics_select(alias, sub, facts, process_sql)
                        connection.execute(
                            sql.SQL("CREATE TEMP VIEW {} AS {}").format(
                                sql.Identifier(flat_view(alias)),
                                sql.SQL(select.sql(dialect="postgres")),
                            )
                        )
                        kinds[alias] = kinds_for(alias, sub, facts)
                        continue
                    statement, kinds[alias] = view_sql("pg_temp", alias, sub, facts)
                    connection.execute(statement)
                report.source_ms = int((self._clock() - started) * 1000)
                engine = (
                    None
                    if structured
                    else build_engine(
                        manifest_documents("pg_temp", sub, facts, kinds),
                        [m.name for m in sub.metrics] + sorted(touched),
                    )
                )

                def runner(statement: str, limit: int) -> tuple[list[str], list[tuple[Any, ...]]]:
                    deadline.check()
                    with connection.transaction():
                        connection.execute("SET TRANSACTION READ ONLY")
                        connection.execute(
                            sql.SQL("SET LOCAL statement_timeout = {}").format(
                                sql.Literal(f"{max(1, int(deadline.remaining() * 1000))}ms")
                            )
                        )
                        cursor = connection.execute(statement)
                        return [d.name for d in cursor.description or []], list(
                            cursor.fetchmany(limit + 1)
                        )

                executor = QaExecutor("", "pg_temp", self._timezone, runner=runner)
                if structured:
                    return structured(executor, sub, kinds)
                assert engine is not None
                return executor.query(
                    engine, sub, kinds, request,
                    row_values=row_values, classifications=classifications, data_as_of=data_as_of,
                    # process rows are already caller-scoped (same rule as the process path)
                    null_groups=bool(process_sql),
                )  # fmt: skip
            except psycopg.errors.QueryCanceled:
                raise QaError("live_timeout", TOO_LARGE + "（查询超过时限）") from None
            finally:
                if process_sql:
                    for alias in sorted(touched):
                        connection.execute(
                            sql.SQL("DROP VIEW IF EXISTS pg_temp.{}").format(
                                sql.Identifier(flat_view(alias))
                            )
                        )
                for table in {facts[a].table.table for a in facts if a in live}:
                    connection.execute(
                        sql.SQL("DROP TABLE IF EXISTS pg_temp.{} CASCADE").format(
                            sql.Identifier(table)
                        )
                    )

    def _load(
        self,
        connection: psycopg.Connection[Any],
        item: LiveDataset,
        columns: list[str],
        request: QueryRequest,
        model: DataQaModel,
        row_values: Mapping[str, Mapping[str, list[Any]]],
        deadline: Deadline,
        report: LiveReport,
    ) -> DatasetFacts:
        predicates = {} if item.is_rest else predicates_for(item.alias, request, row_values)
        window = self._window(item, model, request)
        with self._guard.use(item.source_key):
            rows = self._fetch(item, columns, predicates, window, deadline)
        report.fetched_rows[item.alias] = len(rows)
        used: set[str] = set(META)
        mapping: dict[str, dict[str, Any]] = {
            name: {
                "column": column_name(name, used),
                "type": _type_of(item.definition, name),
                "active": True,
            }
            for name in columns
        }
        table = "t_" + item.alias
        connection.execute(
            sql.SQL(
                "CREATE TEMP TABLE {} ({}, _synced_at timestamptz NOT NULL DEFAULT now(), _deleted_at timestamptz NULL)"
            ).format(
                sql.Identifier(table),
                sql.SQL(", ").join(
                    sql.SQL("{} {}").format(
                        sql.Identifier(mapping[n]["column"]), sql.SQL(sql_type(mapping[n]["type"]))
                    )
                    for n in columns
                ),
            )
        )
        with connection.cursor() as cursor:
            with cursor.copy(
                sql.SQL("COPY {} ({}) FROM STDIN").format(
                    sql.Identifier(table),
                    sql.SQL(", ").join(sql.Identifier(mapping[n]["column"]) for n in columns),
                )
            ) as copy:
                for row in rows:
                    copy.write_row(row)
        return DatasetFacts(item.alias, item.definition, TableInfo("pg_temp", table, 0, mapping))

    # -- path A -----------------------------------------------------------------------------
    def run_pushdown(
        self,
        model: DataQaModel,
        request: QueryRequest,
        live: Mapping[str, LiveDataset],
        definitions: Mapping[str, DatasetDefinition],
        touched: set[str],
        row_values: Mapping[str, Mapping[str, list[Any]]],
        classifications: Mapping[str, str] | None,
        data_as_of: datetime | None,
        report: LiveReport,
        structured: StructuredJob | None = None,
        needs: dict[str, set[str]] | None = None,
    ) -> QueryOutcome:
        deadline = Deadline(clock=self._clock)
        need = needs or needed_columns(model, touched, request, row_values, definitions)
        sub = restricted_model(
            model, touched, set() if structured else wanted_metrics(model, request)
        )
        facts = {
            a: DatasetFacts(
                a,
                live[a].definition,
                TableInfo(
                    "src",
                    "t_" + a,
                    0,
                    {
                        n: {"column": n, "type": _type_of(live[a].definition, n), "active": True}
                        for n in sorted(need[a])
                    },
                ),
            )
            for a in touched
        }
        kinds = {a: view_sql(PUSHDOWN_SCHEMA, a, sub, facts)[1] for a in touched}
        sources = {f"vf_{a}": flatten_select(a, sub, facts, live) for a in touched}
        reader = next(iter(live[a] for a in touched)).reader
        source = next(iter(live[a] for a in touched)).source_key
        started = self._clock()
        try:
            with self._guard.use(source):
                self._check_targets(sub, live, definitions, reader)

                def runner(statement: str, limit: int) -> tuple[list[str], list[tuple[Any, ...]]]:
                    deadline.check()
                    try:
                        found: tuple[list[str], list[tuple[Any, ...]]] = reader.run_select(
                            source_dialect(reader, statement),
                            limit,
                            int(max(1.0, min(15.0, deadline.remaining())) * 1000),
                        )
                        return found
                    except CapabilityConflict:
                        raise QaError("source_failed", "数据源暂时不可用，实时取数失败") from None

                executor = QaExecutor(
                    "", PUSHDOWN_SCHEMA, self._timezone, runner=runner, sources=sources
                )
                if structured:
                    return structured(executor, sub, kinds)
                engine = build_engine(
                    manifest_documents(PUSHDOWN_SCHEMA, sub, facts, kinds),
                    [m.name for m in sub.metrics] + sorted(touched),
                )
                outcome = executor.query(
                    engine, sub, kinds, request,
                    row_values=row_values, classifications=classifications, data_as_of=data_as_of,
                )  # fmt: skip
        finally:
            report.source_ms = int((self._clock() - started) * 1000)
        return outcome

    def _check_targets(
        self,
        sub: DataQaModel,
        live: Mapping[str, LiveDataset],
        definitions: Mapping[str, DatasetDefinition],
        reader: Any,
    ) -> None:
        for relation in sub.relations:
            target = live[relation.to_alias]
            try:
                unique = reader.key_is_unique(
                    str(target.dataset.locator["schema"]),
                    str(target.dataset.locator["relation"]),
                    list(definitions[relation.to_alias].primary_key),
                )
            except CapabilityConflict:
                raise QaError("source_failed", "数据源暂时不可用，实时取数失败") from None
            if not unique:
                raise QaError(
                    "relation_target_not_unique", "被引用数据集的键不唯一，关联会放大结果"
                )


def source_dialect(reader: Any, statement: str) -> str:
    """The platform builds PostgreSQL SQL; a MySQL source gets it transpiled."""
    if getattr(reader, "dialect", "postgres") != "mysql":
        return statement
    try:
        return sqlglot.transpile(statement, read="postgres", write="mysql")[0]
    except sqlglot.errors.SqlglotError:
        raise QaError("source_failed", "该查询无法转换为 MySQL 语法，实时取数失败") from None


def _type_of(definition: DatasetDefinition, name: str) -> str:
    return next(f.type for f in definition.fields if f.source_name == name)


def flatten_select(
    alias: str,
    model: DataQaModel,
    facts: Mapping[str, DatasetFacts],
    live: Mapping[str, LiveDataset],
) -> exp.Select:
    """The flattened relations of `alias` as one inline SELECT on the source (sqlglot identifiers)."""
    below = descendants(model)[alias]
    members = [alias, *below]
    parents: dict[str, str] = {}
    for member in below:
        parents[member] = next(
            r.from_alias
            for r in model.relations
            if r.to_alias == member and (r.from_alias == alias or r.from_alias in below)
        )

    def table(member: str) -> exp.Table:
        locator = live[member].dataset.locator
        return exp.Table(
            this=exp.to_identifier(str(locator["relation"]), quoted=True),
            db=exp.to_identifier(str(locator["schema"]), quoted=True),
            alias=exp.TableAlias(this=exp.to_identifier(member, quoted=True)),
        )

    columns: list[Any] = []
    for member in members:
        for source_name in facts[member].table.columns:
            columns.append(
                exp.alias_(
                    exp.column(source_name, table=member, quoted=True),
                    vcol(member, source_name),
                    quoted=True,
                )
            )
    columns.append(exp.alias_(exp.Anonymous(this="now"), alias + "_loadedat", quoted=True))
    select = exp.select(*columns).from_(table(alias))
    relation_of = {(r.from_alias, r.to_alias): r for r in model.relations}
    for member in below:
        relation = relation_of[(parents[member], member)]
        keys = facts[member].definition.primary_key
        condition: exp.Expression | None = None
        for source, key in zip(relation.from_fields, keys, strict=True):
            part = exp.EQ(
                this=exp.column(source, table=parents[member], quoted=True),
                expression=exp.column(key, table=member, quoted=True),
            )
            condition = part if condition is None else exp.And(this=condition, expression=part)
        select = select.join(table(member), on=condition, join_type="left")
    return select


_ = (sqlglot, UTC)
