"""Running 问数 queries over process data, usable by the query service and the accuracy worker.

Process aliases have no static views: every touched flat view is a platform-built SELECT (caller-
scoped process subqueries + stored datasets) handed to the executor as `sources`."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.datasets.storage import TableInfo

from .domain import DataQaModel
from .engine import (
    DatasetFacts,
    QaError,
    QaExecutor,
    QueryOutcome,
    QueryRequest,
    build_engine,
    flat_view,
    manifest_documents,
)
from .live import restricted_model
from .process_exec import flatten_analytics_select, kinds_for
from .process_sql import scoped_process_sql
from .viewsets import dataset_view

if TYPE_CHECKING:
    from agent_platform_api.analytics.execution import ProcessAnalytics

# business form field types as a 问数 model pins them (`file` fields are never offered)
PROCESS_PIN_TYPES: dict[str, str | None] = {"choice": "enum", "file": None}


def as_datasets(model: DataQaModel) -> DataQaModel:
    """For execution only: process sources join the dataset list (their facts are virtual), so
    the engine's per-alias machinery (manifest, scopes, kinds) covers them unchanged."""
    data = model.model_dump(mode="json")
    data["datasets"] = [
        *data["datasets"],
        *(
            {"alias": p["alias"], "dataset_id": p["business_id"], "revision": 1}
            for p in data.get("processes", [])
        ),
    ]
    data["processes"] = []
    return DataQaModel.model_validate(data)


def process_sql_for(
    process: ProcessAnalytics | None, model: DataQaModel, aliases: set[str], subject: Subject
) -> tuple[dict[str, str], datetime | None]:
    """Caller-scoped SQL per touched process alias (the audited process analytics scope), and the
    projection's data-as-of time."""
    if process is None:
        raise QaError("dataqa_unavailable", "流程数据分析未配置，不能查询流程数据")
    found: dict[str, str] = {}
    for source in model.processes:
        if source.alias not in aliases:
            continue
        try:
            scope = process._scopes.resolve(subject, source.business_id)
        except AccessDeniedError:
            raise QaError("process_forbidden", "你没有查看该业务流程数据的权限") from None
        try:
            catalog = process.load_catalog(source.business_id)
        except Exception as error:  # noqa: BLE001
            raise QaError("process_not_ready", "流程数据还没有准备好，请稍后再试") from error
        handled, applicant = process._handled(scope)
        columns = [
            {
                "field_id": f.field_id,
                "column": f.column,
                "field_type": PROCESS_PIN_TYPES.get(f.field_type, f.field_type) or "",
            }
            for f in catalog.fields
        ]
        found[source.alias] = scoped_process_sql(
            source, scope, catalog, handled, applicant, columns
        )
    as_of, _error = process.data_as_of()
    return found, as_of


def readable_facts(
    schema: str, facts: dict[str, Any], process_sql: dict[str, str]
) -> dict[str, Any]:
    """Stored datasets are read through the model's own `qa_` views (reader rights), never their
    `ext_` tables."""
    return {
        alias: (
            DatasetFacts(
                alias,
                item.definition,
                TableInfo(schema, dataset_view(alias), item.table.revision, item.table.columns),
            )
            if item.table.table and alias not in process_sql
            else item
        )
        for alias, item in facts.items()
    }


def process_plan(
    model: DataQaModel,
    schema: str,
    facts: dict[str, Any],
    touched: set[str],
    process_sql: dict[str, str],
) -> tuple[DataQaModel, dict[str, dict[str, str]], dict[str, Any]]:
    """(executable model, kinds, flat-view sources) for a query or explore over process data."""
    executable = restricted_model(as_datasets(model), touched)
    readable = readable_facts(schema, facts, process_sql)
    kinds = {a: kinds_for(a, executable, readable) for a in touched}
    sources = {
        flat_view(a): flatten_analytics_select(a, model, readable, process_sql) for a in touched
    }
    return executable, kinds, sources


def run_process_query(
    reader_dsn: str,
    model: DataQaModel,
    schema: str,
    facts: dict[str, Any],
    touched: set[str],
    process_sql: dict[str, str],
    request: QueryRequest,
    row_values: Any,
    classifications: dict[str, str] | None,
    data_as_of: datetime | None,
) -> QueryOutcome:
    """A query touching process data: every touched flat view is a platform-built SELECT."""
    executable, kinds, sources = process_plan(model, schema, facts, touched, process_sql)
    engine = build_engine(
        manifest_documents(schema, executable, readable_facts(schema, facts, process_sql), kinds),
        [m.name for m in executable.metrics] + sorted(touched),
    )
    return QaExecutor(reader_dsn, schema, sources=sources).query(
        engine, executable, kinds, request, row_values=row_values,
        classifications=classifications, data_as_of=data_as_of,
        # Out-of-scope process rows are excluded by the scoped subquery and dataset row rules
        # are pushed into every flat view carrying the column, so a NULL group here is a
        # hidden field, an empty form value or an unmatched key, not an out-of-scope leak.
        null_groups=True,
    )  # fmt: skip
