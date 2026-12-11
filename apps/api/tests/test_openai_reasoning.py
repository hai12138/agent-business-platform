"""Analyst and connection test use the model's highest reasoning (OpenAI-compatible)."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import SecretStr
from test_openai_compatible import admission, configuration, options

from agent_platform_api import openai_compatible_protocol as protocol
from agent_platform_api.provider_boundary import (
    REASONING_WIRE_PARAMETERS,
    ProviderBoundaryError,
)
from agent_platform_api.provider_execution import transport
from agent_platform_api.provider_execution.transport import AdmittedHTTPStransport

CONTEXT = {"input": "synthetic"}
EXPECTED = {
    "deepseek": {"thinking": {"type": "enabled"}},
    "qwen": {"enable_thinking": True},
    "openai_effort": {"reasoning_effort": "high"},
    "glm": {"thinking": {"type": "enabled"}},
    "vllm_template": {"chat_template_kwargs": {"enable_thinking": True}},
    "ollama_think": {"think": True},
}


def config(reasoning: str | None, **overrides: Any) -> Any:
    raw = options("Chat", **({"reasoning": reasoning} if reasoning else {})).model_dump(mode="json")
    return configuration("Chat", openai_compatible=raw, **overrides)


@pytest.mark.parametrize("mode", sorted(EXPECTED))
def test_each_mode_sends_exactly_its_highest_reasoning_switch_and_streams(mode: str) -> None:
    assert REASONING_WIRE_PARAMETERS[mode] == EXPECTED[mode]
    wire = json.loads(protocol.prepare_request(config(mode), CONTEXT))
    assert wire["stream"] is True and wire["stream_options"] == {"include_usage": True}
    assert "response_format" not in wire
    for key, value in EXPECTED[mode].items():
        assert wire[key] == value
    extra = set(wire) - {"model", "messages", "stream", "stream_options", "max_tokens"}
    assert extra == set(EXPECTED[mode])
    assert "without Markdown fences" in wire["messages"][0]["content"]


@pytest.mark.parametrize("mode", [None, "none"])
def test_a_model_without_reasoning_keeps_the_plain_json_mode_request(mode: str | None) -> None:
    wire = json.loads(protocol.prepare_request(config(mode), CONTEXT))
    assert wire["stream"] is False and wire["response_format"] == {"type": "json_object"}
    assert "stream_options" not in wire and "thinking" not in wire and "enable_thinking" not in wire


def test_other_workloads_never_get_reasoning_parameters() -> None:
    other = SimpleNamespace(
        openai_compatible=options("Chat", reasoning="qwen"),
        allowed_context="agent-session-context/1",
        execution_profile="agent-session/1",
    )
    assert protocol.reasoning_requested(other) is False  # type: ignore[arg-type]
    routing = SimpleNamespace(
        openai_compatible=options("Chat", reasoning="qwen"),
        allowed_context="routing-case-context/1",
        execution_profile="routing-case-generation/1",
    )
    assert protocol.reasoning_requested(routing) is False  # type: ignore[arg-type]
    analyst = config(
        "qwen",
        execution_profile="business-analyst-max/1",
        timeout_seconds=600,
        max_input_bytes=131072,
        max_output_bytes=262144,
    )
    assert protocol.reasoning_requested(analyst) is True


def test_reasoning_is_chat_only() -> None:
    with pytest.raises(ValueError):
        options("Embedding", reasoning="qwen")


def sse(*events: dict[str, Any] | str) -> bytes:
    lines = [e if isinstance(e, str) else "data: " + json.dumps(e) for e in events]
    return ("\n\n".join(lines) + "\n\n").encode()


ANSWER = {"kind": "questions", "questions": ["q"]}


def stream_events(
    answer: str, *, reasoning: bool = True, usage: bool = True, finish: str = "stop"
) -> bytes:
    events: list[dict[str, Any] | str] = []
    if reasoning:
        events.append(
            {
                "model": "synthetic-model",
                "choices": [{"index": 0, "delta": {"reasoning_content": "SECRET-THOUGHT"}}],
            }
        )
        events.append(
            {
                "model": "synthetic-model",
                "choices": [{"index": 0, "delta": {"reasoning": "SECRET-THOUGHT-2"}}],
            }
        )
    half = len(answer) // 2
    for part in (answer[:half], answer[half:]):
        events.append(
            {"model": "synthetic-model", "choices": [{"index": 0, "delta": {"content": part}}]}
        )
    events.append(
        {
            "model": "synthetic-model",
            "choices": [{"index": 0, "delta": {}, "finish_reason": finish}],
        }
    )
    if usage:
        events.append(
            {
                "model": "synthetic-model",
                "choices": [],
                "usage": {
                    "prompt_tokens": 100,
                    "completion_tokens": 900,
                    "total_tokens": 1000,
                    "completion_tokens_details": {"reasoning_tokens": 700},
                },
            }
        )
    events.append("data: [DONE]")
    return sse(*events)


def test_the_stream_yields_only_the_final_answer_and_counts_reasoning_tokens() -> None:
    output, cost, prompt, completion = protocol.parse_stream_with_usage(
        config("qwen"), stream_events(json.dumps(ANSWER))
    )
    assert output == ANSWER and (prompt, completion) == (100, 900)
    assert cost == (100 * 1000 + 900 * 2000 + 999999) // 1000000


def test_fenced_json_is_accepted_and_commentary_is_not() -> None:
    fenced = "```json\n" + json.dumps(ANSWER) + "\n```"
    assert protocol.parse_stream_with_usage(config("qwen"), stream_events(fenced))[0] == ANSWER
    with pytest.raises(ValueError):
        protocol.parse_stream_with_usage(
            config("qwen"), stream_events("Sure! " + json.dumps(ANSWER))
        )


@pytest.mark.parametrize(
    "raw",
    [
        stream_events(json.dumps(ANSWER), usage=False),
        stream_events(json.dumps(ANSWER), finish="length"),
        stream_events(json.dumps(ANSWER)).replace(b"data: [DONE]\n\n", b""),
        stream_events(json.dumps(ANSWER)).replace(b"synthetic-model", b"other-model"),
    ],
)
def test_an_incomplete_or_foreign_stream_is_unproven(raw: bytes) -> None:
    with pytest.raises(ProviderBoundaryError) as caught:
        protocol.parse_stream_with_usage(config("qwen"), raw)
    assert caught.value.code == "provider_response_unproven" and caught.value.outcome_unknown


class FakeConnection:
    status = 200
    requests: list[dict[str, Any]] = []
    body = b""

    def __init__(self, *args: Any) -> None:
        self.sock = None

    def connect(self) -> None:
        self.sock = SimpleNamespace(settimeout=lambda value: None)  # type: ignore[assignment]

    def request(self, method: str, path: str, *, body: bytes, headers: dict[str, str]) -> None:
        type(self).requests.append({"path": path, "body": json.loads(body), "headers": headers})

    def getresponse(self) -> Any:
        state = {"raw": type(self).body}

        def read1(size: int) -> bytes:
            part, state["raw"] = state["raw"][:size], state["raw"][size:]
            return part

        return SimpleNamespace(
            status=type(self).status,
            getheader=lambda *_: "text/event-stream; charset=utf-8",
            read1=read1,
        )

    def settimeout(self, value: float) -> None: ...
    def close(self) -> None: ...


@pytest.fixture
def stream(monkeypatch: pytest.MonkeyPatch) -> type[FakeConnection]:
    FakeConnection.requests, FakeConnection.status = [], 200
    FakeConnection.body = stream_events(json.dumps(ANSWER))
    monkeypatch.setattr(
        transport, "resolve_destination", lambda a, d: ("api.example.com", 443, ("93.184.216.34",))
    )
    monkeypatch.setattr(transport, "PinnedHTTPSConnection", FakeConnection)
    return FakeConnection


def run_analyst() -> Any:
    analyst = config(
        "qwen",
        execution_profile="business-analyst-max/1",
        timeout_seconds=600,
        max_input_bytes=131072,
        max_output_bytes=262144,
    )
    return AdmittedHTTPStransport().run(
        admission(analyst), CONTEXT, lambda: SecretStr("sk-test"), lambda: False
    )


def test_the_analyst_call_streams_with_reasoning_over_the_pinned_connection(
    stream: type[FakeConnection],
) -> None:
    result = run_analyst()
    sent = stream.requests[0]
    assert sent["path"] == "/v1/chat/completions"
    assert sent["body"]["enable_thinking"] is True and sent["body"]["stream"] is True
    assert sent["headers"]["Accept"] == "text/event-stream"
    assert result.output == ANSWER and (result.input_tokens, result.output_tokens) == (100, 900)
    assert "SECRET-THOUGHT" not in json.dumps(result.output)


def test_the_connection_test_also_sends_the_reasoning_switch(stream: type[FakeConnection]) -> None:
    probe = config("openai_effort")
    AdmittedHTTPStransport().run(
        admission(probe), CONTEXT, lambda: SecretStr("sk-test"), lambda: False
    )
    body = stream.requests[0]["body"]
    assert body["reasoning_effort"] == "high" and "response_format" not in body


def run_analyst_with(answer: str) -> Any:
    FakeConnection.body = stream_events(answer)
    return run_analyst()


def test_a_schema_miss_is_a_structural_rejection_of_a_completed_metered_call(
    stream: type[FakeConnection],
) -> None:
    broken = {"kind": "interview", "interview": {"statement": "s", "operations": [{"op": "nope"}]}}
    result = run_analyst_with(json.dumps(broken))
    assert result.output["kind"] == "content_rejected" and result.output["code"] == "schema"
    problems = result.output["problems"]
    assert 1 <= len(problems) <= 20 and all(set(p) == {"path", "type", "message"} for p in problems)
    assert (result.input_tokens, result.output_tokens) == (100, 900)
    assert "nope" not in json.dumps(result.output)


def test_text_that_is_not_json_is_an_invalid_json_rejection(stream: type[FakeConnection]) -> None:
    result = run_analyst_with("Here is my answer, no JSON at all")
    assert result.output == {"kind": "content_rejected", "code": "invalid_json", "problems": []}
    assert (result.input_tokens, result.output_tokens) == (100, 900)


def test_a_valid_analyst_answer_is_returned_normalized(stream: type[FakeConnection]) -> None:
    result = run_analyst_with(json.dumps(ANSWER))
    assert result.output["kind"] == "questions" and result.output["questions"] == ["q"]


def test_the_connection_test_still_fails_on_a_malformed_answer(
    stream: type[FakeConnection],
) -> None:
    FakeConnection.body = stream_events("not json")
    probe = config("openai_effort")
    with pytest.raises(ProviderBoundaryError):
        AdmittedHTTPStransport().run(
            admission(probe), CONTEXT, lambda: SecretStr("sk-test"), lambda: False
        )
