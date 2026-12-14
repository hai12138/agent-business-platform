"""Agent-session model steps: one admitted provider call per agent-host HTTP callback.

The agent host builds each chat request; this module is platform-trusted. It checks the request
against the turn's registered tool list, sends it through the model gateway with the injected key,
and takes usage from the provider's own final usage block. Host-reported usage is never used; a
missing usage block leaves the outcome unknown with the reservation retained.
"""

import base64
import json
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import JsonValue, SecretStr

from agent_platform_api.provider_boundary import ProviderBoundaryError, chat_options
from agent_platform_api.provider_http import ProviderUsageResult

from .domain import ProviderAdmission, ProviderClaim
from .gateway import ChatResult, ModelGateway
from .gateway_transport import target_of

STEP_RESPONSE_LIMIT = 3 * 1024 * 1024
_ENDPOINT = "https://api.deepseek.com/chat/completions"
_KEYS = {"model", "messages", "stream", "stream_options", "thinking", "max_tokens", "tools"}
_ROLES = {"system", "user", "assistant", "tool"}


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("duplicate_json_field")
        value[key] = item
    return value


def _by_name(items: Any) -> Any:
    """DSH registers tools in its own order; the set is compared by function name."""
    if not isinstance(items, list) or not all(
        isinstance(item, dict) and isinstance(item.get("function"), dict) for item in items
    ):
        return None
    names = [item["function"].get("name") for item in items]
    if len(set(map(str, names))) != len(names):
        return None
    return sorted(items, key=lambda item: str(item["function"]["name"]))


def tool_schema(name: str, description: str, parameters: JsonValue) -> dict[str, JsonValue]:
    return {
        "type": "function",
        "function": {"name": name, "description": description, "parameters": parameters},
    }


def _message_ok(message: object) -> bool:
    if not isinstance(message, dict) or message.get("role") not in _ROLES:
        return False
    role, keys = message["role"], set(message)
    if role == "tool":
        return keys == {"role", "tool_call_id", "content"} and all(
            isinstance(message[k], str) for k in ("tool_call_id", "content")
        )
    if role == "assistant" and "tool_calls" in message:
        calls = message["tool_calls"]
        return (
            (
                keys <= {"role", "content", "tool_calls"}
                and message.get("content") in (None, "")
                or isinstance(message.get("content"), str)
            )
            and isinstance(calls, list)
            and bool(calls)
            and all(
                isinstance(call, dict)
                and set(call) == {"id", "type", "function"}
                and call["type"] == "function"
                and isinstance(call["id"], str)
                and isinstance(call["function"], dict)
                and set(call["function"]) == {"name", "arguments"}
                and all(isinstance(call["function"][k], str) for k in ("name", "arguments"))
                for call in calls
            )
        )
    return keys == {"role", "content"} and isinstance(message["content"], str)


