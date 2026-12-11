"""Completely offline A3 transport doubles. Every DNS/socket attempt is a test failure."""

import http.client
import json
import socket
import time
from typing import Any

import pytest
from pydantic import SecretStr
from test_provider_boundary import configuration, evidence, reference

from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.provider_boundary import (
    ProviderBoundaryError,
    ProviderOperatorConfiguration,
)
from agent_platform_api.provider_http import ProviderHttpClient


class OfflineWire:
    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self.addresses: list[tuple[str, int, int]] = []
        self.credentials: list[ResourceReference] = []
        self.status = 200
        self.media = "application/json"
        self.patch: dict[str, Any] = {}
        self.raw: bytes | None = None
        self.fail_request = False
        self.fail_close = False
        self.cancelled = False
        self.cancel_on_eof = False
        self.clock = 0.0
        self.advance_on_eof = False
        self.closed = 0
        self.duplicate_key = False
        self.timeouts: list[float] = []

    def credential(self, ref: ResourceReference) -> SecretStr:
        self.credentials.append(ref)
        return SecretStr("offline-synthetic-only")

    def connect(self, host: str, port: int, *, timeout: int) -> "OfflineConnection":
        self.addresses.append((host, port, timeout))
        return OfflineConnection(self)


class OfflineConnection:
    def __init__(self, wire: OfflineWire) -> None:
        self.wire = wire
        self.sock = self

    def settimeout(self, timeout: float) -> None:
        self.wire.timeouts.append(timeout)

    def request(self, method: str, path: str, *, body: bytes, headers: dict[str, str]) -> None:
        self.wire.requests.append(
            {
                "method": method,
                "path": path,
                "body": json.loads(body),
                "headers": headers,
            }
        )
        if self.wire.fail_request:
            raise TimeoutError("must-not-leak-provider-secret")

    def getresponse(self) -> "OfflineResponse":
        request = self.wire.requests[-1]["body"]
        payload = {
            "request_id": request["request_id"],
            "input_hash": request["input_hash"],
            "evidence_hash": request["evidence_hash"],
            "currency": "USD",
            "cost_minor_units": 1,
            "output": {"matching_publication_ids": [], "clarification": None},
        } | self.wire.patch
        raw = json.dumps(payload).encode()
        if self.wire.duplicate_key:
            raw = raw[:-1] + b',"currency":"USD"}'
        return OfflineResponse(self.wire, self.wire.raw if self.wire.raw is not None else raw)

    def close(self) -> None:
        self.wire.closed += 1
        if self.wire.fail_close:
            raise RuntimeError("must-not-leak-close-secret")


class OfflineResponse:
    def __init__(self, wire: OfflineWire, body: bytes) -> None:
        self.wire, self.body = wire, body
        self.status = wire.status

    def getheader(self, _name: str, _default: str = "") -> str:
        return self.wire.media

    def read1(self, size: int) -> bytes:
        part, self.body = self.body[: min(size, 31)], self.body[min(size, 31) :]
        if not part:
            self.wire.cancelled = self.wire.cancel_on_eof
            if self.wire.advance_on_eof:
                self.wire.clock = 1000.0
        return part


@pytest.fixture
def wire(monkeypatch: pytest.MonkeyPatch) -> OfflineWire:
    def forbidden(*_args: Any, **_kwargs: Any) -> Any:
        pytest.fail("No DNS or socket is authorized in these offline tests")

    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    value = OfflineWire()
    monkeypatch.setattr(http.client, "HTTPSConnection", value.connect)
    monkeypatch.setattr(time, "monotonic", lambda: value.clock)
    return value


def configured() -> ProviderOperatorConfiguration:
    return configuration().model_copy(update={"max_output_bytes": 4096})


def invoke(wire: OfflineWire, config: ProviderOperatorConfiguration | None = None) -> Any:
    selected = configured() if config is None else config
    return ProviderHttpClient(selected, wire.credential).generate(
        evidence=selected.evidence,
        context_kind=selected.allowed_context,
        context={"text": "synthetic only"},
        cancelled=lambda: wire.cancelled,
    )


