"""Embedding transport on the model gateway; never contacts a provider."""

import json
import socket
from collections.abc import Callable
from typing import Any

import pytest
from pydantic import SecretStr
from test_content_provider_broker import material

from agent_platform_api.content_provider.domain import BrokerError
from agent_platform_api.content_provider.transport import GatewayEmbeddingTransport
from agent_platform_api.provider_execution.gateway import (
    GatewayError,
    GatewayTarget,
    GatewayUsage,
    ModelGateway,
)

BODY = json.dumps(
    {"model": "synthetic-upstream", "input": ["a", "b"], "dimensions": 3}, separators=(",", ":")
).encode()


class FakeGateway(ModelGateway):
    def __init__(
        self, error: Exception | None = None, vectors: Any = None, tokens: int = 7
    ) -> None:
        self.error, self.tokens = error, tokens
        self.vectors = vectors if vectors is not None else [[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]]
        self.calls: list[tuple[GatewayTarget, list[str], int | None]] = []

    def embed(
        self,
        target: GatewayTarget,
        api_key: SecretStr,
        inputs: list[str],
        *,
        dimensions: int | None = None,
    ) -> tuple[list[list[float]], GatewayUsage]:
        self.calls.append((target, inputs, dimensions))
        if self.error is not None:
            raise self.error
        return self.vectors, GatewayUsage(self.tokens, 0, None)


def constant(value: float) -> Callable[[], float]:
    return lambda: value


def send(gateway: FakeGateway, before_send: Callable[[], float] = lambda: 10.0) -> bytes:
    return GatewayEmbeddingTransport(gateway).send(
        material(), BODY, SecretStr("synthetic-key"), before_send=before_send
    )


@pytest.fixture(autouse=True)
def standalone(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "agent_platform_api.content_provider.transport.require_standalone_dispatch", lambda: None
    )
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("8.8.8.8", 443))])


def test_one_gateway_call_answers_with_an_openai_embeddings_body() -> None:
    gateway = FakeGateway()
    reply = json.loads(send(gateway))
    assert len(gateway.calls) == 1
    target, inputs, dimensions = gateway.calls[0]
    assert (inputs, dimensions) == (["a", "b"], 3) and target.model_type == "Embedding"
    assert target.api_base.startswith("https://") and target.approved_addresses == ("8.8.8.8",)
    assert reply["object"] == "list" and reply["model"] == "synthetic-upstream"
    assert [row["index"] for row in reply["data"]] == [0, 1]
    assert all(set(row) == {"object", "index", "embedding"} for row in reply["data"])
    assert reply["usage"] == {"prompt_tokens": 7, "total_tokens": 7}


def test_authority_is_checked_before_the_call_and_an_invalid_lifetime_has_no_call() -> None:
    seen = []

    def current() -> float:
        seen.append(1)
        return 10.0

    send(FakeGateway(), current)
    assert seen == [1]
    for remaining in (0.0, -1.0, float("inf"), float("nan")):
        gateway = FakeGateway()
        with pytest.raises(BrokerError):
            send(gateway, constant(remaining))
        assert gateway.calls == []


def test_revoked_authority_never_calls() -> None:
    def revoked() -> float:
        raise BrokerError("content_provider_denied")

    gateway = FakeGateway()
    with pytest.raises(BrokerError):
        send(gateway, revoked)
    assert gateway.calls == []


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (GatewayError("provider_destination_denied"), "content_provider_denied"),
        (GatewayError("provider_timeout", outcome_unknown=True), "content_provider_unknown"),
        (GatewayError("provider_invalid_key"), "content_provider_unknown"),
        (RuntimeError("boom"), "content_provider_unknown"),
    ],
)
def test_failures_map_to_broker_codes_without_detail(error: Exception, code: str) -> None:
    with pytest.raises(BrokerError) as caught:
        send(FakeGateway(error))
    assert str(caught.value) == code


@pytest.mark.parametrize("problem", ["count", "no_usage"])
def test_an_incomplete_gateway_answer_is_unknown(problem: str) -> None:
    gateway = (
        FakeGateway(vectors=[[0.1, 0.2, 0.3]]) if problem == "count" else FakeGateway(tokens=0)
    )
    with pytest.raises(BrokerError) as caught:
        send(gateway)
    assert str(caught.value) == "content_provider_unknown"


def test_a_key_with_unsafe_characters_never_reaches_the_gateway() -> None:
    gateway = FakeGateway()
    with pytest.raises(BrokerError):
        GatewayEmbeddingTransport(gateway).send(
            material(), BODY, SecretStr("bad key\n"), before_send=lambda: 10.0
        )
    assert gateway.calls == []


def test_a_bailian_embedding_model_reaches_the_gateway_as_an_openai_compatible_embedding() -> None:
    from types import SimpleNamespace

    from agent_platform_api.provider_execution.gateway import litellm_model

    gateway = FakeGateway()
    admission = SimpleNamespace(
        endpoint="https://dashscope.aliyuncs.com/compatible-mode/v1/embeddings",
        allowed_addresses=("8.8.8.8",),
        deadline_seconds=5,
        upstream_model="text-embedding-v4",
    )
    request = {"model": "text-embedding-v4", "input": ["a", "b"], "dimensions": 1024}
    body = json.dumps(request).encode()
    GatewayEmbeddingTransport(gateway).send(
        admission, body, SecretStr("synthetic-key"), before_send=lambda: 10.0
    )
    target, inputs, dimensions = gateway.calls[0]
    assert target.api_base == "https://dashscope.aliyuncs.com/compatible-mode/v1"
    assert (target.model_type, target.location, dimensions) == ("Embedding", "cloud", 1024)
    assert litellm_model(target) == "openai/text-embedding-v4"


def test_a_gateway_failure_is_logged_with_its_code_only(caplog: pytest.LogCaptureFixture) -> None:
    gateway = FakeGateway(GatewayError("provider_request_rejected", detail="SECRET vendor text"))
    with caplog.at_level("WARNING"), pytest.raises(BrokerError):
        send(gateway)
    assert "code=provider_request_rejected" in caplog.text
    assert "SECRET" not in caplog.text and "synthetic-key" not in caplog.text
