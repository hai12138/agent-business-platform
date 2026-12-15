# ruff: noqa: E501
"""The model gateway (LiteLLM as a library): mapping, reasoning, streaming, errors, destination."""

from __future__ import annotations

import socket
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from litellm import exceptions as lx
from pydantic import SecretStr

from agent_platform_api.provider_execution import gateway as gw
from agent_platform_api.provider_execution.gateway import (
    GatewayError,
    GatewayTarget,
    ModelGateway,
    api_root,
    litellm_model,
    map_error,
    reasoning_arguments,
    sanitize,
)

KEY = SecretStr("sk-live-0123456789abcdef")


def target(provider: str = "OpenAI-compatible", **changes: Any) -> GatewayTarget:
    values: dict[str, Any] = {
        "provider": provider,
        "model_id": "m1",
        "api_base": "https://api.example.com/v1/chat/completions",
        "model_type": "Chat",
        "location": "cloud",
        "reasoning": None,
        "timeout_seconds": 30,
    }
    values.update(changes)
    return GatewayTarget(**values)


@pytest.fixture(autouse=True)
def public_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("93.184.216.34", 443))]
    )


class Recorder:
    def __init__(self, response: Any) -> None:
        self.calls: list[dict[str, Any]] = []
        self.response = response

    def __call__(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


def completion(content: str = "pong", tool_calls: Any = None) -> Any:
    message = SimpleNamespace(content=content, tool_calls=tool_calls, reasoning_content="SECRET")
    usage = SimpleNamespace(
        prompt_tokens=10,
        completion_tokens=5,
        completion_tokens_details=SimpleNamespace(reasoning_tokens=3),
    )
    return SimpleNamespace(
        choices=[SimpleNamespace(message=message, finish_reason="stop")], usage=usage
    )


def install(monkeypatch: pytest.MonkeyPatch, name: str, response: Any) -> Recorder:
    recorder = Recorder(response)
    monkeypatch.setattr(gw.litellm, name, recorder)
    return recorder


# ---- mapping -------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("provider", "base", "model", "root"),
    [
        ("DeepSeek", "https://api.deepseek.com/chat/completions", "deepseek/m1", "https://api.deepseek.com"),
        ("阿里百炼", "https://dashscope.aliyuncs.com/compatible-mode/v1", "dashscope/m1", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
        ("阿里百炼", "https://dashscope.aliyuncs.com/compatible-mode/v1/embeddings", "dashscope/m1", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
        ("OpenAI-compatible", "https://api.example.com/v1/", "openai/m1", "https://api.example.com/v1"),
        ("OpenAI-compatible-local", "https://llm.internal.example/v1/chat/completions", "openai/m1", "https://llm.internal.example/v1"),
        ("My gateway", "https://gw.example.com/v1", "openai/m1", "https://gw.example.com/v1"),
    ],
)  # fmt: skip
def test_provider_and_address_mapping(
    monkeypatch: pytest.MonkeyPatch, provider: str, base: str, model: str, root: str
) -> None:
    chosen = target(provider, api_base=base)
    assert litellm_model(chosen) == model and api_root(base) == root
    recorder = install(monkeypatch, "completion", completion())
    ModelGateway().chat(chosen, KEY, [{"role": "user", "content": "x"}])
    call = recorder.calls[0]
    assert call["model"] == model and call["api_base"] == root
    assert call["api_key"] == KEY.get_secret_value()
    assert call["num_retries"] == 0 and call["max_retries"] == 0 and call["timeout"] == 30


# ---- reasoning and json mode -----------------------------------------------------------------------
@pytest.mark.parametrize(
    ("provider", "mode", "expected"),
    [
        ("DeepSeek", None, {"reasoning_effort": "high"}),
        ("阿里百炼", "none", {"reasoning_effort": "high"}),
        ("OpenAI-compatible", "openai_effort", {"reasoning_effort": "high"}),
        ("OpenAI-compatible", "deepseek", {"extra_body": {"thinking": {"type": "enabled"}}}),
        ("OpenAI-compatible", "glm", {"extra_body": {"thinking": {"type": "enabled"}}}),
        ("OpenAI-compatible", "qwen", {"extra_body": {"enable_thinking": True}}),
        ("OpenAI-compatible-local", "vllm_template", {"extra_body": {"chat_template_kwargs": {"enable_thinking": True}}}),
        ("OpenAI-compatible-local", "ollama_think", {"extra_body": {"think": True}}),
        ("OpenAI-compatible", "none", {}),
        ("OpenAI-compatible", None, {}),
    ],
)  # fmt: skip
def test_highest_reasoning_per_provider_and_mode(
    monkeypatch: pytest.MonkeyPatch, provider: str, mode: Any, expected: dict[str, Any]
) -> None:
    assert reasoning_arguments(target(provider, reasoning=mode)) == expected
    recorder = install(monkeypatch, "completion", completion())
    ModelGateway().chat(
        target(provider, reasoning=mode), KEY, [], max_reasoning=True, json_object=True
    )
    call = recorder.calls[0]
    assert "response_format" not in call
    for key, value in expected.items():
        assert call[key] == value
    assert call["model"].startswith(("deepseek/", "dashscope/", "openai/"))


def test_json_object_only_without_max_reasoning_and_nothing_is_dropped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recorder = install(monkeypatch, "completion", completion())
    ModelGateway().chat(target(), KEY, [], json_object=True, max_tokens=7)
    call = recorder.calls[0]
    assert call["response_format"] == {"type": "json_object"} and call["max_tokens"] == 7
    assert "reasoning_effort" not in call and "extra_body" not in call
    assert gw.litellm.drop_params is False and gw.litellm.telemetry is False


def test_non_stream_result_has_usage_tool_calls_and_no_reasoning_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    call = SimpleNamespace(id="c1", function=SimpleNamespace(name="lookup", arguments='{"a":1}'))
    install(monkeypatch, "completion", completion("", [call]))
    result = ModelGateway().chat(
        target(), KEY, [{"role": "user", "content": "x"}], tools=[{"type": "function"}]
    )
    assert result.usage == gw.GatewayUsage(10, 5, 3)
    assert result.tool_calls == [
        {"id": "c1", "type": "function", "function": {"name": "lookup", "arguments": '{"a":1}'}}
    ]
    assert result.message["role"] == "assistant" and "SECRET" not in str(result.message)


# ---- streaming -------------------------------------------------------------------------------------
class FakeStream:
    def __init__(self, chunks: list[Any]) -> None:
        self.chunks, self.closed = chunks, False

    def __iter__(self) -> Iterator[Any]:
        yield from self.chunks

    def close(self) -> None:
        self.closed = True


def chunk(
    text: str | None = None,
    reasoning: str | None = None,
    usage: Any = None,
    finish: str | None = None,
    tools: Any = None,
) -> Any:
    delta = SimpleNamespace(content=text, reasoning_content=reasoning, tool_calls=tools)
    choices = [SimpleNamespace(delta=delta, finish_reason=finish)] if usage is None else []
    return SimpleNamespace(choices=choices, usage=usage)


USAGE = SimpleNamespace(
    prompt_tokens=100,
    completion_tokens=900,
    completion_tokens_details=SimpleNamespace(reasoning_tokens=700),
)


def test_stream_accumulates_content_and_tool_calls_and_discards_reasoning(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    part1 = [
        SimpleNamespace(index=0, id="c1", function=SimpleNamespace(name="look", arguments='{"a"'))
    ]
    part2 = [
        SimpleNamespace(index=0, id=None, function=SimpleNamespace(name="up", arguments=":1}"))
    ]
    stream = FakeStream(
        [
            chunk(reasoning="SECRET-THOUGHT"),
            chunk("Hel"),
            chunk("lo", tools=part1),
            chunk(tools=part2, finish="stop"),
            chunk(usage=USAGE),
        ]
    )
    recorder = install(monkeypatch, "completion", stream)
    result = ModelGateway().chat(target("阿里百炼"), KEY, [], max_reasoning=True, stream=True)
    assert result.content == "Hello" and result.finish_reason == "stop"
    assert result.tool_calls == [
        {"id": "c1", "type": "function", "function": {"name": "lookup", "arguments": '{"a":1}'}}
    ]
    assert result.usage == gw.GatewayUsage(100, 900, 700)
    assert "SECRET" not in repr(result)
    call = recorder.calls[0]
    assert call["stream"] is True and call["stream_options"] == {"include_usage": True}
    assert stream.closed


def test_a_completed_stream_without_usage_is_unknown(monkeypatch: pytest.MonkeyPatch) -> None:
    install(monkeypatch, "completion", FakeStream([chunk("x", finish="stop")]))
    with pytest.raises(GatewayError) as caught:
        ModelGateway().chat(target(), KEY, [], stream=True)
    assert (caught.value.code, caught.value.outcome_unknown) == ("provider_usage_missing", True)


class TimedStream(FakeStream):
    """Chunks that each take `step` seconds on the fake clock."""

    def __init__(self, chunks: list[Any], clock: dict[str, float], step: float) -> None:
        super().__init__(chunks)
        self.clock, self.step, self.delivered = clock, step, 0

    def __iter__(self) -> Any:
        for item in self.chunks:
            self.clock["t"] += self.step
            self.delivered += 1
            yield item


def test_cancellation_is_checked_at_most_once_a_second_and_closes_the_stream(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = {"t": 0.0}
    monkeypatch.setattr(gw, "time", SimpleNamespace(monotonic=lambda: clock["t"]))
    stream = TimedStream([chunk("x") for _ in range(12)] + [chunk(usage=USAGE)], clock, 0.4)
    install(monkeypatch, "completion", stream)
    checks: list[float] = []

    def cancelled() -> bool:
        checks.append(clock["t"])
        return len(checks) >= 3  # the third check (after about two seconds) sees the stop

    with pytest.raises(GatewayError) as caught:
        ModelGateway().chat(target(), KEY, [], stream=True, cancelled=cancelled)
    assert caught.value.code == "provider_cancelled" and caught.value.outcome_unknown is True
    assert stream.closed
    assert len(checks) == 3 and all(b - a >= 1.0 for a, b in zip(checks, checks[1:], strict=False))
    assert stream.delivered < 13  # the rest of the answer was never read


def test_the_first_chunk_is_always_checked_so_a_stop_before_the_answer_is_seen_at_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stream = FakeStream([chunk("a"), chunk(usage=USAGE)])
    install(monkeypatch, "completion", stream)
    with pytest.raises(GatewayError) as caught:
        ModelGateway().chat(target(), KEY, [], stream=True, cancelled=lambda: True)
    assert caught.value.code == "provider_cancelled" and stream.closed


# ---- errors ----------------------------------------------------------------------------------------
def build(cls: type[Exception], message: str = "vendor says no") -> Exception:
    response = httpx.Response(400, request=httpx.Request("POST", "https://api.example.com"))
    extra: dict[str, Any] = {}
    if cls in (lx.PermissionDeniedError, lx.UnprocessableEntityError):
        extra["response"] = response
    if cls is lx.APIError:
        extra["status_code"] = 418
    return cls(message=message, model="m1", llm_provider="p", **extra)  # type: ignore[call-arg]


@pytest.mark.parametrize(
    ("error_class", "code", "unknown"),
    [
        (lx.AuthenticationError, "provider_invalid_key", False),
        (lx.PermissionDeniedError, "provider_invalid_key", False),
        (lx.NotFoundError, "provider_model_unsupported", False),
        (lx.BadRequestError, "provider_request_rejected", False),
        (lx.UnprocessableEntityError, "provider_request_rejected", False),
        (lx.ContextWindowExceededError, "provider_request_rejected", False),
        (lx.ContentPolicyViolationError, "provider_request_rejected", False),
        (lx.RateLimitError, "provider_rate_limited", False),
        (lx.Timeout, "provider_timeout", True),
        (lx.InternalServerError, "provider_service_error", True),
        (lx.ServiceUnavailableError, "provider_service_error", True),
        (lx.BadGatewayError, "provider_service_error", True),
        (lx.APIError, "provider_response_unproven", True),
    ],
)
def test_each_litellm_error_maps_to_a_finite_code(
    monkeypatch: pytest.MonkeyPatch, error_class: type[Exception], code: str, unknown: bool
) -> None:
    install(monkeypatch, "completion", build(error_class))
    with pytest.raises(GatewayError) as caught:
        ModelGateway().chat(target(), KEY, [])
    assert (caught.value.code, caught.value.outcome_unknown) == (code, unknown)
    assert "vendor says no" in caught.value.detail


def test_a_connection_failure_with_a_socket_cause_means_nothing_was_sent() -> None:
    error = lx.APIConnectionError(
        message="Connection refused", llm_provider="p", model="m", request=None
    )
    error.__cause__ = ConnectionRefusedError("refused")
    mapped = map_error(error)
    assert (mapped.code, mapped.outcome_unknown) == ("provider_connect_failed", False)
    ambiguous = lx.APIConnectionError(message="odd", llm_provider="p", model="m", request=None)
    assert map_error(ambiguous).outcome_unknown is True


def test_the_vendor_message_never_carries_a_key(monkeypatch: pytest.MonkeyPatch) -> None:
    secret = KEY.get_secret_value()
    message = f"Incorrect API key provided: {secret}. Authorization: Bearer {secret} api_key=sk-another-secret-1"
    install(monkeypatch, "completion", build(lx.AuthenticationError, message))
    with pytest.raises(GatewayError) as caught:
        ModelGateway().chat(target(), KEY, [])
    detail = caught.value.detail
    assert secret not in detail and "sk-another" not in detail and "Bearer sk" not in detail
    assert len(detail) <= 300 and "Incorrect API key" in detail
    assert len(sanitize("x" * 1000)) == 300


# ---- destination -----------------------------------------------------------------------------------
def test_a_cloud_host_that_resolves_to_a_private_address_is_denied_before_any_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("10.0.0.7", 443))])
    recorder = install(monkeypatch, "completion", completion())
    with pytest.raises(GatewayError) as caught:
        ModelGateway().chat(target(), KEY, [])
    assert caught.value.code == "provider_destination_denied" and recorder.calls == []


def test_http_is_only_for_a_local_target_inside_the_approved_addresses(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recorder = install(monkeypatch, "completion", completion())
    with pytest.raises(GatewayError):
        ModelGateway().chat(target(api_base="http://api.example.com/v1"), KEY, [])
    monkeypatch.setattr(
        socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("192.168.1.20", 11434))]
    )
    local = target(
        "OpenAI-compatible-local",
        api_base="http://192.168.1.20:11434/v1",
        location="local",
        approved_addresses=("192.168.1.20",),
    )
    ModelGateway().chat(local, KEY, [])
    assert len(recorder.calls) == 1
    moved = target(
        "OpenAI-compatible-local",
        api_base="http://192.168.1.20:11434/v1",
        location="local",
        approved_addresses=("192.168.1.99",),
    )
    with pytest.raises(GatewayError) as caught:
        ModelGateway().chat(moved, KEY, [])
    assert caught.value.code == "provider_destination_denied" and len(recorder.calls) == 1