def test_explicit_configuration_sends_one_bounded_correlated_request(wire: OfflineWire) -> None:
    assert invoke(wire) == {"matching_publication_ids": [], "clarification": None}
    assert wire.addresses == [("provider.invalid", 443, 2)]
    assert wire.credentials == [evidence().credential_reference]
    assert len(wire.requests) == wire.closed == 1
    request = wire.requests[0]
    assert request["method"] == "POST" and request["path"] == "/structured"
    assert request["body"]["evidence"]["evidence_kind"] == "real_provider"
    assert request["body"]["max_cost_minor_units"] == 1
    assert request["body"]["budget_reference"] == reference(7).model_dump(mode="json")
    assert "offline-synthetic-only" not in json.dumps(request["body"])
    assert request["headers"]["Authorization"] == "Bearer offline-synthetic-only"
    assert wire.timeouts and max(wire.timeouts) <= 2


def test_missing_configuration_never_resolves_credentials_or_connects(wire: OfflineWire) -> None:
    with pytest.raises(ProviderBoundaryError, match="provider_configuration_unavailable"):
        ProviderHttpClient(None, wire.credential).generate(
            evidence=evidence(), context_kind="agent-context/1", context={}
        )
    assert not wire.credentials and not wire.addresses


@pytest.mark.parametrize("change", ["identity", "context", "size", "cancel"])
def test_admission_faults_happen_before_any_credential_or_transport(
    wire: OfflineWire,
    change: str,
) -> None:
    chosen = (
        evidence().model_copy(update={"policy": reference(99)})
        if change == "identity"
        else evidence()
    )
    wire.cancelled = change == "cancel"
    with pytest.raises(ProviderBoundaryError) as error:
        ProviderHttpClient(configured(), wire.credential).generate(
            evidence=chosen,
            context_kind="analyst-context/1" if change == "context" else "agent-context/1",
            context="x" * 101 if change == "size" else {},
            cancelled=lambda: wire.cancelled,
        )
    assert error.value.outcome_unknown is False
    assert not wire.credentials and not wire.addresses


@pytest.mark.parametrize(
    "patch",
    [
        {"request_id": str(reference(100).resource_id)},
        {"input_hash": "0" * 64},
        {"evidence_hash": "0" * 64},
        {"currency": "EUR"},
        {"cost_minor_units": 2},
        {"cost_minor_units": -1},
        {"cost_minor_units": True},
        {"unexpected": "secret"},
        {"output": {"execute_business": True}},
        {"output": {"matching_publication_ids": ["bad"]}},
    ],
)
def test_uncorrelated_malformed_or_over_budget_result_is_unknown_not_retried(
    wire: OfflineWire,
    patch: dict[str, Any],
) -> None:
    wire.patch = patch
    with pytest.raises(ProviderBoundaryError) as error:
        invoke(wire)
    assert error.value.outcome_unknown is True
    assert len(wire.requests) == wire.closed == 1
    assert "secret" not in str(error.value)


@pytest.mark.parametrize(
    "status,media", [(301, "application/json"), (429, "application/json"), (200, "text/html")]
)
def test_no_redirect_retry_or_non_json_body(wire: OfflineWire, status: int, media: str) -> None:
    wire.status, wire.media = status, media
    with pytest.raises(ProviderBoundaryError) as error:
        invoke(wire)
    assert error.value.outcome_unknown and len(wire.requests) == 1 and wire.closed == 1


@pytest.mark.parametrize("body", [b"secret-not-json", b"{}", b"x" * 4097])
def test_invalid_or_oversize_body_is_bounded_and_redacted(wire: OfflineWire, body: bytes) -> None:
    wire.raw = body
    with pytest.raises(ProviderBoundaryError) as error:
        invoke(wire)
    assert error.value.outcome_unknown and wire.closed == 1
    assert "secret" not in str(error.value)


def test_timeout_retains_unknown_without_automatic_billed_replay(wire: OfflineWire) -> None:
    wire.fail_request = True
    with pytest.raises(ProviderBoundaryError) as error:
        invoke(wire)
    assert error.value.outcome_unknown and len(wire.requests) == 1 and wire.closed == 1
    assert "secret" not in str(error.value) and error.value.__suppress_context__


