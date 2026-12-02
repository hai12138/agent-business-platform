"""Semantic manifest of one Business's process data (standard metrics only)."""

from __future__ import annotations

import textwrap
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import yaml  # type: ignore[import-untyped]
from metricflow.engine.metricflow_engine import MetricFlowEngine
from metricflow.protocols.sql_client import SqlClient, SqlEngine
from metricflow.sql.render.postgres import PostgresSQLSqlPlanRenderer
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
from metricflow_semantics.sql.sql_bind_parameters import SqlBindParameterSet

from .views import node_fact_view, view_name

HOURS = "duration_seconds / 3600.0"
_DONE = f"CASE WHEN workflow_state = 'completed' THEN {HOURS} END"
_BACKLOG = "CASE WHEN state NOT IN ('completed', 'cancelled') THEN 1 ELSE 0 END"
_NODE_DONE = f"CASE WHEN state = 'completed' THEN {HOURS} END"

# Standard metrics (label shown to people, metric name, needs node facts).
METRICS: tuple[tuple[str, str, str, bool], ...] = (
    ("instance_count", "流程数量", "按发起时间统计发起的流程实例数", False),
    ("completed_count", "完成数", "已正常完成的流程实例数", False),
    ("completion_rate", "完成率", "完成数 / 流程数量", False),
    ("avg_duration_hours", "平均处理时长（小时）", "已完成流程从发起到完成的平均时长", False),
    ("median_duration_hours", "中位处理时长（小时）", "已完成流程从发起到完成的中位时长", False),
    (
        "node_avg_duration_hours",
        "节点平均处理时长（小时）",
        "节点办理的平均时长，可按节点分组",
        True,
    ),
    (
        "node_median_duration_hours",
        "节点中位处理时长（小时）",
        "节点办理的中位时长，可按节点分组",
        True,
    ),
    ("node_backlog_count", "节点积压数", "尚未办结的待办数量", True),
    ("return_count", "退回次数", "待办被退回的次数", True),
    ("transfer_count", "转交次数", "待办被转交或委托的次数", True),
)
# Offered only for a business whose versions define handling time limits.
NODE_LIMIT_METRICS: tuple[tuple[str, str, str, bool], ...] = (
    ("overdue_count", "超时数", "超时的节点办理次数（仅统计有时限的节点）", True),
    ("overdue_rate", "超时率", "超时数 / 有时限的节点办理次数", True),
    ("overdue_open_count", "超时未办数", "已超时且尚未办结的待办数量", True),
)
PROCESS_LIMIT_METRICS: tuple[tuple[str, str, str, bool], ...] = (
    ("process_overdue_count", "流程超时数", "超过流程整体时限的流程实例数", False),
)
LIMIT_METRICS = NODE_LIMIT_METRICS + PROCESS_LIMIT_METRICS
NODE_METRICS = frozenset(name for name, _l, _d, node in (*METRICS, *LIMIT_METRICS) if node)
STANDARD_NAMES = frozenset(name for name, _l, _d, _n in (*METRICS, *LIMIT_METRICS))


def metrics_for(
    node_limits: bool = False, process_limit: bool = False
) -> tuple[tuple[str, str, str, bool], ...]:
    """The standard metrics a business offers; the limit metrics only when it defines limits."""
    return (
        METRICS
        + (NODE_LIMIT_METRICS if node_limits else ())
        + (PROCESS_LIMIT_METRICS if process_limit else ())
    )


@dataclass(frozen=True)
class FieldDef:
    column: str
    field_id: str
    field_type: str
    label: str
    deprecated: bool = False


_NO_PARAMS = SqlBindParameterSet()


class _PlanOnlyClient(SqlClient):
    """MetricFlow only compiles here; the platform runs the statement itself."""

    def __init__(self) -> None:
        self._renderer = PostgresSQLSqlPlanRenderer()

    @property
    def sql_engine_type(self) -> SqlEngine:
        return SqlEngine.POSTGRES

    @property
    def sql_plan_renderer(self) -> PostgresSQLSqlPlanRenderer:
        return self._renderer

    def query(self, stmt: str, sql_bind_parameter_set: SqlBindParameterSet = _NO_PARAMS) -> Any:
        raise NotImplementedError

    def execute(self, stmt: str, sql_bind_parameter_set: SqlBindParameterSet = _NO_PARAMS) -> None:
        raise NotImplementedError

    def dry_run(self, stmt: str, sql_bind_parameter_set: SqlBindParameterSet = _NO_PARAMS) -> None:
        raise NotImplementedError

    def close(self) -> None:
        return None

    def render_bind_parameter_key(self, key: str) -> str:
        return f"%({key})s"


def business_metric_name(identity: str) -> str:
    return "bm_" + identity


_AGGREGATES = {
    "sum": "sum",
    "avg": "average",
    "max": "max",
    "min": "min",
    "count_distinct": "count_distinct",
}


