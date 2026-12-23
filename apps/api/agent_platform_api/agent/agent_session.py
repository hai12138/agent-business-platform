"""Pure parts of a DSH-hosted agent session: capability tools, neutral transcript, frames.

Nothing here performs IO or authorization. The tool list is derived from the same current-authority
capability layer the router uses; a tool call is only a request that the platform re-authorizes.
"""

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal
from uuid import UUID

from pydantic import JsonValue

from agent_platform_api.analytics.tools import analytics_tools
from agent_platform_api.browser.tools import browser_tools
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.data_spaces.tools import DATA_TABLE_TOOLS
from agent_platform_api.schedules.tools import SCHEDULE_TOOLS

from .context import (
    IN_PROGRESS_STATES,
    MAX_TARGETS,
    CapabilityContext,
    LayeredContext,
    RuntimeContext,
)
from .errors import AgentError

MAX_TRANSCRIPT_ENTRIES = 398
MAX_TRANSCRIPT_BYTES = 600 * 1024
MAX_TOOL_INPUT_BYTES = 65536
MAX_TOOL_RESULT_BYTES = 65536
_FRAMES_FROM_HOST = {
    "ready",
    "event",
    "http_request",
    "tool_request",
    "tool_abort",
    "http_abort",
    "turn_end",
}


@dataclass(frozen=True)
class SessionTool:
    name: str
    description: str
    parameters: dict[str, JsonValue]
    capability: CapabilityContext
    targeted: bool
    kind: Literal["Query", "Action"] = "Query"
    deployment_id: UUID | None = None
    task_revisions: tuple[tuple[str, int], ...] = ()
    enterprise: bool = False


_IN_PROGRESS = IN_PROGRESS_STATES


def _stamp(value: Any) -> str:
    return value.astimezone().strftime("%Y-%m-%d %H:%M") if value is not None else ""


def _target_row(summary: Any, step: str | None) -> tuple[str, str, bool, Any]:
    """(id, label, in_progress, updated_at); platform metadata only, never field values."""
    status = step or str(summary.business_status_label)
    created = getattr(summary, "created_at", None)
    parts = [status]
    if created is not None:
        parts.append("发起 " + _stamp(created))
    parts.append("更新 " + _stamp(summary.updated_at))
    return (
        str(summary.id),
        " · ".join(parts),
        summary.workflow_state in _IN_PROGRESS,
        summary.updated_at,
    )


def projection_rows(projection: Any) -> list[tuple[str, str, bool, Any]]:
    """(id, label, in_progress, updated_at) of the targets one projection stands for."""
    rows: list[tuple[str, str, bool, Any]] = []
    for summary in getattr(projection, "items", ()) or ():
        rows.append(_target_row(summary, None))
    if hasattr(projection, "task"):
        summary = projection.summary
        step = getattr(projection, "node_name", None)
        row = _target_row(summary, step)
        rows.append((str(projection.task.id), *row[1:]))
    elif hasattr(projection, "summary"):
        rows.append(_target_row(projection.summary, None))
    return rows


def target_options(
    runtime: tuple[RuntimeContext, ...], publication_id: UUID
) -> list[tuple[str, str]]:
    """Up to 30 candidate targets: in-progress first, then newest update first."""
    rows: dict[str, tuple[str, str, bool, Any]] = {}
    for item in runtime:
        if item.publication_id != publication_id:
            continue
        for row in projection_rows(item.projection):
            rows[row[0]] = row
    ordered = sorted(rows.values(), key=lambda row: (not row[2], -row[3].timestamp()))
    return [(row[0], row[1]) for row in ordered[:MAX_TARGETS]]


KEYWORD_MAX = 100
KEYWORD_PARAMETER: dict[str, JsonValue] = {
    "type": "string",
    "minLength": 1,
    "maxLength": KEYWORD_MAX,
    "description": (
        "仅用于查询：用户要查的流程不在可选目标中时，"
        "用单号、申请人或字段内容查找；与 target_id 二选一。"
        "办理待办（认领、批准、驳回、提交、完成等）不要先查找，直接使用对应办理工具的可选目标。"
        "查用户自己的待办不要用查找（有 list_my_tasks 时用它）。"
    ),
}