@pytest.mark.parametrize("fault", ["cancel", "deadline"])
def test_late_cancellation_or_elapsed_deadline_cannot_be_reported_success(
    wire: OfflineWire,
    fault: str,
) -> None:
    wire.cancel_on_eof = fault == "cancel"
    wire.advance_on_eof = fault == "deadline"
    with pytest.raises(ProviderBoundaryError) as error:
        invoke(wire)
    assert error.value.outcome_unknown and wire.closed == 1


def test_cleanup_fault_never_leaks_or_masks_correlated_result(wire: OfflineWire) -> None:
    wire.fail_close = True
    assert invoke(wire) == {"matching_publication_ids": [], "clarification": None}


def test_credential_resolver_fault_is_redacted_before_connect(wire: OfflineWire) -> None:
    def denied(_reference: ResourceReference) -> SecretStr:
        raise ProviderBoundaryError("must-not-leak-credential-secret")

    with pytest.raises(ProviderBoundaryError) as error:
        ProviderHttpClient(configured(), denied).generate(
            evidence=evidence(), context_kind="agent-context/1", context={}
        )
    assert "secret" not in str(error.value) and not error.value.outcome_unknown
    assert not wire.addresses


def test_analyst_output_uses_its_own_closed_response_contract(wire: OfflineWire) -> None:
    raw = configured().model_dump()
    raw["evidence"].update(pool="platform_ai", task="business_modeling")
    raw["allowed_context"] = "analyst-context/1"
    analyst = ProviderOperatorConfiguration.model_validate(raw)
    wire.patch = {"output": {"kind": "questions", "questions": ["Synthetic question?"]}}
    assert invoke(wire, analyst) == wire.patch["output"]
    wire.patch = {"output": {"kind": "create_global_role", "name": "forbidden"}}
    with pytest.raises(ProviderBoundaryError) as error:
        invoke(wire, analyst)
    assert error.value.outcome_unknown


def test_duplicate_json_fields_are_not_accepted(wire: OfflineWire) -> None:
    wire.duplicate_key = True
    with pytest.raises(ProviderBoundaryError) as error:
        invoke(wire)
    assert error.value.outcome_unknown and len(wire.requests) == wire.closed == 1


def test_nonfinite_input_is_rejected_before_credentials_without_diagnostic_leak(
    wire: OfflineWire,
) -> None:
    with pytest.raises(ProviderBoundaryError, match="provider_input_invalid") as error:
        ProviderHttpClient(configured(), wire.credential).generate(
            evidence=evidence(), context_kind="agent-context/1", context={"value": float("nan")}
        )
    assert not error.value.outcome_unknown and not wire.credentials and not wire.addresses


@pytest.mark.parametrize("secret", ["", "bad\r\nheader", "x" * 8193, "合成", "bad\x7f"])
def test_invalid_synthetic_credential_is_refused_before_http(
    wire: OfflineWire, secret: str
) -> None:
    with pytest.raises(ProviderBoundaryError, match="provider_credential_unavailable") as error:
        ProviderHttpClient(configured(), lambda _ref: SecretStr(secret)).generate(
            evidence=evidence(), context_kind="agent-context/1", context={}
        )
    assert not error.value.outcome_unknown and not wire.addresses and not wire.requests


@pytest.mark.parametrize("code", ["provider_connect_failed", "provider_destination_denied"])
def test_an_unsent_connect_failure_keeps_its_specific_code(wire: OfflineWire, code: str) -> None:
    from agent_platform_api.provider_boundary import ProviderBoundaryError
    from agent_platform_api.provider_execution.domain import ExecutionError

    def refuse(host: str, port: int, timeout: int) -> Any:
        raise ExecutionError(code)

    selected = configured()
    client = ProviderHttpClient(selected, wire.credential, connection_factory=refuse)
    with pytest.raises(ProviderBoundaryError) as caught:
        client.generate(
            evidence=selected.evidence,
            context_kind=selected.allowed_context,
            context={"text": "synthetic only"},
            cancelled=lambda: False,
        )
    assert caught.value.code == code and caught.value.outcome_unknown is False
    assert wire.requests == []
