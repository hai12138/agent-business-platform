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
NODE_METRICS = frozenset(name for name, _l, _d, node in METRICS if node)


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


def manifest_yaml(business_id: UUID, fields: list[FieldDef]) -> str:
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
    return "\n---\n".join(yaml.safe_dump(d, allow_unicode=True, sort_keys=False) for d in documents)


def build_engine(business_id: UUID, fields: list[FieldDef]) -> MetricFlowEngine:
    """Parse, transform and validate; any blocking issue refuses the whole manifest."""
    text = textwrap.dedent(manifest_yaml(business_id, fields))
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
