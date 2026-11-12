"""Pure parts of a DSH-hosted agent session: capability tools, neutral transcript, frames.

Nothing here performs IO or authorization. The tool list is derived from the same current-authority
capability layer the router uses; a tool call is only a request that the platform re-authorizes.
"""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal
from uuid import UUID

from pydantic import JsonValue

from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.business.version import snapshot_hash

from .context import CapabilityContext, LayeredContext, RuntimeContext
from .errors import AgentError

MAX_TRANSCRIPT_ENTRIES = 50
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


def _targets(runtime: tuple[RuntimeContext, ...], publication_id: UUID) -> list[str]:
    found: list[str] = []
    for item in runtime:
        if item.publication_id != publication_id:
            continue
        projection: Any = item.projection
        for row in getattr(projection, "items", ()) or ():
            found.append(str(row.id))
        if hasattr(projection, "task"):
            found.append(str(projection.task.id))
        elif hasattr(projection, "instance") and hasattr(projection.instance, "id"):
            found.append(str(projection.instance.id))
        elif hasattr(projection, "summary"):
            found.append(str(projection.summary.id))
    return sorted(set(found))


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
        properties[str(field.id)] = {
            "type": _JSON_TYPE.get(field.field_type, "string"),
            "description": str(field.label)[:200],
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
    ids = sorted({str(p.task.id) for p in tasks})
    users = sorted({str(u) for p in tasks for a in p.actions for u in a.eligible_target_ids})
    parameters: dict[str, JsonValue] = {
        "type": "object",
        "properties": {
            "target_id": {"type": "string", "enum": list(ids)},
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
            action = _action_tool(item, runtime, len(tools) + 1)
            if action is not None:
                tools.append(action)
            continue
        targets = _targets(runtime, item.reference.publication_id)
        targeted = bool(targets)
        parameters: dict[str, JsonValue] = {
            "type": "object",
            "properties": (
                {"target_id": {"type": "string", "enum": list(targets)}} if targeted else {}
            ),
            "required": ["target_id"] if targeted else [],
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


def tools_hash(tools: tuple[SessionTool, ...]) -> str:
    rows = [
        [t.name, t.description, t.parameters, str(t.capability.reference.publication_id)]
        for t in tools
    ]
    return snapshot_hash({"tools": rows})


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
    tools: tuple[SessionTool, ...], name: str, args: object
) -> tuple[SessionTool, UUID | None]:
    """A tool call must name a tool of this turn and carry only its declared parameters."""
    tool = next((t for t in tools if t.name == name), None)
    if tool is None or not isinstance(args, dict):
        raise AgentError("session_tool_not_registered")
    if len(json.dumps(args, ensure_ascii=False).encode()) > MAX_TOOL_INPUT_BYTES:
        raise AgentError("session_tool_input_too_large")
    if tool.kind == "Action":
        _check_action_input(tool, args)
    allowed = set(tool.parameters["properties"])  # type: ignore[arg-type]
    if set(args) - allowed or (tool.targeted and "target_id" not in args):
        raise AgentError("session_tool_input_invalid")
    if not tool.targeted:
        return tool, None
    properties: Any = tool.parameters["properties"]
    if args["target_id"] not in properties["target_id"]["enum"]:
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
    items = items[-MAX_TRANSCRIPT_ENTRIES:]
    while items and items[0]["role"] != "user":
        items.pop(0)
    return items


def host_frame(raw: str) -> dict[str, Any]:
    frame = json.loads(raw)
    if not isinstance(frame, dict) or frame.get("type") not in _FRAMES_FROM_HOST:
        raise AgentError("session_host_frame_invalid")
    return frame


def sanitize_tool_name(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "_", name)[:64]


ResultFilter = Callable[[JsonValue, SessionTool, ResourceReference], JsonValue]


def filter_result(
    data: JsonValue, tool: SessionTool, policy: ResourceReference, egress: ResultFilter | None
) -> JsonValue:
    """Fail closed: a result reaches the model only through an injected, bounded egress filter."""
    if egress is None:
        raise AgentError("session_result_egress_unconfigured")
    filtered = egress(data, tool, policy)
    if len(json.dumps(filtered, ensure_ascii=False).encode()) > MAX_TOOL_RESULT_BYTES:
        raise AgentError("session_tool_result_too_large")
    return filtered