# ---- embeddings and rerank -------------------------------------------------------------------------
def test_embedding_and_rerank_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    embedded = SimpleNamespace(
        data=[{"embedding": [0.1, 0.2]}],
        usage=SimpleNamespace(prompt_tokens=4, completion_tokens=0),
    )
    embedding = install(monkeypatch, "embedding", embedded)
    base = "https://dashscope.aliyuncs.com/compatible-mode/v1/embeddings"
    vectors, usage = ModelGateway().embed(
        target("阿里百炼", model_id="text-embedding-v4", api_base=base, model_type="Embedding"),
        KEY,
        ["ping"],
        dimensions=2,
    )
    assert vectors == [[0.1, 0.2]] and usage.input_tokens == 4
    call = embedding.calls[0]
    assert (
        call["model"] == "dashscope/text-embedding-v4"
        and call["input"] == ["ping"]
        and call["dimensions"] == 2
    )
    assert call["api_base"] == "https://dashscope.aliyuncs.com/compatible-mode/v1"
    ranked = SimpleNamespace(results=[{"index": 1, "relevance_score": 0.9}], meta={})
    rerank = install(monkeypatch, "rerank", ranked)
    result, _ = ModelGateway().rerank(
        target("阿里百炼", model_id="qwen3.7-text-rerank", api_base=base, model_type="Reranker"),
        KEY,
        "q",
        ["a", "b"],
    )
    assert result == [(1, 0.9)]
    assert (
        "api_base" not in rerank.calls[0]
        and rerank.calls[0]["model"] == "dashscope/qwen3.7-text-rerank"
    )
    install(monkeypatch, "embedding", build(lx.NotFoundError))
    with pytest.raises(GatewayError) as caught:
        ModelGateway().embed(target(), KEY, ["x"])
    assert caught.value.code == "provider_model_unsupported"


