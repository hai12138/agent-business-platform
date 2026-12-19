# ruff: noqa: E501
"""Agent tools of assembled 问数 models: one fixed tool `query_data_<8 hex>` per model.

The schema comes from the model's CURRENT published version, so a newly published version
changes the next turn's tool. The query runs as the conversing end user through the same path as
the HTTP API (who may use, tenant, row rules); values of Sensitive / Restricted columns never go
to the model."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime
from decimal import Decimal
from types import SimpleNamespace
from typing import Any
from uuid import UUID

from pydantic import ValidationError

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.analytics.execution import QueryResult
from agent_platform_api.analytics.results import ResultStore
from agent_platform_api.analytics.tools import MAX_ROWS_TO_MODEL, WITHHELD, AnalyticsTools
from agent_platform_api.authorization.domain import Subject
from agent_platform_api.authorization.errors import AccessDeniedError

from .domain import DataQaModel
from .engine import QaError
from .evaluation import TIME_RULE, filter_fields_of, tool_schema, validate_choice
from .service import DataQaApplication, QueryInput
from .worker import _dimension_references, _label

TOOL_PREFIX = "query_data_"
MAX_CALLS_PER_TURN = 6
NO_DATA = "无数据"
ROWS_FILTERED = "已按你的数据权限过滤（只包含你可查看的数据）"
EMPTY_UNDER_RULES = "结果为空可能是因为数据权限限制，不代表数据不存在"
LANGUAGE_TEXT = "请始终用中文回复，包括调用工具之前的简短说明。"
RULE_TEXT = (
    "可以用多次查询回答查找类问题，但不得把多次查询得到的聚合结果（平均、合计、占比等）自行合并成新的统计量；"
    "回答中的数字必须来自查询结果，需要图表时用 show_chart 引用查询结果编号 result_id。"
)


def _plain(value: Any) -> Any:
    """JSON-safe cell: decimals become numbers, dates and datetimes ISO text."""
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    return value


def _live_note(model: DataQaModel, facts: dict[str, Any]) -> str:
    """Live models answer from the source at the moment of the query; a cache may reuse results."""
    if not any(item.definition.fetch_mode == "live" for item in facts.values()):
        return ""
    note = "该模型含实时取数的数据集：结果反映查询那一刻的源数据（实时取数）。"
    if model.cache_seconds > 0:
        note += f"{model.cache_seconds} 秒内重复提问可能复用结果。"
    return note


def _filterable(references: list[str], facts: dict[str, Any]) -> list[str]:
    """Fields a question may filter on: Sensitive and Restricted ones never."""
    return [
        field
        for field in filter_fields_of(references)
        if DataQaApplication._field_level(facts, field) not in ("Sensitive", "Restricted")  # noqa: SLF001
    ]


def tool_name_of(model_id: UUID) -> str:
    return TOOL_PREFIX + model_id.hex[:8]


def is_data_qa_tool(name: str) -> bool:
    return name.startswith(TOOL_PREFIX) and len(name) == len(TOOL_PREFIX) + 8


def _failure(code: str, text: str) -> AgentError:
    return AgentError(f"dataqa_{code}：{text}"[:120])


class DataQaTools:
    def __init__(
        self,
        application: Callable[[], DataQaApplication],
        results: ResultStore,
        names: Callable[[UUID], str],
    ) -> None:
        self._application, self._results, self._names = application, results, names
        self._charts = AnalyticsTools(None, results)  # type: ignore[arg-type]

    def chart(
        self, args: dict[str, Any], subject: Subject
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """The chart spec for the page; the model gets a Chinese-keyed confirmation."""
        try:
            _, spec = self._charts._chart(args, subject)  # noqa: SLF001
        except AgentError as error:
            if str(error) == "analytics_result_unavailable":
                raise _failure(
                    "result_unavailable", "查询结果已过期或不属于当前用户，请重新查询"
                ) from error
            raise _failure(
                "chart_invalid", "图表参数不正确：结果编号、类型、横轴和纵轴必须来自查询结果"
            ) from error
        reply = {
            "图表": "图表已生成，页面将按查询结果绘制。",
            "类型": spec["type"],
            "横轴": spec["x"],
            "纵轴": spec["y"],
            **({"分组": spec["series"]} if "series" in spec else {}),
        }
        return reply, spec

    def _published(self, model_id: UUID) -> tuple[UUID, DataQaModel] | None:
        app = self._application()
        publication = app.publications.active(model_id)
        if publication is None:
            return None
        version = app.modeling.service.version(model_id, publication["version_id"])
        model = version.blueprint.data_qa
        return (publication["version_id"], model) if model is not None else None

    def _facts(self, model: DataQaModel) -> dict[str, Any]:
        app = self._application()
        found: dict[str, Any] = {}
        for item in model.datasets:
            state = app.facts.dataset(item.dataset_id, item.revision)
            if state is not None and state.definition is not None:
                found[item.alias] = SimpleNamespace(definition=state.definition)
        return found

    def offer(self, model_ids: tuple[UUID, ...]) -> tuple[dict[str, Any], ...]:
        """Tool declarations of the assembled models that are published now."""
        declared: list[dict[str, Any]] = []
        for model_id in model_ids:
            published = self._published(model_id)
            if published is None:
                continue
            _, model = published
            facts = self._facts(model)
            references = _dimension_references(model, facts)
            fields = _filterable(references, facts)
            parameters = dict(tool_schema(model, references, fields)["parameters"])
            parameters["additionalProperties"] = False
            metrics = "；".join(
                f"{m.name}＝{m.label}"
                + (
                    f"（同义词：{'、'.join(s.term for s in model.synonyms if s.target == m.name)}）"
                    if any(s.target == m.name for s in model.synonyms)
                    else ""
                )
                for m in model.metrics
            )
            dimensions = "；".join(f"{r}＝{_label(r, facts)}" for r in references)
            declared.append(
                {
                    "name": tool_name_of(model_id),
                    "description": f"问数模型“{self._names(model_id)}”：按指标、分组、时间范围和过滤条件查询统计结果，不能写 SQL。指标：{metrics}。可用维度：{dimensions}。{TIME_RULE}{RULE_TEXT}{LANGUAGE_TEXT}{_live_note(model, facts)}",
                    "parameters": parameters,
                }
            )
        return tuple(declared)

    def run(
        self,
        name: str,
        args: dict[str, Any],
        subject: Subject,
        offered: dict[str, UUID],
        calls: int,
        policy: Any = None,
        conversation_id: UUID | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """(result for the model, ledger summary without values)."""
        if calls >= MAX_CALLS_PER_TURN:
            raise _failure("call_limit", "本轮问数查询次数已达上限，请基于已有结果回答")
        model_id = offered.get(name)
        if model_id is None:
            raise _failure("model_unavailable", "该问数模型不在当前智能体的装配范围内")
        published = self._published(model_id)
        if published is None:
            raise _failure("not_published", "这个问数模型已不再发布，不能查询")
        _, model = published
        facts = self._facts(model)
        references = _dimension_references(model, facts)
        fields = _filterable(references, facts)
        reason = validate_choice(args, [m.name for m in model.metrics], references, fields)
        if reason is not None:
            raise _failure("invalid_selection", reason)
        try:
            selection = QueryInput.model_validate({k: v for k, v in args.items()})
        except ValidationError as error:
            raise _failure(
                "input_invalid", "查询参数不符合要求，请只使用工具声明里列出的指标、维度和过滤方式"
            ) from error
        app = self._application()
        try:
            result = app.query(
                model_id, selection, preview=False, subject=subject, session=conversation_id
            )
        except AccessDeniedError as error:
            raise _failure("access_denied", "你没有使用这个问数模型的权限") from error
        except QaError as error:
            raise _failure(error.code, error.message) from error
        columns = [{"key": c["key"], "label": c["label"]} for c in result["columns"]]
        rows = [[_plain(v) for v in row] for row in result["rows"]]
        masked = set(result["masked_columns"])
        by_key = {c["key"]: c for c in result["columns"]}
        op_text = {
            "eq": "＝",
            "ne": "≠",
            "lt": "＜",
            "lte": "≤",
            "gt": "＞",
            "gte": "≥",
            "in": "属于",
        }
        caption = {
            "kind": "data_qa",
            "model": self._names(model_id),
            "metrics": [c["label"] for c in result["columns"] if c["kind"] == "metric"],
            "dimensions": [c["label"] for c in result["columns"] if c["kind"] == "dimension"],
            "time_range": None
            if selection.start is None and selection.end is None
            else [
                selection.start.date().isoformat() if selection.start else "",
                selection.end.date().isoformat() if selection.end else "",
            ],
            "time_basis": "平台时间（Asia/Shanghai）",
            "grain": None,
            "filters": [
                f"{_label(f.field, facts)}{op_text.get(f.op, f.op)}{f.value}"
                for f in selection.filters
            ],
            "data_as_of": _plain(result["caption"].get("data_as_of")),
            "data_as_of_text": result["caption"].get("data_as_of_text"),
            "rows": result["row_count"],
            "live": bool(result["caption"].get("live")),
        }
        del by_key
        stored = self._results.put(
            subject.id,
            model_id,
            QueryResult(
                columns=columns,
                rows=rows,
                caption=caption,
                field_columns={},
                model_version_id=result["caption"].get("model_version_id"),
            ),
        )
        shown = rows[:MAX_ROWS_TO_MODEL]
        indexes = {i for i, c in enumerate(columns) if c["key"] in masked}
        shown = [
            [WITHHELD if i in indexes else (NO_DATA if v is None else v) for i, v in enumerate(row)]
            for row in shown
        ]
        summary = {
            "result_id": str(stored.result_id),
            "business_id": str(model_id),
            "rows": result["row_count"],
            "columns": [c["key"] for c in columns],
            "caption": caption,
            "model_version_id": result["caption"].get("model_version_id"),
            "kind": "data_qa",
        }
        withheld = [columns[i]["label"] for i in sorted(indexes)]
        scope: dict[str, Any] = {
            "指标": caption["metrics"],
            "分组": caption["dimensions"],
            "条件": caption["filters"],
            "数据截至": caption["data_as_of_text"] or "尚无同步记录",
        }
        if caption["time_range"] is not None:
            scope["时间范围"] = caption["time_range"]
        if caption["live"]:
            scope["取数方式"] = "实时取数"
        for_model = {
            "结果编号": str(stored.result_id),
            "问数模型": caption["model"],
            "行数": result["row_count"],
            "列": [{"列键": c["key"], "名称": c["label"]} for c in columns],
            "数据": shown,
            "口径": scope,
            **({"已屏蔽列": withheld} if withheld else {}),
            **({"数据权限": ROWS_FILTERED} if result.get("row_rules_applied") else {}),
            **(
                {"说明": EMPTY_UNDER_RULES}
                if result.get("row_rules_applied") and not result["row_count"]
                else {}
            ),
            **(
                {"未显示行数": result["row_count"] - len(shown)}
                if len(shown) < result["row_count"]
                else {}
            ),
        }
        return for_model, summary