def keyword_of(args: Mapping[str, Any]) -> str:
    """The stripped keyword of a lookup call; a finite error when it is not a usable one."""
    value = args.get("keyword")
    if not isinstance(value, str) or "\x00" in value:
        raise AgentError("session_tool_input_invalid")
    stripped = value.strip()
    if not 1 <= len(stripped) <= KEYWORD_MAX:
        raise AgentError("session_tool_input_invalid")
    return stripped


def target_parameter(options: list[tuple[str, str]]) -> dict[str, JsonValue]:
    listing = "；".join(f"{label}＝{identifier}" for identifier, label in options)
    return {
        "type": "string",
        "enum": [identifier for identifier, _label in options],
        "description": "可选目标（标签＝ID；向用户只说标签，不说ID）：" + listing,
    }


_JSON_TYPE = {
    "text": "string",
    "choice": "string",
    "date": "string",
    "datetime": "string",
    "file": "string",
    "integer": "integer",
    "decimal": "number",
    "boolean": "boolean",
}
ACTION_TOOL_MESSAGE = "已生成待确认的操作，需用户在页面确认后才会执行。"


def _field_properties(fields: Any) -> tuple[dict[str, JsonValue], list[JsonValue]]:
    properties: dict[str, JsonValue] = {}
    required: list[JsonValue] = []
    for field in fields:
        if field.readonly:
            continue
        description = str(field.label)[:200]
        if field.field_type == "file":
            description += (
                "（值为附件ID：来自 list_attachments 的 attachment_id，或该流程已有的文件字段附件）"
            )
        properties[str(field.id)] = {
            "type": _JSON_TYPE.get(field.field_type, "string"),
            "description": description,
        }
        if field.required:
            required.append(str(field.id))
    return properties, required


def _action_tool(
    item: CapabilityContext, runtime: tuple[RuntimeContext, ...], number: int
) -> SessionTool | None:
    """Action tool from the projection the offer path will inspect (start or task)."""
    matching: list[Any] = [
        r.projection for r in runtime if r.publication_id == item.reference.publication_id
    ]
    start = next((p for p in matching if hasattr(p, "deployment")), None)
    tasks = [p for p in matching if hasattr(p, "actions") and hasattr(p, "task")]
    description = (
        f"{item.name}：{item.description}"[:900] + "（只生成待用户确认的提议，不会直接执行）"
    )
    if start is not None:
        properties, required = _field_properties(start.fields)
        return SessionTool(
            name=f"offer_{number}",
            description=description,
            parameters={
                "type": "object",
                "properties": {
                    "fields": {
                        "type": "object",
                        "properties": properties,
                        "required": required,
                        "additionalProperties": False,
                    }
                },
                "required": ["fields"],
                "additionalProperties": False,
            },
            capability=item,
            targeted=False,
            kind="Action",
            deployment_id=start.deployment.id,
        )
    if not tasks:
        return None
    properties, _required = _field_properties(tasks[0].fields)
    for other in tasks[1:]:
        properties |= _field_properties(other.fields)[0]
    options = target_options(runtime, item.reference.publication_id)
    users = sorted({str(u) for p in tasks for a in p.actions for u in a.eligible_target_ids})
    parameters: dict[str, JsonValue] = {
        "type": "object",
        "properties": {
            "target_id": target_parameter(options),
            "fields": {
                "type": "object",
                "properties": properties,
                "additionalProperties": False,
            },
            "comment": {"type": "string", "maxLength": 500},
            **({"target_user_id": {"type": "string", "enum": list(users)}} if users else {}),
        },
        "required": ["target_id"],
        "additionalProperties": False,
    }
    return SessionTool(
        name=f"offer_{number}",
        description=description,
        parameters=parameters,
        capability=item,
        targeted=True,
        kind="Action",
        task_revisions=tuple(sorted((str(p.task.id), int(p.task.revision)) for p in tasks)),
    )