def _metric_filter(metric: Any, by_id: dict[str, FieldDef]) -> str | None:
    from .execution import literal

    symbols = {"eq": "=", "ne": "<>", "gt": ">", "ge": ">=", "lt": "<", "le": "<="}
    parts = []
    for item in metric.filters:
        field = by_id[item.field_id]
        name = f"instance__{field.column}"
        time_like = field.field_type in ("date", "datetime")
        template = (
            f"{{{{ TimeDimension('{name}', 'day') }}}}"
            if time_like
            else f"{{{{ Dimension('{name}') }}}}"
        )
        if item.op in ("is_null", "is_not_null"):
            parts.append(f"{template} IS {'NOT ' if item.op == 'is_not_null' else ''}NULL")
        elif item.op == "in":
            values = item.value if isinstance(item.value, list) else [item.value]
            parts.append(
                f"{template} IN ({', '.join(literal(v, field.field_type) for v in values)})"
            )
        else:
            parts.append(f"{template} {symbols[item.op]} {literal(item.value, field.field_type)}")
    return " AND ".join(parts) or None


def _business_metric_documents(
    model: Any, fields: list[FieldDef]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Measures (on the instance model) and metrics for a published analytics model."""
    by_id = {f.field_id: f for f in fields}
    measures: list[dict[str, Any]] = []
    metrics: list[dict[str, Any]] = []
    for item in model.metrics:
        name = business_metric_name(item.id)
        if item.type == "ratio":

            def ref(part: str) -> str:
                return part if part in STANDARD_NAMES else business_metric_name(part)

            metrics.append(
                {
                    "name": name,
                    "type": "ratio",
                    "label": item.name,
                    "type_params": {
                        "numerator": {"name": ref(item.numerator)},
                        "denominator": {"name": ref(item.denominator)},
                    },
                }
            )
            continue
        column = by_id[item.measure_field_id].column if item.measure_field_id else None
        measure: dict[str, Any] = {
            "name": name + "_m",
            "expr": "1" if item.type == "count" else column,
            "agg": "sum" if item.type == "count" else _AGGREGATES[item.type],
        }
        if item.time_basis == "completed":
            measure["agg_time_dimension"] = "completed_at"
        measures.append(measure)
        document: dict[str, Any] = {
            "name": name,
            "type": "simple",
            "label": item.name,
            "type_params": {"measure": name + "_m"},
        }
        where = _metric_filter(item, by_id)
        if where:
            document["filter"] = where
        metrics.append(document)
    return measures, metrics


def manifest_yaml(
    business_id: UUID,
    fields: list[FieldDef],
    model: Any = None,
    node_limits: bool = False,
    process_limit: bool = False,
) -> str:
    time_types = ("date", "datetime")
    instance_dimensions: list[dict[str, Any]] = [
        {"name": "started_at", "type": "time", "type_params": {"time_granularity": "day"}},
        {"name": "completed_at", "type": "time", "type_params": {"time_granularity": "day"}},
        *(
            {"name": n, "type": "categorical"}
            for n in (
                "applicant_unit_name",
                "applicant_id",
                "status_label",
                "workflow_state",
                "current_node_name",
            )
        ),
    ]
    for item in fields:
        if item.field_type in time_types:
            instance_dimensions.append(
                {"name": item.column, "type": "time", "type_params": {"time_granularity": "day"}}
            )
        else:
            instance_dimensions.append({"name": item.column, "type": "categorical"})
    documents: list[dict[str, Any]] = [
        {
            "project_configuration": {
                "time_spine_table_configurations": [
                    {"location": "analytics_views.time_spine", "column_name": "ds", "grain": "day"}
                ]
            }
        },
        {
            "semantic_model": {
                "name": "instance",
                "node_relation": {
                    "schema_name": "analytics_views",
                    "alias": view_name(business_id),
                },
                "defaults": {"agg_time_dimension": "started_at"},
                "entities": [{"name": "instance", "type": "primary", "expr": "instance_id"}],
                "dimensions": instance_dimensions,
                "measures": [
                    {"name": "instance_cnt", "expr": "1", "agg": "sum"},
                    {
                        "name": "completed_cnt",
                        "expr": "CASE WHEN workflow_state = 'completed' THEN 1 ELSE 0 END",
                        "agg": "sum",
                    },
                    {"name": "duration_hours_avg", "expr": _DONE, "agg": "average"},
                    {
                        "name": "duration_hours_median",
                        "expr": _DONE,
                        "agg": "percentile",
                        "agg_params": {"percentile": 0.5, "use_discrete_percentile": False},
                    },
                ],
            }
        },
        {
            "semantic_model": {
                "name": "node_task",
                "node_relation": {
                    "schema_name": "analytics_views",
                    "alias": node_fact_view(business_id),
                },
                "defaults": {"agg_time_dimension": "started_at"},
                "entities": [
                    {"name": "node_task", "type": "primary", "expr": "task_id"},
                    {"name": "instance", "type": "foreign", "expr": "instance_id"},
                ],
                "dimensions": [
                    {
                        "name": "started_at",
                        "type": "time",
                        "type_params": {"time_granularity": "day"},
                    },
                    {"name": "node_id", "type": "categorical"},
                    {"name": "node_name", "type": "categorical"},
                    {"name": "state", "type": "categorical"},
                    {"name": "handler_id", "type": "categorical"},
                ],
                "measures": [
                    {"name": "node_duration_avg", "expr": _NODE_DONE, "agg": "average"},
                    {
                        "name": "node_duration_median",
                        "expr": _NODE_DONE,
                        "agg": "percentile",
                        "agg_params": {"percentile": 0.5, "use_discrete_percentile": False},
                    },
                    {
                        "name": "backlog_cnt",
                        "expr": _BACKLOG,
                        "agg": "sum",
                    },
                    {"name": "return_sum", "expr": "return_count", "agg": "sum"},
                    {"name": "transfer_sum", "expr": "transfer_count", "agg": "sum"},
                ],
            }
        },
    ]
    if process_limit:
        documents[1]["semantic_model"]["measures"].append(
            {
                "name": "process_overdue_cnt",
                "expr": "CASE WHEN overdue THEN 1 ELSE 0 END",
                "agg": "sum",
            }
        )
    if node_limits:
        documents[2]["semantic_model"]["measures"].extend(
            [
                {
                    "name": "overdue_cnt",
                    "expr": "CASE WHEN overdue THEN 1 ELSE 0 END",
                    "agg": "sum",
                },
                {
                    "name": "limited_cnt",
                    "expr": "CASE WHEN overdue IS NULL THEN 0 ELSE 1 END",
                    "agg": "sum",
                },
                {
                    "name": "overdue_open_cnt",
                    "expr": "CASE WHEN overdue AND state NOT IN ('completed', 'cancelled')"
                    " THEN 1 ELSE 0 END",
                    "agg": "sum",
                },
            ]
        )
    extra_measures, extra_metrics = (
        _business_metric_documents(model, fields) if model is not None else ([], [])
    )
    documents[1]["semantic_model"]["measures"].extend(extra_measures)
    for name, measure in (
        ("instance_count", "instance_cnt"),
        ("completed_count", "completed_cnt"),
        ("avg_duration_hours", "duration_hours_avg"),
        ("median_duration_hours", "duration_hours_median"),
        ("node_avg_duration_hours", "node_duration_avg"),
        ("node_median_duration_hours", "node_duration_median"),
        ("node_backlog_count", "backlog_cnt"),
        ("return_count", "return_sum"),
        ("transfer_count", "transfer_sum"),
    ):
        documents.append(
            {"metric": {"name": name, "type": "simple", "type_params": {"measure": measure}}}
        )
    for name, measure in (
        *((("process_overdue_count", "process_overdue_cnt"),) if process_limit else ()),
        *(
            (
                ("overdue_count", "overdue_cnt"),
                ("limited_node_count", "limited_cnt"),
                ("overdue_open_count", "overdue_open_cnt"),
            )
            if node_limits
            else ()
        ),
    ):
        documents.append(
            {"metric": {"name": name, "type": "simple", "type_params": {"measure": measure}}}
        )
    if node_limits:
        documents.append(
            {
                "metric": {
                    "name": "overdue_rate",
                    "type": "ratio",
                    "type_params": {
                        "numerator": {"name": "overdue_count"},
                        "denominator": {"name": "limited_node_count"},
                    },
                }
            }
        )
    documents.append(
        {
            "metric": {
                "name": "completion_rate",
                "type": "ratio",
                "type_params": {
                    "numerator": {"name": "completed_count"},
                    "denominator": {"name": "instance_count"},
                },
            }
        }
    )
    documents.extend({"metric": item} for item in extra_metrics)
    return "\n---\n".join(yaml.safe_dump(d, allow_unicode=True, sort_keys=False) for d in documents)


def build_engine(
    business_id: UUID,
    fields: list[FieldDef],
    model: Any = None,
    node_limits: bool = False,
    process_limit: bool = False,
) -> MetricFlowEngine:
    """Parse, transform and validate; any blocking issue refuses the whole manifest."""
    text = textwrap.dedent(manifest_yaml(business_id, fields, model, node_limits, process_limit))
    parsed = parse_yaml_files_to_semantic_manifest(
        [YamlConfigFile(filepath="process.yaml", contents=text)]
    )
    if parsed.issues.has_blocking_issues:
        raise ValueError("semantic_manifest_invalid")
    manifest = PydanticSemanticManifestTransformer.transform(parsed.semantic_manifest)
    if SemanticManifestValidator().validate_semantic_manifest(manifest).has_blocking_issues:
        raise ValueError("semantic_manifest_invalid")
    return MetricFlowEngine(
        semantic_manifest_lookup=SemanticManifestLookup(manifest), sql_client=_PlanOnlyClient()
    )
