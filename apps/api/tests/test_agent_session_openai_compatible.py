"""Agent session steps for an OpenAI-compatible model (CR-AGENT-OPENAI-COMPATIBLE)."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import SecretStr

from agent_platform_api.provider_boundary import ProviderBoundaryError, chat_operation_endpoint
from agent_platform_api.provider_execution.dsh_session import (
    DshSessionStepTransport,
    parse_sse,
    step_validator,
)
from agent_platform_api.provider_execution.gateway import (
    ChatResult,
    GatewayError,
    GatewayUsage,
    ModelGateway,
)
from tests.test_agent_session import payload, sse, tool_schema

FIXED = "https://api.deepseek.com/chat/completions"


def admission(
    model: str = "qwen-chat", endpoint: str = "http://10.0.0.5:8000/v1", max_tokens: int = 1024
) -> Any:
    options = SimpleNamespace(
        model=model, max_tokens=max_tokens, model_type="Chat", price_valid_until=None
    )
    config = SimpleNamespace(
        protocol="openai-compatible/1",
        deepseek=None,
        openai_compatible=options,
        endpoint=endpoint,
        max_input_bytes=1048576,
    )
    return SimpleNamespace(configuration=config, model_name=model)


TOOLS = (tool_schema("query_1", "d", {"type": "object", "properties": {}}),)


def frame(**changes: Any) -> dict[str, Any]:
    changes.setdefault("model", "qwen-chat")
    return payload(**changes)


def test_a_valid_frame_passes_and_the_sent_body_has_no_thinking() -> None:
    sent = json.loads(step_validator(TOOLS)(admission(), frame()))
    assert "thinking" not in sent and sent["model"] == "qwen-chat"
    assert sent["stream"] is True and sent["stream_options"] == {"include_usage": True}
    tested = json.loads(step_validator(TOOLS, 0)(admission(), frame()))
    assert tested["temperature"] == 0 and "thinking" not in tested


def test_the_frame_is_refused_when_it_differs_from_the_approved_request() -> None:
    validate = step_validator(TOOLS)
    for bad in (
        frame(model="other"),
        frame(tools=[]),
        frame(stream=False),
        frame(thinking={"type": "enabled"}),
        frame(max_tokens=4096),
        frame(response_format={"type": "json_object"}),
        {**frame(), "url": "http://10.0.0.5:8000/v1/chat/completions"},
        {**frame(), "method": "GET"},
    ):
        with pytest.raises(ProviderBoundaryError):
            validate(admission(), bad)


def test_other_protocols_and_non_chat_options_are_refused() -> None:
    config = admission().configuration
    embedding = SimpleNamespace(
        configuration=SimpleNamespace(
            **{
                **vars(config),
                "openai_compatible": SimpleNamespace(
                    **{**vars(config.openai_compatible), "model_type": "Embedding"}
                ),
            }
        ),
        model_name="qwen-chat",
    )
    with pytest.raises(ProviderBoundaryError):
        step_validator(TOOLS)(embedding, frame())
    other = SimpleNamespace(
        configuration=SimpleNamespace(**{**vars(config), "protocol": "dashscope-compatible/1"}),
        model_name="qwen-chat",
    )
    with pytest.raises(ProviderBoundaryError):
        step_validator(TOOLS)(other, frame())


def test_a_reply_without_a_usage_chunk_is_an_unknown_outcome() -> None:
    with pytest.raises(ProviderBoundaryError) as error:
        parse_sse(sse({"choices": [{"delta": {"content": "x"}}]}))
    assert error.value.outcome_unknown


@pytest.mark.parametrize(
    ("saved", "protocol", "expected"),
    [
        (
            "http://10.0.0.5:8000/v1",
            "openai-compatible/1",
            "http://10.0.0.5:8000/v1/chat/completions",
        ),
        (
            "http://10.0.0.5:8000/v1/",
            "openai-compatible/1",
            "http://10.0.0.5:8000/v1/chat/completions",
        ),
        (
            "http://10.0.0.5:8000/v1/chat/completions",
            "openai-compatible/1",
            "http://10.0.0.5:8000/v1/chat/completions",
        ),
        (
            "https://dashscope.aliyuncs.com/compatible-mode/v1",
            "openai-compatible/1",
            "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions",
        ),
        (FIXED, "deepseek-chat/1", FIXED),
    ],
)
def test_the_chat_destination_is_derived_from_the_saved_endpoint(
    saved: str, protocol: str, expected: str
) -> None:
    assert chat_operation_endpoint(saved, protocol) == expected


class FakeGateway(ModelGateway):
    def __init__(self, result: ChatResult | Exception) -> None:
        self.result = result
        self.calls: list[tuple[Any, ...]] = []

    def chat(self, target: Any, api_key: Any, messages: Any, **kwargs: Any) -> ChatResult:
        self.calls.append((target, messages, kwargs))
        on_delta = kwargs.get("on_delta")
        if on_delta is not None and isinstance(self.result, ChatResult):
            for piece in ("he", "llo"):
                on_delta(piece)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def step_admission(
    provider: str = "OpenAI-compatible", endpoint: str = "https://api.example.com/v1"
) -> Any:
    from datetime import UTC, datetime, timedelta

    base = admission(endpoint=endpoint)
    base.configuration.openai_compatible.price_valid_until = datetime.now(UTC) + timedelta(days=1)
    base.configuration.openai_compatible.input_minor_units_per_million = 1000
    base.configuration.openai_compatible.output_minor_units_per_million = 2000
    base.configuration.openai_compatible.reasoning = None
    base.configuration.timeout_seconds = 30
    base.configuration.embedding = None
    base.provider_name = provider
    base.allowed_addresses = ("93.184.216.34",)
    return base


def run_step(
    gateway: FakeGateway,
    *,
    tap: Any = None,
    temperature: int | None = None,
    provider: str = "OpenAI-compatible",
) -> Any:
    from uuid import uuid4

    transport = DshSessionStepTransport(TOOLS, tap, temperature, gateway)
    claim = SimpleNamespace(id=uuid4())
    return transport.run_claim(
        claim,  # type: ignore[arg-type]
        step_admission(provider),
        frame(),
        lambda: SecretStr("sk-synthetic-0123456789"),
        lambda: False,
    )


CALL = {"id": "c1", "type": "function", "function": {"name": "query_1", "arguments": "{}"}}
RESULT = ChatResult("hello", [CALL], "tool_calls", GatewayUsage(11, 3, None), {})


def test_a_step_is_sent_through_the_gateway_and_answered_with_a_host_parsable_sse_body() -> None:
    import base64

    gateway = FakeGateway(RESULT)
    result = run_step(gateway)
    target, messages, kwargs = gateway.calls[0]
    assert target.provider == "OpenAI-compatible" and target.model_id == "qwen-chat"
    assert target.api_base == "https://api.example.com/v1"
    assert messages == json.loads(payload()["body"])["messages"]
    assert kwargs["tools"] == list(TOOLS) and kwargs["stream"] is True
    assert not kwargs.get("max_reasoning") and kwargs["thinking_off"] is True
    body = base64.b64decode(result.output["body_base64"])
    assert parse_sse(body) == (11, 3, "hello", [{"id": "c1", "name": "query_1", "arguments": "{}"}])
    assert body.endswith(b"data: [DONE]\n\n")
    events = [
        json.loads(line[6:]) for line in body.decode().splitlines() if line.startswith("data: {")
    ]
    assert events[0]["choices"][0]["delta"]["tool_calls"][0]["index"] == 0
    assert events[1]["choices"][0]["finish_reason"] == "tool_calls"
    assert events[2]["choices"] == [] and events[2]["usage"]["total_tokens"] == 14
    assert (result.input_tokens, result.output_tokens) == (11, 3)
    assert result.cost_minor_units == (11 * 1000 + 3 * 2000 + 999999) // 1000000
    assert result.content_kind == "agent_session_step"


def test_a_plain_answer_finishes_with_stop_and_the_preview_receives_the_deltas() -> None:
    from agent_platform_api.provider_execution.stream_preview import SseDeltaParser

    seen: list[bytes] = []
    plain = ChatResult("hello", [], None, GatewayUsage(5, 2, None), {})
    run_step(FakeGateway(plain), tap=seen.append)
    parser = SseDeltaParser()
    assert "".join(parser.feed(chunk)[0] for chunk in seen) == "hello"


def test_the_test_conversation_temperature_and_the_deepseek_thinking_switch_reach_the_gateway() -> (
    None
):
    gateway = FakeGateway(RESULT)
    run_step(gateway, temperature=0)
    assert gateway.calls[0][2]["temperature"] == 0


def test_gateway_failures_keep_their_code_and_unknown_flag() -> None:
    failure = GatewayError("provider_rate_limited", detail="slow down")
    with pytest.raises(GatewayError) as caught:
        run_step(FakeGateway(failure))
    assert caught.value.code == "provider_rate_limited" and caught.value.outcome_unknown is False