def build_tools(context: LayeredContext) -> tuple[SessionTool, ...]:
    """Query tools `query_*` and Action tools `offer_*` from current-authority projections."""
    capabilities = context.layers[2].items
    runtime = context.layers[3].items
    tools: list[SessionTool] = []
    for item in capabilities:
        if item.kind == "Action":
            enterprise_fields = getattr(item, "enterprise_parameters", None)
            if enterprise_fields is not None:
                tools.append(
                    SessionTool(
                        name=f"offer_{len(tools) + 1}",
                        description=f"{item.name}：{item.description}"[:900]
                        + "（只生成待用户确认的提议，不会直接执行）",
                        parameters={
                            "type": "object",
                            "properties": {"fields": enterprise_fields},
                            "required": ["fields"],
                            "additionalProperties": False,
                        },
                        capability=item,
                        targeted=False,
                        kind="Action",
                        enterprise=True,
                    )
                )
                continue
            action = _action_tool(item, runtime, len(tools) + 1)
            if action is not None:
                tools.append(action)
            continue
        enterprise_parameters = getattr(item, "enterprise_parameters", None)
        if enterprise_parameters is not None:
            tools.append(
                SessionTool(
                    name=f"query_{len(tools) + 1}",
                    description=f"{item.name}：{item.description}"[:1024],
                    parameters=enterprise_parameters,
                    capability=item,
                    targeted=False,
                    enterprise=True,
                )
            )
            continue
        targets = target_options(runtime, item.reference.publication_id)
        targeted = bool(targets)
        parameters: dict[str, JsonValue] = {
            "type": "object",
            "properties": (
                {"target_id": target_parameter(targets), "keyword": KEYWORD_PARAMETER}
                if targeted
                else {}
            ),
            "required": [],
            "additionalProperties": False,
        }
        tools.append(
            SessionTool(
                name=f"query_{len(tools) + 1}",
                description=f"{item.name}：{item.description}"[:1024],
                parameters=parameters,
                capability=item,
                targeted=targeted,
            )
        )
    return tuple(tools)


def tools_hash(tools: tuple[SessionTool, ...], fixed: tuple[dict[str, JsonValue], ...] = ()) -> str:
    """Hash of every tool the model is offered; fixed tools are included only when offered."""
    rows = [
        [t.name, t.description, t.parameters, str(t.capability.reference.publication_id)]
        for t in tools
    ]
    if not fixed:
        return snapshot_hash({"tools": rows})
    return snapshot_hash({"tools": rows, "fixed": list(fixed)})


ATTACHMENT_TOOLS: tuple[dict[str, JsonValue], ...] = (
    {
        "name": "list_attachments",
        "description": "列出用户在本对话中上传的附件：attachment_id、文件名、类型、大小。",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "read_attachment",
        "description": (
            "读取一个附件的文字内容（txt/md/pdf/docx/html）。每次最多返回 20000 个字符，"
            "内容较长时用 next_offset 继续读取；图片和其他格式无法读取。"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "attachment_id": {"type": "string", "description": "附件ID"},
                "offset": {"type": "integer", "description": "起始字符位置，默认0"},
            },
            "required": ["attachment_id"],
            "additionalProperties": False,
        },
    },
)
ATTACHMENT_TOOL_NAMES = tuple(str(item["name"]) for item in ATTACHMENT_TOOLS)
CURRENT_TIME_TOOL: dict[str, JsonValue] = {
    "name": "current_time",
    "description": "返回服务器当前时间（含星期和昨天/今天/明天），用于长对话或用户问现在几点。",
    "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
}


LIST_MY_TASKS = "list_my_tasks"
LIST_MY_TASKS_TOOL: dict[str, JsonValue] = {
    "name": LIST_MY_TASKS,
    "description": (
        "列出当前用户现在需要办理的待办（环节、申请人、摘要、时限、是否被退回及原因、可办理的操作）。"
        "其中“查询目标”“办理目标”只用于调用其他工具，向用户不说ID。"
    ),
    "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
}