def test_agent_steps_switch_thinking_off_for_deepseek_only_and_pass_temperature(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recorder = install(monkeypatch, "completion", completion())
    ModelGateway().chat(target("DeepSeek"), KEY, [], thinking_off=True, temperature=0)
    call = recorder.calls[0]
    assert call["extra_body"] == {"thinking": {"type": "disabled"}} and call["temperature"] == 0
    assert "reasoning_effort" not in call
    ModelGateway().chat(target("OpenAI-compatible"), KEY, [], thinking_off=True)
    assert "extra_body" not in recorder.calls[1] and "temperature" not in recorder.calls[1]


def test_stream_deltas_reach_the_preview_callback(monkeypatch: pytest.MonkeyPatch) -> None:
    install(monkeypatch, "completion", FakeStream([chunk("a"), chunk("b"), chunk(usage=USAGE)]))
    seen: list[str] = []
    ModelGateway().chat(target(), KEY, [], stream=True, on_delta=seen.append)
    assert seen == ["a", "b"]


def vectors_of(texts: list[str]) -> Any:
    return SimpleNamespace(
        data=[{"embedding": [float(len(t)), 1.0]} for t in texts],
        usage=SimpleNamespace(prompt_tokens=len(texts), completion_tokens=0),
    )


def test_embeddings_are_sent_ten_at_a_time_in_order_and_usage_is_summed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[list[str]] = []

    def embedding(**kwargs: Any) -> Any:
        calls.append(kwargs["input"])
        return vectors_of(kwargs["input"])

    monkeypatch.setattr(gw.litellm, "embedding", embedding)
    texts = ["x" * n for n in range(1, 26)]
    vectors, usage = ModelGateway().embed(
        target("阿里百炼", model_id="text-embedding-v4", model_type="Embedding"),
        KEY,
        texts,
        dimensions=1024,
    )
    assert [len(c) for c in calls] == [10, 10, 5]
    assert [v[0] for v in vectors] == [float(n) for n in range(1, 26)]
    assert usage.input_tokens == 25 and usage.output_tokens == 0


def test_a_failing_chunk_fails_the_call_without_retrying_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[int] = []

    def embedding(**kwargs: Any) -> Any:
        seen.append(len(kwargs["input"]))
        if len(seen) == 2:
            raise build(lx.BadRequestError)
        return vectors_of(kwargs["input"])

    monkeypatch.setattr(gw.litellm, "embedding", embedding)
    with pytest.raises(GatewayError) as caught:
        ModelGateway().embed(target(model_type="Embedding"), KEY, ["a"] * 25)
    assert caught.value.code == "provider_request_rejected" and seen == [10, 10]


def test_dimensions_travel_in_the_body_for_openai_models_and_top_level_for_dashscope(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recorder = install(monkeypatch, "embedding", vectors_of(["a"]))
    ModelGateway().embed(target(model_type="Embedding"), KEY, ["a"], dimensions=1024)
    openai = recorder.calls[0]
    assert openai["model"] == "openai/m1" and "dimensions" not in openai
    assert openai["extra_body"] == {"dimensions": 1024}
    ModelGateway().embed(target("阿里百炼", model_type="Embedding"), KEY, ["a"], dimensions=1024)
    dashscope = recorder.calls[1]
    assert dashscope["model"] == "dashscope/m1" and dashscope["dimensions"] == 1024
    assert "extra_body" not in dashscope
    ModelGateway().embed(target(model_type="Embedding"), KEY, ["a"])
    assert "extra_body" not in recorder.calls[2] and "dimensions" not in recorder.calls[2]


def test_the_two_misuse_errors_seen_on_the_server_cannot_happen_through_the_gateway(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def strict(**kwargs: Any) -> Any:
        if kwargs["model"].startswith("openai/") and "dimensions" in kwargs:
            raise lx.UnsupportedParamsError(
                "openai does not support parameters: ['dimensions']",
                model="m",
                llm_provider="openai",
            )
        if len(kwargs["input"]) > 10:
            raise build(lx.BadRequestError)
        return vectors_of(kwargs["input"])

    monkeypatch.setattr(gw.litellm, "embedding", strict)
    gateway = ModelGateway()
    assert (
        len(gateway.embed(target(model_type="Embedding"), KEY, ["a"] * 16, dimensions=1024)[0])
        == 16
    )
    assert (
        len(
            gateway.embed(
                target("阿里百炼", model_type="Embedding"), KEY, ["a"] * 16, dimensions=1024
            )[0]
        )
        == 16
    )


def test_all_chunks_share_one_deadline(monkeypatch: pytest.MonkeyPatch) -> None:
    ticks = iter([0.0, 0.0, 31.0, 31.0])
    monkeypatch.setattr(gw, "time", SimpleNamespace(monotonic=lambda: next(ticks)))
    recorder = install(monkeypatch, "embedding", vectors_of(["a"] * 10))
    with pytest.raises(GatewayError) as caught:
        ModelGateway().embed(target(model_type="Embedding"), KEY, ["a"] * 12)
    assert caught.value.code == "provider_timeout" and len(recorder.calls) == 1
    assert recorder.calls[0]["timeout"] == 30.0


def test_ollama_style_model_ids_keep_their_colon_on_the_wire() -> None:
    for model in ("mimo-v2.6:9b", "qwen3:8b", "llama3.1:8b-instruct-q4_K_M"):
        local = target(
            "OpenAI-compatible-local",
            model_id=model,
            api_base="http://host.docker.internal:11434/v1",
        )
        assert litellm_model(local) == f"openai/{model}"


def connection_error(cause: BaseException | None, message: str = "Connection error.") -> Exception:
    error = lx.APIConnectionError(
        message="litellm.APIConnectionError: APIConnectionError: OpenAIException - " + message,
        llm_provider="openai",
        model="m",
        request=None,
    )
    error.__cause__ = cause
    return error


@pytest.mark.parametrize(
    ("cause", "unknown"),
    [
        (httpx.ConnectError("tunnel down"), False),
        (httpx.ConnectTimeout("no route"), False),
        (socket.gaierror("no such host"), False),
        (ConnectionRefusedError("refused"), False),
        (httpx.ReadError("reset while reading"), True),
        (httpx.RemoteProtocolError("closed mid-response"), True),
        (None, True),
    ],
)
def test_a_connection_error_is_a_connect_failure_and_unknown_only_when_bytes_may_have_left(
    cause: BaseException | None, unknown: bool
) -> None:
    mapped = map_error(connection_error(cause))
    assert (mapped.code, mapped.outcome_unknown) == ("provider_connect_failed", unknown)
    assert "Connection error" in mapped.detail


def test_a_connection_failure_reported_as_a_server_error_class_is_still_a_connect_failure() -> None:
    wrongly_classed = lx.InternalServerError(
        message="litellm.APIConnectionError: APIConnectionError: OpenAIException - Connection error.",
        llm_provider="openai",
        model="m",
    )
    wrongly_classed.__cause__ = httpx.ConnectError("tunnel down")
    mapped = map_error(wrongly_classed)
    assert (mapped.code, mapped.outcome_unknown) == ("provider_connect_failed", False)
    real_5xx = lx.InternalServerError(message="upstream exploded", llm_provider="openai", model="m")
    assert map_error(real_5xx).code == "provider_service_error"


def test_quiet_answers_without_thinking_in_the_targets_spelling_and_asks_for_json(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stream = FakeStream([chunk('{"route":"analyze"}'), chunk(usage=USAGE)])
    recorder = install(monkeypatch, "completion", stream)
    ModelGateway().chat(
        target(reasoning="qwen"), KEY, [], quiet=True, json_object=True, stream=True, max_tokens=600
    )
    call = recorder.calls[0]
    assert call["extra_body"] == {"enable_thinking": False}
    assert call["response_format"] == {"type": "json_object"} and call["max_tokens"] == 600
    assert "reasoning_effort" not in call
