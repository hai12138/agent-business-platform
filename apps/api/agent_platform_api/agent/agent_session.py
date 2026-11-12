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


def build_tools(context: LayeredContext) -> tuple[SessionTool, ...]:
    """Query tools only (actions are registered in D2); targets come from current projections."""
    capabilities = context.layers[2].items
    runtime = context.layers[3].items
    tools: list[SessionTool] = []
    for item in capabilities:
        if item.kind != "Query":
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


def resolve_tool(
    tools: tuple[SessionTool, ...], name: str, args: object
) -> tuple[SessionTool, UUID | None]:
    """A tool call must name a tool of this turn and carry only its declared parameters."""
    tool = next((t for t in tools if t.name == name), None)
    if tool is None or not isinstance(args, dict):
        raise AgentError("session_tool_not_registered")
    if len(json.dumps(args, ensure_ascii=False).encode()) > MAX_TOOL_INPUT_BYTES:
        raise AgentError("session_tool_input_too_large")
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