SEARCH_KNOWLEDGE_TOOL: dict[str, JsonValue] = {
    "name": "search_knowledge",
    "description": "检索本智能体知识库，返回带出处的原文片段。",
    "parameters": {
        "type": "object",
        "properties": {"query": {"type": "string", "description": "检索问题，1 到 500 个字符"}},
        "required": ["query"],
        "additionalProperties": False,
    },
}
KNOWLEDGE_TOOL_NAME = "search_knowledge"


def _chart_tool() -> dict[str, Any]:
    return next(t for t in analytics_tools(()) if t["name"] == "show_chart")


def fixed_tools(
    with_attachments: bool,
    with_knowledge: bool = False,
    base_capabilities: tuple[str, ...] | None = None,
    analytics: tuple[tuple[Any, ...], ...] = (),
    browser: bool = False,
    data_qa: tuple[dict[str, Any], ...] = (),
    schedules: bool = False,
    data_tables: bool = False,
    my_tasks: bool = False,
) -> tuple[dict[str, JsonValue], ...]:
    """Fixed tools. Legacy (None): the clock always, attachment/knowledge tools when configured.

    An explicit list offers a tool only when it is listed and its precondition holds.
    """
    listed = base_capabilities
    return (
        *((CURRENT_TIME_TOOL,) if listed is None or "current_time" in listed else ()),
        *(
            ATTACHMENT_TOOLS
            if with_attachments and (listed is None or "attachments" in listed)
            else ()
        ),
        *(
            (SEARCH_KNOWLEDGE_TOOL,)
            if with_knowledge and (listed is None or "knowledge_search" in listed)
            else ()
        ),
        *(
            analytics_tools(analytics)
            if analytics and listed is not None and "process_analytics" in listed
            else ()
        ),
        *(browser_tools() if browser and listed is not None and "browser" in listed else ()),
        *(
            SCHEDULE_TOOLS
            if schedules and listed is not None and "scheduled_tasks" in listed
            else ()
        ),
        *(DATA_TABLE_TOOLS if data_tables else ()),
        *data_qa,
        *(
            (_chart_tool(),)
            if data_qa and not (analytics and listed is not None and "process_analytics" in listed)
            else ()
        ),
        *((LIST_MY_TASKS_TOOL,) if my_tasks else ()),
    )


def offered_fixed_tool_names(
    with_attachments: bool,
    with_knowledge: bool,
    base_capabilities: tuple[str, ...] | None,
    analytics: tuple[tuple[Any, ...], ...] = (),
    browser: bool = False,
    data_qa: tuple[dict[str, Any], ...] = (),
    schedules: bool = False,
    data_tables: bool = False,
    my_tasks: bool = False,
) -> frozenset[str]:
    return frozenset(
        str(tool["name"])
        for tool in fixed_tools(
            with_attachments,
            with_knowledge,
            base_capabilities,
            analytics,
            browser,
            data_qa,
            schedules=schedules,
            data_tables=data_tables,
            my_tasks=my_tasks,
        )
    )


def host_tool_list(tools: tuple[SessionTool, ...]) -> list[dict[str, JsonValue]]:
    return [
        {"name": t.name, "description": t.description, "parameters": t.parameters} for t in tools
    ]


def _check_action_input(tool: SessionTool, args: dict[str, Any]) -> None:
    properties: Any = tool.parameters["properties"]
    if set(args) - set(properties):
        raise AgentError("session_tool_input_invalid")
    fields = args.get("fields", {})
    schema = properties["fields"]
    if not isinstance(fields, dict) or set(fields) - set(schema["properties"]):
        raise AgentError("session_tool_input_invalid")
    kinds: dict[str, Any] = {"string": str, "integer": int, "number": (int, float), "boolean": bool}
    for key, value in fields.items():
        expected = kinds[schema["properties"][key]["type"]]
        if value is not None and (
            not isinstance(value, expected) or (expected is int and isinstance(value, bool))
        ):
            raise AgentError("session_tool_input_invalid")
    if set(schema.get("required", ())) - set(fields):
        raise AgentError("session_tool_input_invalid")
    comment = args.get("comment", "")
    if not isinstance(comment, str) or len(comment) > 500 or "\x00" in comment:
        raise AgentError("session_tool_input_invalid")
    user = args.get("target_user_id")
    if user is not None and user not in properties.get("target_user_id", {}).get("enum", ()):
        raise AgentError("session_tool_target_unavailable")


