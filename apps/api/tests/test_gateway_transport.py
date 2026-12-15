# ruff: noqa: E501
"""GatewayTransport: connection tests per type, the analyst (all providers), internal workloads."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import SecretStr
from test_deepseek_protocol import configured as deepseek_configuration
from test_openai_compatible import admission, configuration, options

from agent_platform_api.provider_boundary import (
    ANALYST_EXECUTION_PROFILE,
    ProviderBoundaryError,
    ProviderOperatorConfiguration,
)
from agent_platform_api.provider_execution.gateway import (
    ChatResult,
    GatewayError,
    GatewayUsage,
    ModelGateway,
)
from agent_platform_api.provider_execution.gateway_transport import (
    GatewayTransport,
    target_of,
)

USAGE = GatewayUsage(100, 900, 700)
QUESTIONS = json.dumps({"kind": "questions", "questions": ["q"]})


def CLAIM(source: str) -> Any:  # noqa: N802
    return SimpleNamespace(source=source)


KEY = SecretStr("sk-synthetic-0123456789")


class FakeGateway(ModelGateway):
    def __init__(self, content: str = QUESTIONS, finish: str = "stop", vectors: Any = None) -> None:
        self.content, self.finish = content, finish
        self.calls: list[tuple[Any, ...]] = []
        self.vectors = vectors if vectors is not None else [[0.1, 0.2, 0.3]]

    def chat(self, target: Any, key: Any, messages: Any, **kwargs: Any) -> ChatResult:  # type: ignore[override]
        self.calls.append(("chat", target, messages, kwargs))
        return ChatResult(self.content, [], self.finish, USAGE, {})

    def embed(self, target: Any, key: Any, inputs: Any, **kwargs: Any) -> Any:  # type: ignore[override]
        self.calls.append(("embed", target, inputs, kwargs))
        return self.vectors, GatewayUsage(4, 0, None)

    def rerank(self, target: Any, key: Any, query: Any, documents: Any) -> Any:
        self.calls.append(("rerank", target, query, documents))
        return [(1, 0.9)], GatewayUsage(0, 0, None)


def chat_admission(**changes: Any) -> Any:
    raw = options("Chat", reasoning="qwen").model_dump(mode="json")
    config = configuration(
        "Chat",
        openai_compatible=raw,
        execution_profile=ANALYST_EXECUTION_PROFILE,
        timeout_seconds=600,
        max_input_bytes=131072,
        max_output_bytes=262144,
    )
    return admission(config, **changes)


def run(gateway: FakeGateway, source: str, adm: Any, context: Any = None) -> Any:
    transport = GatewayTransport(gateway)
    return transport.run_claim(
        CLAIM(source), adm, context or {"input": "x"}, lambda: KEY, lambda: False
    )


def deepseek_analyst_admission() -> Any:
    raw = deepseek_configuration().model_dump()
    raw.update(
        execution_profile=ANALYST_EXECUTION_PROFILE,
        allowed_context="analyst-context/1",
        timeout_seconds=600,
        max_input_bytes=131072,
        max_output_bytes=262144,
    )
    raw["evidence"] = chat_admission().configuration.evidence.model_dump(mode="json")
    config = ProviderOperatorConfiguration.model_validate(raw)
    return admission(config, provider_name="DeepSeek", model_name="deepseek-flash")


def probe_admission(model_type: str) -> Any:
    return admission(configuration(model_type))


def test_the_target_comes_from_the_admission() -> None:
    target = target_of(chat_admission(provider_name="OpenAI-compatible"))
    assert (target.provider, target.model_id, target.model_type, target.reasoning) == (
        "OpenAI-compatible",
        "synthetic-model",
        "Chat",
        "qwen",
    )
    assert target.api_base == "https://api.example.com/v1" and target.location == "cloud"
    assert target.timeout_seconds == 600 and target.approved_addresses == ("93.184.216.34",)
    chosen = target_of(deepseek_analyst_admission())
    assert (chosen.model_id, chosen.api_base) == ("deepseek-flash", "https://api.deepseek.com")


def test_chat_probe_is_a_minimal_ping_without_reasoning_or_the_analyst_prompt() -> None:
    gateway = FakeGateway()
    result = run(gateway, "connection_test", probe_admission("Chat"))
    kind, _, messages, kwargs = gateway.calls[0]
    assert (
        kind == "chat"
        and messages == [{"role": "user", "content": "ping"}]
        and kwargs["max_tokens"] == 1
    )
    assert (
        not kwargs.get("max_reasoning")
        and not kwargs.get("stream")
        and not kwargs.get("json_object")
    )
    assert result.output == "ok" and result.content_kind == "connection_probe"
    assert (result.input_tokens, result.output_tokens) == (100, 900)
    assert result.cost_minor_units == (100 * 1000 + 900 * 2000 + 999999) // 1000000


def test_embedding_and_rerank_probes() -> None:
    gateway = FakeGateway()
    embedded = run(gateway, "connection_test", probe_admission("Embedding"))
    assert (
        gateway.calls[0][0] == "embed"
        and gateway.calls[0][2] == ["ping"]
        and embedded.input_tokens == 4
    )
    assert embedded.measured_dimensions == 3
    ranked = run(gateway, "connection_test", probe_admission("Reranker"))
    assert ranked.measured_dimensions is None
    assert gateway.calls[1][0] == "rerank" and gateway.calls[1][2:] == ("ping", ["ping", "pong"])
    assert ranked.content_kind == "connection_probe"
    with pytest.raises(GatewayError) as empty:
        run(FakeGateway(vectors=[[]]), "connection_test", probe_admission("Embedding"))
    assert empty.value.code == "provider_response_unproven"


def test_the_analyst_is_streamed_with_the_highest_reasoning_for_any_provider() -> None:
    prompts = []
    for adm in (chat_admission(), deepseek_analyst_admission()):
        gateway = FakeGateway()
        result = run(gateway, "analyst_job", adm)
        _, _, messages, kwargs = gateway.calls[0]
        assert kwargs["max_reasoning"] is True and kwargs["stream"] is True
        assert not kwargs.get("json_object")
        assert "without Markdown fences" in messages[0]["content"]
        assert json.loads(messages[1]["content"]) == {"input": "x"}
        assert result.content_kind == "analyst" and result.output["kind"] == "questions"
        prompts.append(messages)
    assert prompts[0] == prompts[1]


@pytest.mark.parametrize(
    ("content", "finish", "kind", "code"),
    [
        (QUESTIONS, "stop", "questions", None),
        ("```json\n" + QUESTIONS + "\n```", "stop", "questions", None),
        ('{"kind":"interview","interview":{"statement":"s","operations":[{"op":"nope"}]}}', "stop", "content_rejected", "schema"),
        ("here is my answer, not JSON", "stop", "content_rejected", "invalid_json"),
        ('{"kind": "quest', "length", "content_rejected", "truncated"),
    ],
)  # fmt: skip
def test_analyst_outcomes_match_the_isolated_child(
    content: str, finish: str, kind: str, code: str | None
) -> None:
    result = run(FakeGateway(content, finish), "analyst_job", chat_admission())
    assert result.output["kind"] == kind and result.output.get("code") == code
    assert (result.input_tokens, result.output_tokens) == (100, 900)
    if code == "schema":
        assert 1 <= len(result.output["problems"]) <= 20 and "nope" not in json.dumps(result.output)


def test_internal_workloads_use_json_mode_without_streaming_or_reasoning() -> None:
    adm = admission(configuration("Chat", allowed_context="analyst-context/1"))
    gateway = FakeGateway()
    result = run(gateway, "agent_intent", adm)
    _, _, _, kwargs = gateway.calls[0]
    assert (
        kwargs["json_object"] is True
        and not kwargs.get("stream")
        and not kwargs.get("max_reasoning")
    )
    assert kwargs["max_tokens"] == 512 and result.output["kind"] == "questions"
    with pytest.raises(GatewayError) as bad:
        run(FakeGateway('{"kind": "nope"}'), "agent_intent", adm)
    assert (bad.value.code, bad.value.outcome_unknown) == ("provider_output_schema_invalid", True)
    with pytest.raises(GatewayError) as garbage:
        run(FakeGateway("not json"), "agent_intent", adm)
    assert garbage.value.code == "provider_response_unproven"


def test_guards_before_any_call() -> None:
    gateway = FakeGateway()
    transport = GatewayTransport(gateway)
    with pytest.raises(ProviderBoundaryError) as cancelled:
        transport.run_claim(CLAIM("analyst_job"), chat_admission(), {}, lambda: KEY, lambda: True)
    assert cancelled.value.code == "provider_cancelled" and gateway.calls == []
    with pytest.raises(ProviderBoundaryError) as bad_key:
        transport.run_claim(
            CLAIM("analyst_job"), chat_admission(), {}, lambda: SecretStr("bad key"), lambda: False
        )
    assert bad_key.value.code == "provider_credential_unavailable" and gateway.calls == []
    with pytest.raises(ProviderBoundaryError) as wrong:
        run(gateway, "agent_intent", probe_admission("Embedding"))
    assert wrong.value.code == "provider_protocol_unqualified"


def test_bailian_embedding_and_rerank_probe_through_openai_options_with_the_dashscope_model() -> (
    None
):
    endpoint = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    gateway = FakeGateway()
    for model_type, method in (("Embedding", "embed"), ("Reranker", "rerank")):
        adm = admission(
            configuration(
                model_type,
                endpoint=endpoint,
                openai_compatible=options(model_type).model_dump(mode="json"),
            ),
            provider_name="阿里百炼",
        )
        run(gateway, "connection_test", adm)
        kind, target = gateway.calls[-1][0], gateway.calls[-1][1]
        assert kind == method and target.model_type == model_type and target.provider == "阿里百炼"
        assert target.api_base == endpoint
    from agent_platform_api.provider_execution.gateway import litellm_model

    assert litellm_model(target) == "dashscope/synthetic-model"


def test_a_declared_dimension_is_checked_and_a_mismatch_is_a_definite_failure() -> None:
    raw = options("Embedding", dimensions=8).model_dump(mode="json")
    adm = admission(configuration("Embedding", openai_compatible=raw))
    with pytest.raises(GatewayError) as mismatch:
        run(FakeGateway(vectors=[[0.1, 0.2, 0.3]]), "connection_test", adm)
    assert (
        mismatch.value.code == "provider_dimension_mismatch" and not mismatch.value.outcome_unknown
    )
    run(FakeGateway(vectors=[[0.0] * 8]), "connection_test", adm)


def test_dimensions_belong_to_embedding_options_only() -> None:
    with pytest.raises(ValueError):
        options("Chat", dimensions=8)


def test_a_dashscope_admission_whose_type_cannot_be_derived_is_never_called_as_chat() -> None:
    from agent_platform_api.provider_boundary import DashScopeEmbeddingOptions

    price = options("Embedding")
    embedding = DashScopeEmbeddingOptions(
        input_minor_units_per_million=1,
        price_reference=price.price_reference,
        price_valid_until=price.price_valid_until,
    )
    root = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    underivable = SimpleNamespace(
        configuration=SimpleNamespace(
            deepseek=None, openai_compatible=None, embedding=embedding, endpoint=root,
            timeout_seconds=30,
        ),
        model_name="m", provider_name="阿里百炼", allowed_addresses=(),
    )  # fmt: skip
    with pytest.raises(ProviderBoundaryError):
        target_of(underivable)
    for path, expected in (
        ("/embeddings", "Embedding"),
        ("/reranks", "Reranker"),
    ):
        adm = admission(
            configuration(
                "Embedding",
                endpoint=root + path,
                protocol="dashscope-compatible/1",
                allowed_context="embedding-probe/1",
                embedding=embedding,
                openai_compatible=None,
            ),
            provider_name="阿里百炼",
        )
        assert target_of(adm).model_type == expected