def step_validator(
    tools: tuple[dict[str, JsonValue], ...],
    temperature: int | None = None,
) -> Callable[[ProviderAdmission, JsonValue], str]:
    """Closed request check: exact model, endpoint and tools, no response_format, bounded size.

    The harness body never carries a temperature (`_KEYS`). For test conversations the platform
    adds `temperature` here, after the check and before the provider request; the harness is
    unchanged and the checked body is what is sent."""

    def validate(admission: ProviderAdmission, payload: JsonValue) -> str:
        config = admission.configuration
        options = chat_options(config)
        if options is None:
            raise ProviderBoundaryError("provider_configuration_invalid")
        # The step frame carries a fixed placeholder address (the child has no network); only
        # DeepSeek also requires it to be the registered endpoint. The destination is never taken
        # from the frame.
        deepseek = config.protocol == "deepseek-chat/1"
        if not isinstance(payload, dict) or set(payload) != {"url", "method", "body"}:
            raise ProviderBoundaryError("provider_step_frame_invalid")
        if (
            payload["url"] != _ENDPOINT
            or (deepseek and payload["url"] != config.endpoint)
            or payload["method"] != "POST"
        ):
            raise ProviderBoundaryError("provider_step_endpoint_invalid")
        if not isinstance(payload["body"], str):
            raise ProviderBoundaryError("provider_step_body_invalid")
        body = payload["body"]
        if len(body.encode()) > config.max_input_bytes:
            raise ProviderBoundaryError("provider_step_body_too_large")
        try:
            wire = json.loads(body, object_pairs_hook=_unique)
        except (ValueError, TypeError):
            raise ProviderBoundaryError("provider_step_body_invalid") from None
        if not isinstance(wire, dict) or set(wire) - _KEYS:
            raise ProviderBoundaryError("provider_step_keys_invalid")
        if wire.get("model") != admission.model_name or wire.get("model") != options.model:
            raise ProviderBoundaryError("provider_step_model_invalid")
        if (
            wire.get("stream") is not True
            or wire.get("stream_options") != {"include_usage": True}
            or wire.get("thinking") != {"type": "disabled"}
        ):
            raise ProviderBoundaryError("provider_step_stream_invalid")
        if options.max_tokens is None:
            # The locked gateway artifact applies its own default when no cap is sent.
            sent = wire.get("max_tokens")
            if sent is not None and (type(sent) is not int or not 1 <= sent <= 393216):
                raise ProviderBoundaryError("provider_step_max_tokens_invalid")
        elif type(wire.get("max_tokens")) is not int or not 1 <= wire["max_tokens"] <= (
            options.max_tokens
        ):
            raise ProviderBoundaryError("provider_step_max_tokens_invalid")
        if _by_name(wire.get("tools", [])) != _by_name(list(tools)):
            raise ProviderBoundaryError("provider_step_tools_mismatch")
        messages = wire.get("messages")
        if not isinstance(messages, list) or not 1 <= len(messages) <= 400:
            raise ProviderBoundaryError("provider_step_messages_invalid")
        if not all(_message_ok(message) for message in messages):
            raise ProviderBoundaryError("provider_step_message_shape_invalid")
        if not deepseek:
            # `thinking` is DeepSeek-specific; the other fields go out unchanged.
            wire = {key: value for key, value in wire.items() if key != "thinking"}
        if temperature is not None:
            wire = {**wire, "temperature": temperature}
        if temperature is not None or not deepseek:
            return json.dumps(wire, ensure_ascii=False)
        return body

    return validate


def parse_sse(raw: bytes) -> tuple[int, int, str, list[dict[str, JsonValue]]]:
    """Provider usage (input, output), assistant text and tool calls from a complete SSE body."""
    usage: tuple[int, int] | None = None
    text: list[str] = []
    calls: dict[int, dict[str, Any]] = {}
    for line in raw.decode("utf-8", "strict").splitlines():
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            continue
        event = json.loads(data)
        found = event.get("usage")
        if isinstance(found, dict):
            usage = (int(found["prompt_tokens"]), int(found["completion_tokens"]))
        for choice in event.get("choices", []):
            delta = choice.get("delta", {})
            if isinstance(delta.get("content"), str):
                text.append(delta["content"])
            for call in delta.get("tool_calls") or []:
                slot = calls.setdefault(
                    int(call.get("index", 0)), {"id": "", "name": "", "arguments": ""}
                )
                slot["id"] = call.get("id") or slot["id"]
                function = call.get("function") or {}
                slot["name"] = function.get("name") or slot["name"]
                slot["arguments"] += function.get("arguments") or ""
    if usage is None:
        raise ProviderBoundaryError("provider_response_unproven", outcome_unknown=True)
    ordered = [calls[i] for i in sorted(calls)]
    return usage[0], usage[1], "".join(text), ordered


def sse_chunk(payload: dict[str, Any]) -> bytes:
    return (
        b"data: "
        + json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
        + b"\n\n"
    )