def resolve_tool(
    tools: tuple[SessionTool, ...],
    name: str,
    args: object,
    found: Mapping[str, frozenset[str]] | None = None,
) -> tuple[SessionTool, UUID | None]:
    """A tool call must name a tool of this turn and carry only its declared parameters.

    A targeted query takes exactly one of `target_id` (an offered target, or one a keyword lookup
    of this turn returned) and `keyword` (returns `(tool, None)`; the caller reads the keyword)."""
    tool = next((t for t in tools if t.name == name), None)
    if tool is None or not isinstance(args, dict):
        raise AgentError("session_tool_not_registered")
    if len(json.dumps(args, ensure_ascii=False).encode()) > MAX_TOOL_INPUT_BYTES:
        raise AgentError("session_tool_input_too_large")
    if tool.kind == "Action":
        _check_action_input(tool, args)
    allowed = set(tool.parameters["properties"])  # type: ignore[arg-type]
    if set(args) - allowed:
        raise AgentError("session_tool_input_invalid")
    if tool.targeted and tool.kind == "Query":
        if ("target_id" in args) == ("keyword" in args):
            raise AgentError("session_tool_input_invalid")
        if "keyword" in args:
            keyword_of(args)
            return tool, None
    elif tool.targeted and "target_id" not in args:
        raise AgentError("session_tool_input_invalid")
    if not tool.targeted:
        return tool, None
    properties: Any = tool.parameters["properties"]
    offered = args["target_id"] in properties["target_id"]["enum"]
    if not offered and str(args["target_id"]) not in (found or {}).get(tool.name, ()):
        raise AgentError("session_tool_target_unavailable")
    return tool, UUID(str(args["target_id"]))


@dataclass(frozen=True)
class TranscriptRecord:
    kind: Literal["user", "assistant", "tool_call", "tool_result"]
    text: str = ""
    call_id: str = ""
    name: str = ""
    payload: JsonValue = None


def neutral_transcript(records: list[TranscriptRecord]) -> list[dict[str, JsonValue]]:
    """Newest 50 entries in neutral form; a cut never leaves a dangling tool call or result."""
    items: list[dict[str, JsonValue]] = []
    for record in records:
        if record.kind in ("user", "assistant"):
            items.append({"role": record.kind, "text": record.text})
        elif record.kind == "tool_call":
            items.append(
                {
                    "role": "tool_call",
                    "call_id": record.call_id,
                    "name": record.name,
                    "input": record.payload,
                }
            )
        else:
            items.append(
                {"role": "tool_result", "call_id": record.call_id, "content": record.payload}
            )
    kept: list[dict[str, Any]] = []
    size = 0
    for item in reversed(items):
        size += len(json.dumps(item, ensure_ascii=False, default=str).encode())
        if len(kept) >= MAX_TRANSCRIPT_ENTRIES or size > MAX_TRANSCRIPT_BYTES:
            break
        kept.append(item)
    kept.reverse()
    while kept and kept[0]["role"] != "user":
        kept.pop(0)
    return kept


def host_frame(raw: str) -> dict[str, Any]:
    frame = json.loads(raw)
    if not isinstance(frame, dict) or frame.get("type") not in _FRAMES_FROM_HOST:
        raise AgentError("session_host_frame_invalid")
    return frame


def sanitize_tool_name(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "_", name)[:64]


def filter_result(data: JsonValue) -> JsonValue:
    """A tool result reaches the model whole (CR-MODEL-FIELD-UNMASK-20261223); only its size is
    bounded. What it contains is what the asking person may see."""
    if len(json.dumps(data, ensure_ascii=False).encode()) > MAX_TOOL_RESULT_BYTES:
        raise AgentError("session_tool_result_too_large")
    return data
