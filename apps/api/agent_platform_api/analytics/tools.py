"""Agent tools for process-data analytics: query_process_metrics and show_chart.

The model supplies only structured choices. The query runs as the conversing user through the same
execution layer as the HTTP API; the call ledger keeps inputs and result summaries, never values."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from uuid import UUID

from pydantic import ValidationError

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.authorization.domain import Subject
from agent_platform_api.authorization.errors import AccessDeniedError

from .execution import (
    GRAINS,
    STANDARD_DIMENSIONS,
    AnalyticsError,
    ProcessAnalytics,
    ProcessQuery,
)
from .results import ResultStore
from .semantic import METRICS

QUERY_TOOL_NAME = "query_process_metrics"
CHART_TOOL_NAME = "show_chart"
ANALYTICS_TOOL_NAMES = (QUERY_TOOL_NAME, CHART_TOOL_NAME)
MAX_CALLS_PER_TURN = 6
MAX_ROWS_TO_MODEL = 100
CHART_TYPES = ("bar", "line", "pie")
ANALYTICS_LINE = (
    "流程数据分析：用 query_process_metrics 查询流程的统计指标"
    "（只能选择指标、分组、时间范围和过滤条件，"
    "不能写 SQL）；回答中的数字必须来自查询结果。需要图表时用 show_chart 引用查询结果编号，"
    "图表由页面绘制，不要自己编写图表数据。\n"
)


def analytics_tools(businesses: tuple[tuple[Any, ...], ...]) -> tuple[dict[str, Any], ...]:
    """Tool declarations for the businesses this agent has assembled.

    A business entry is (id, name) or (id, name, model_notes) where `model_notes` lists its
    published business metrics and synonyms as (metric id, label, synonyms text)."""
    names = "；".join(f"{b[1]}（{b[0]}）" for b in businesses)[:700]
    extras: dict[str, str] = {}
    notes: list[str] = []
    for business in businesses:
        for metric_id, label, synonyms in business[2] if len(business) > 2 else ():
            extras[metric_id] = label
            notes.append(
                f"{metric_id}={label}（{business[1]}）"
                + (f"，同义词：{synonyms}" if synonyms else "")
            )
    metric_help = "；".join(f"{m[0]}={m[1]}" for m in METRICS)
    if notes:
        metric_help += "；业务指标：" + "；".join(notes)[:600]
    keys = [*STANDARD_DIMENSIONS, "time"]
    return (
        {
            "name": QUERY_TOOL_NAME,
            "description": "查询所选业务的流程统计指标（按调用者的数据权限）。可用业务：" + names,
            "parameters": {
                "type": "object",
                "properties": {
                    "business": {"type": "string", "enum": [b[0] for b in businesses]},
                    "metrics": {
                        "type": "array",
                        "items": {"type": "string", "enum": [m[0] for m in METRICS] + list(extras)},
                        "minItems": 1,
                        "maxItems": 4,
                        "description": metric_help,
                    },
                    "group_by": {
                        "type": "array",
                        "items": {"type": "string"},
                        "maxItems": 4,
                        "description": "可选：" + "、".join(keys) + "，或 field:<字段ID>",
                    },
                    "grain": {"type": "string", "enum": list(GRAINS)},
                    "time_basis": {"type": "string", "enum": ["started", "completed"]},
                    "time_range": {
                        "type": "object",
                        "properties": {
                            "start": {"type": "string", "description": "YYYY-MM-DD"},
                            "end": {"type": "string", "description": "YYYY-MM-DD"},
                        },
                        "required": ["start", "end"],
                        "additionalProperties": False,
                    },
                    "filters": {
                        "type": "array",
                        "maxItems": 8,
                        "items": {
                            "type": "object",
                            "properties": {
                                "field": {"type": "string"},
                                "op": {
                                    "type": "string",
                                    "enum": ["eq", "ne", "gt", "ge", "lt", "le", "in"],
                                },
                                "value": {},
                            },
                            "required": ["field", "op", "value"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["business", "metrics"],
                "additionalProperties": False,
            },
        },
        {
            "name": CHART_TOOL_NAME,
            "description": "为一次查询结果生成图表；只引用结果编号和列，页面按查询结果绘制。",
            "parameters": {
                "type": "object",
                "properties": {
                    "result_id": {"type": "string"},
                    "type": {"type": "string", "enum": list(CHART_TYPES)},
                    "x": {"type": "string", "description": "结果中的列键"},
                    "y": {"type": "array", "items": {"type": "string"}, "minItems": 1},
                    "series": {"type": "string"},
                },
                "required": ["result_id", "type", "x", "y"],
                "additionalProperties": False,
            },
        },
    )


# (business, field ids, model policy) -> the field ids the policy does not allow to the model
EgressCheck = Callable[[UUID, tuple[str, ...], Any], frozenset[str]]
WITHHELD = "已屏蔽"


class AnalyticsTools:
    def __init__(
        self,
        service: ProcessAnalytics,
        results: ResultStore,
        egress: EgressCheck | None = None,
    ) -> None:
        self._service, self._results, self._egress = service, results, egress

    def model_notes(self, business: UUID) -> tuple[tuple[str, str, str], ...]:
        """Published business metrics with their synonyms, for the tool declaration."""
        published = self._service.published(business)
        if published is None:
            return ()
        content = published.content
        return tuple(
            (
                m.id,
                m.name,
                "、".join(s.term for s in content.synonyms if s.target == m.id),
            )
            for m in content.metrics
        )

    def run(
        self,
        name: str,
        args: dict[str, Any],
        subject: Subject,
        businesses: frozenset[UUID],
        calls: int,
        policy: Any = None,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """(result for the model, ledger summary without values)."""
        if calls >= MAX_CALLS_PER_TURN:
            raise AgentError("analytics_call_limit")
        if name == QUERY_TOOL_NAME:
            return self._query(args, subject, businesses, policy)
        if name == CHART_TOOL_NAME:
            return self._chart(args, subject)
        raise AgentError("session_tool_not_registered")

    def _query(
        self, args: dict[str, Any], subject: Subject, businesses: frozenset[UUID], policy: Any
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        try:
            business = UUID(str(args.get("business")))
            body = {k: v for k, v in args.items() if k != "business"}
            query = ProcessQuery.model_validate(body)
        except (ValueError, ValidationError) as error:
            raise AgentError("session_tool_input_invalid") from error
        if business not in businesses:
            raise AgentError("session_tool_target_unavailable")
        try:
            result = self._service.query(subject, business, query)
        except AnalyticsError as error:
            raise AgentError("analytics_" + error.code) from error
        except AccessDeniedError as error:
            raise AgentError("analytics_access_denied") from error
        stored = self._results.put(subject.id, business, result)
        shown = result.rows[:MAX_ROWS_TO_MODEL]
        withheld: list[str] = []
        if result.field_columns:
            if self._egress is None:
                raise AgentError("session_result_egress_unconfigured")
            blocked = self._egress(business, tuple(set(result.field_columns.values())), policy)
            masked = {
                index
                for index, column in enumerate(result.columns)
                if result.field_columns.get(column["key"]) in blocked
            }
            withheld = [result.columns[i]["label"] for i in sorted(masked)]
            shown = [[WITHHELD if i in masked else v for i, v in enumerate(row)] for row in shown]
        summary = {
            "result_id": str(stored.result_id),
            "business_id": str(business),
            "rows": len(result.rows),
            "columns": [c["key"] for c in result.columns],
            "caption": result.caption,
            "model_version_id": result.model_version_id,
        }
        return (
            {
                **summary,
                "labels": {c["key"]: c["label"] for c in result.columns},
                "data": shown,
                **({"withheld": withheld} if withheld else {}),
                **(
                    {"omitted_rows": len(result.rows) - len(shown)}
                    if len(shown) < len(result.rows)
                    else {}
                ),
            },
            summary,
        )

    def _chart(
        self, args: dict[str, Any], subject: Subject
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        try:
            result_id = UUID(str(args.get("result_id")))
        except ValueError as error:
            raise AgentError("session_tool_input_invalid") from error
        stored = self._results.get(result_id, subject.id)
        if stored is None:
            raise AgentError("analytics_result_unavailable")
        keys = {c["key"] for c in stored.result.columns}
        y = args.get("y")
        series = args.get("series")
        if (
            set(args) - {"result_id", "type", "x", "y", "series"}
            or args.get("type") not in CHART_TYPES
            or args.get("x") not in keys
            or not isinstance(y, list)
            or not y
            or any(item not in keys for item in y)
            or (series is not None and series not in keys)
        ):
            raise AgentError("session_tool_input_invalid")
        spec = {
            "result_id": str(result_id),
            "type": args["type"],
            "x": args["x"],
            "y": list(y),
            **({"series": series} if series else {}),
        }
        stored.chart = spec
        return {"chart": "图表已生成，页面将按查询结果绘制。", **spec}, spec