def step_sse(identity: str, model: str, result: ChatResult) -> bytes:
    """An OpenAI-shaped chat-completion SSE body built from the gateway result: what the agent
    host's chat-completions adapter parses (deltas, one finish reason, a usage chunk, [DONE])."""
    created = int(time.time())

    def chunk(choices: list[dict[str, Any]], **extra: Any) -> bytes:
        return sse_chunk(
            {
                "id": identity,
                "object": "chat.completion.chunk",
                "created": created,
                "model": model,
                "choices": choices,
                **extra,
            }
        )

    delta: dict[str, Any] = {"role": "assistant"}
    if result.content:
        delta["content"] = result.content
    if result.tool_calls:
        delta["tool_calls"] = [
            {"index": index, **call} for index, call in enumerate(result.tool_calls)
        ]
    finish = result.finish_reason or ("tool_calls" if result.tool_calls else "stop")
    usage = result.usage
    return b"".join(
        (
            chunk([{"index": 0, "delta": delta, "finish_reason": None}]),
            chunk([{"index": 0, "delta": {}, "finish_reason": finish}]),
            chunk(
                [],
                usage={
                    "prompt_tokens": usage.input_tokens,
                    "completion_tokens": usage.output_tokens,
                    "total_tokens": usage.input_tokens + usage.output_tokens,
                },
            ),
            b"data: [DONE]\n\n",
        )
    )


class DshSessionStepTransport:
    """ClaimExecutionTransport for one agent-host chat step, sent through the model gateway.

    The host builds an OpenAI-format request and expects an OpenAI chat-completions SSE body back;
    the platform checks the request, sends it with `ModelGateway.chat` (no reasoning parameters) and
    answers with a synthesized SSE body. The host never sees the key."""

    evidence_kind: Literal["real_provider", "synthetic_transport"] = "real_provider"

    def __init__(
        self,
        tools: tuple[dict[str, JsonValue], ...],
        stream: Callable[[bytes], None] | None = None,
        temperature: int | None = None,
        gateway: ModelGateway | None = None,
    ) -> None:
        self.tools = tools
        self.validate = step_validator(tools, temperature)
        self.stream = stream
        self.gateway = gateway or ModelGateway()

    def run_claim(
        self,
        claim: ProviderClaim,
        admission: ProviderAdmission,
        context: JsonValue,
        resolve: Callable[[], SecretStr],
        cancelled: Callable[[], bool],
    ) -> ProviderUsageResult:
        options = chat_options(admission.configuration)
        if options is None:
            raise ProviderBoundaryError("provider_configuration_invalid")
        if options.price_valid_until <= datetime.now(UTC):
            raise ProviderBoundaryError("provider_price_unavailable")
        wire = json.loads(self.validate(admission, context))
        secret = resolve()
        value = secret.get_secret_value()
        if not value or len(value) > 8192 or any(not 33 <= ord(c) <= 126 for c in value):
            raise ProviderBoundaryError("provider_credential_unavailable")
        target = target_of(admission)
        tap = self.stream

        def preview(text: str) -> None:
            if tap is not None:
                tap(sse_chunk({"choices": [{"index": 0, "delta": {"content": text}}]}))

        result = self.gateway.chat(
            target,
            secret,
            wire["messages"],
            tools=wire.get("tools") or None,
            max_tokens=wire.get("max_tokens"),
            stream=True,
            cancelled=cancelled,
            temperature=wire.get("temperature"),
            thinking_off=True,
            on_delta=preview if tap is not None else None,
        )
        body = step_sse(f"chatcmpl-{claim.id}", target.model_id, result)
        if len(body) > STEP_RESPONSE_LIMIT:
            raise ProviderBoundaryError("provider_response_unproven", outcome_unknown=True)
        usage = result.usage
        cost = (
            usage.input_tokens * options.input_minor_units_per_million
            + usage.output_tokens * (options.output_minor_units_per_million or 0)
            + 999999
        ) // 1000000
        return ProviderUsageResult(
            output={
                "status": 200,
                "content_type": "text/event-stream",
                "body_base64": base64.b64encode(body).decode("ascii"),
            },
            cost_minor_units=cost,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            content_kind="agent_session_step",
        )
