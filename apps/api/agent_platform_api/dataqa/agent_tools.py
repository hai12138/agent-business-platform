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
        return self._charts._chart(args, subject)  # noqa: SLF001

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
            fields = filter_fields_of(references)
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
                    "description": f"问数模型“{self._names(model_id)}”：按指标、分组、时间范围和过滤条件查询统计结果，不能写 SQL。指标：{metrics}。可用维度：{dimensions}。{TIME_RULE}{RULE_TEXT}",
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
            raise AgentError("analytics_call_limit")
        model_id = offered.get(name)
        if model_id is None:
            raise AgentError("session_tool_target_unavailable")
        published = self._published(model_id)
        if published is None:
            raise _failure("not_published", "这个问数模型已不再发布，不能查询")
        _, model = published
        facts = self._facts(model)
        references = _dimension_references(model, facts)
        fields = filter_fields_of(references)
        reason = validate_choice(args, [m.name for m in model.metrics], references, fields)
        if reason is not None:
            raise _failure("invalid_selection", reason)
        try:
            selection = QueryInput.model_validate({k: v for k, v in args.items()})
        except ValidationError as error:
            raise AgentError("session_tool_input_invalid") from error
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
        shown = [[WITHHELD if i in indexes else v for i, v in enumerate(row)] for row in shown]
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
        return (
            {
                **summary,
                "labels": {c["key"]: c["label"] for c in columns},
                "data": shown,
                **({"withheld": withheld} if withheld else {}),
                **(
                    {"omitted_rows": result["row_count"] - len(shown)}
                    if len(shown) < result["row_count"]
                    else {}
                ),
            },
            summary,
        )
