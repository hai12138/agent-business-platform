"""Gateway translation with the actual provider codec; no supplier requests."""

import base64
import copy
import http.client
import json
import sys
from collections.abc import Callable
from typing import Any, cast

import pytest
from test_deepseek_protocol import configured, response

from agent_platform_api.provider_boundary import ProviderBoundaryError
from agent_platform_api.provider_execution.deadline import NetworkDeadline
from agent_platform_api.provider_execution.domain import ExecutionError, ProviderAdmission
from agent_platform_api.provider_execution.litellm_transport import (
    GatewayConnection,
    GatewayExchange,
    ProcessExchange,
    _BufferedResponse,
    verify_normalized,
)
from agent_platform_api.provider_http import ProviderHttpClient


class Wire:
    def __init__(self) -> None:
        self.sock = self
        self.calls = 0
        self.payload = response()
        self.status = 200
        self.closed = False

    def connect(self) -> None:
        pass

    def settimeout(self, _value: float) -> None:
        pass

    def request(self, method: str, path: str, *, body: bytes, headers: dict[str, str]) -> None:
        assert method == "POST" and path == "/chat/completions"
        assert headers["Authorization"] == "Bearer synthetic-platform-only"
        assert json.loads(body)["stream"] is False
        self.calls += 1

    def getresponse(self) -> _BufferedResponse:
        return _BufferedResponse(self.status, "application/json", json.dumps(self.payload).encode())

    def close(self) -> None:
        self.closed = True


class Exchange:
    def __init__(self) -> None:
        self.queue: list[dict[str, Any]] = [
            {"type": "ready", "protocol": "litellm-platform-pipe/1", "version": "1.106.6"}
        ]
        self.sent: list[dict[str, Any]] = []
        self.mutate: Callable[[dict[str, Any]], None] = lambda _value: None
        self.closed = False

    def send(self, value: dict[str, Any]) -> None:
        self.sent.append(value)
        if "request" in value:
            item = {
                "type": "request",
                "method": "POST",
                "url": value["endpoint"],
                "body": value["request"],
            }
        else:
            item = {
                "type": "result",
                "upstream_requests": 1,
                "response": json.loads(base64.b64decode(value["body_base64"])),
            }
        self.mutate(item)
        self.queue.append(item)

    def receive(self) -> dict[str, Any]:
        return self.queue.pop(0)

    def close(self) -> None:
        self.closed = True


def invoke(
    wire: Wire, exchange: GatewayExchange, cancelled: Callable[[], bool] = lambda: False
) -> Any:
    from pydantic import SecretStr

    config = configured().model_copy(update={"timeout_seconds": 20})
    admission = ProviderAdmission.model_construct(configuration=config)
    deadline = NetworkDeadline(20)
    try:
        conn = GatewayConnection(
            cast(http.client.HTTPSConnection, wire), exchange, admission, deadline, cancelled
        )
        # Real connection starts without a socket, as does PinnedHTTPSConnection.
        wire.sock = None  # type: ignore[assignment]
        wire.connect = lambda: setattr(wire, "sock", wire)  # type: ignore[method-assign]
        return ProviderHttpClient(
            config,
            lambda _ref: SecretStr("synthetic-platform-only"),
            connection_factory=lambda *_args: cast(http.client.HTTPSConnection, conn),
        ).generate_with_usage(
            evidence=config.evidence,
            context_kind=config.allowed_context,
            context={"input": "synthetic"},
            cancelled=cancelled,
            network_deadline=deadline,
        )
    finally:
        deadline.close()


def test_exact_relay_uses_raw_provider_usage_and_never_shares_key() -> None:
    wire, exchange = Wire(), Exchange()
    result = invoke(wire, exchange)
    assert result.input_tokens == 20 and result.output_tokens == 10
    assert result.cost_minor_units == 1 and wire.calls == 1
    assert wire.closed and exchange.closed
    assert "synthetic-platform-only" not in json.dumps(exchange.sent)


@pytest.mark.parametrize(
    "field,value",
    [("url", "https://wrong.invalid"), ("method", "GET"), ("body", {}), ("type", "result")],
)
def test_changed_gateway_request_never_reaches_upstream(field: str, value: Any) -> None:
    wire, exchange = Wire(), Exchange()
    exchange.mutate = lambda item: item.update({field: value})
    with pytest.raises(ProviderBoundaryError):
        invoke(wire, exchange)
    assert wire.calls == 0 and wire.closed and exchange.closed


@pytest.mark.parametrize("fault", ["usage", "model", "content", "retry", "missing", "boolean"])
def test_gateway_response_cannot_rewrite_source_evidence(fault: str) -> None:
    original = response()
    normalized = copy.deepcopy(original)
    result = {"type": "result", "upstream_requests": 1, "response": normalized}
    if fault == "usage":
        normalized["usage"]["prompt_tokens"] += 1
    elif fault == "model":
        normalized["model"] = "changed"
    elif fault == "content":
        normalized["choices"][0]["message"]["content"] = "changed"
    elif fault == "retry":
        result["upstream_requests"] = 2
    elif fault == "missing":
        del original["usage"]["prompt_tokens"]
    else:
        normalized["usage"]["prompt_tokens"] = True
    with pytest.raises(ExecutionError, match="gateway_response_unproven"):
        verify_normalized(json.dumps(original).encode(), result)


def test_original_protocol_still_rejects_contradictory_cache_usage() -> None:
    wire, exchange = Wire(), Exchange()
    wire.payload["usage"]["prompt_cache_hit_tokens"] = 19
    with pytest.raises(ProviderBoundaryError):
        invoke(wire, exchange)
    assert wire.calls == 1 and wire.closed


def test_revocation_during_translation_stops_actual_send() -> None:
    wire, exchange = Wire(), Exchange()
    revoked = False

    def revoke(_item: dict[str, Any]) -> None:
        nonlocal revoked
        revoked = True

    exchange.mutate = revoke
    with pytest.raises(ProviderBoundaryError):
        invoke(wire, exchange, lambda: revoked)
    assert wire.calls == 0


@pytest.mark.parametrize("status", [401, 403, 429, 500, 502, 504])
def test_http_failure_is_not_retried_or_normalized_to_success(status: int) -> None:
    wire, exchange = Wire(), Exchange()
    wire.status = status
    with pytest.raises(ProviderBoundaryError) as caught:
        invoke(wire, exchange)
    assert caught.value.outcome_unknown and wire.calls == 1
    assert len(exchange.sent) == 1 and exchange.closed


@pytest.mark.parametrize(
    "code,expected",
    [
        ("import time; time.sleep(1)", TimeoutError),
        ("print('[]')", ExecutionError),
        ("print('x' * (3 * 1024 * 1024))", ExecutionError),
    ],
)
def test_worker_deadline_and_frame_bound_reap_the_local_process(
    code: str,
    expected: type[Exception],
) -> None:
    deadline = NetworkDeadline(0.15)
    exchange = ProcessExchange((sys.executable, "-I", "-B", "-c", code), deadline)
    try:
        with pytest.raises(expected):
            exchange.receive()
    finally:
        exchange.close()
        deadline.close()
    assert exchange.process.poll() is not None


def test_translation_timeout_retains_one_wire_attempt_without_another_request() -> None:
    wire, exchange = Wire(), Exchange()

    def timeout_result(item: dict[str, Any]) -> None:
        if item["type"] == "result":
            raise TimeoutError

    exchange.mutate = timeout_result
    with pytest.raises(ProviderBoundaryError) as caught:
        invoke(wire, exchange)
    assert caught.value.outcome_unknown and wire.calls == 1 and exchange.closed
