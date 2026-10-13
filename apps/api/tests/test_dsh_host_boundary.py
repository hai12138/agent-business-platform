"""Host wire/credential boundaries; no network, subprocess, real Key or database."""

import base64
import hashlib
import json
import threading
import time
from contextvars import ContextVar
from pathlib import Path
from typing import Any

import pytest
from dsh_integration_support import IntegrationCase
from pydantic import SecretStr

from agent_platform_api.provider_boundary import ProviderBoundaryError
from agent_platform_api.provider_execution import dsh_transport as host


@pytest.fixture
def boundary(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    case = IntegrationCase()
    admission = case.admission()
    options = admission.configuration.deepseek
    assert options is not None
    state: dict[str, Any] = {
        "events": [],
        "status": 200,
        "mime": "text/event-stream",
        "body": b"data: [DONE]\n\n",
        "cancel": False,
        "cancel_tls": False,
        "cancel_key": False,
        "fail_read": False,
    }

    class Response:
        @property
        def status(self) -> int:
            return int(state["status"])

        def getheader(self, _name: str, _default: str) -> str:
            return str(state["mime"])

        def read1(self, size: int) -> bytes:
            state["events"].append("read")
            if state["fail_read"]:
                raise TimeoutError
            data: bytes = state["body"][:size]
            state["body"] = state["body"][size:]
            return data

    class Connection:
        def __init__(self, *args: object) -> None:
            assert args[:3] == ("api.deepseek.com", 443, "8.8.8.8")

        def connect(self) -> None:
            state["events"].append("tls")
            if state["cancel_tls"]:
                state["cancel"] = True

        def request(self, method: str, path: str, *, body: bytes, headers: dict[str, str]) -> None:
            assert method == "POST" and path == "/chat/completions"
            assert headers["Authorization"] == "Bearer fixture-host-only-canary"
            assert b"fixture-host-only-canary" not in body
            state["events"].append("send")

        def getresponse(self) -> Response:
            return Response()

        def close(self) -> None:
            state["events"].append("close")

    def destination(*_args: object) -> tuple[str, int, str]:
        state["events"].append("dns")
        return "api.deepseek.com", 443, "8.8.8.8"

    def credential() -> SecretStr:
        state["events"].append("key")
        if state["cancel_key"]:
            state["cancel"] = True
        return SecretStr("fixture-host-only-canary")

    monkeypatch.setattr(host, "resolve_destination", destination)
    monkeypatch.setattr(host, "PinnedHTTPSConnection", Connection)
    state["admission"] = admission
    state["resolve"] = credential
    state["payload"] = {
        "url": admission.configuration.endpoint,
        "method": "POST",
        "body": json.dumps(
            {
                "model": admission.model_name,
                "messages": [{"role": "user", "content": "Reply with OK."}],
                "stream": True,
                "stream_options": {"include_usage": True},
                "thinking": {"type": "disabled"},
                "max_tokens": options.max_tokens,
            }
        ),
    }
    return state


def exchange(state: dict[str, Any]) -> Any:
    return host._https_exchange(
        state["admission"],
        state["payload"],
        state["resolve"],
        lambda: bool(state["cancel"]),
        time.monotonic() + 3,
    )


def test_tls_then_credential_then_one_send_and_raw_sse(boundary: dict[str, Any]) -> None:
    result = exchange(boundary)
    assert boundary["events"] == ["dns", "tls", "key", "send", "read", "read", "close"]
    assert result == {
        "status": 200,
        "content_type": "text/event-stream",
        "body_base64": base64.b64encode(b"data: [DONE]\n\n").decode(),
    }
    assert "fixture-host-only-canary" not in json.dumps(result)


@pytest.mark.parametrize("status", [400, 401, 403, 413, 429, 500, 503])
def test_http_refusal_never_waits_for_body_or_hides_status(
    boundary: dict[str, Any],
    status: int,
) -> None:
    boundary.update(status=status, mime="text/html", fail_read=True)
    result = exchange(boundary)
    assert result["status"] == status
    assert "read" not in boundary["events"] and boundary["events"].count("send") == 1
    assert boundary["events"][-1] == "close"


@pytest.mark.parametrize(
    "flag,expected",
    [("cancel_tls", ["dns", "tls", "close"]), ("cancel_key", ["dns", "tls", "key", "close"])],
)
def test_revocation_during_tls_or_credential_never_sends(
    boundary: dict[str, Any],
    flag: str,
    expected: list[str],
) -> None:
    boundary[flag] = True
    with pytest.raises(ProviderBoundaryError, match="^provider_cancelled$") as caught:
        exchange(boundary)
    assert not caught.value.outcome_unknown and boundary["events"] == expected


@pytest.mark.parametrize("status,mime", [(302, "text/event-stream"), (200, "application/json")])
def test_redirect_and_nonstream_success_are_refused_without_followup(
    boundary: dict[str, Any],
    status: int,
    mime: str,
) -> None:
    boundary.update(status=status, mime=mime)
    with pytest.raises(ProviderBoundaryError, match="^provider_response_unproven$") as caught:
        exchange(boundary)
    assert caught.value.outcome_unknown
    assert boundary["events"].count("send") == 1 and "read" not in boundary["events"]


def test_response_timeout_and_limit_do_not_retry(boundary: dict[str, Any]) -> None:
    boundary["fail_read"] = True
    with pytest.raises(ProviderBoundaryError, match="^provider_timeout$") as caught:
        exchange(boundary)
    assert caught.value.outcome_unknown and boundary["events"].count("send") == 1
    boundary.update(fail_read=False, body=b"x" * 262145, events=[])
    with pytest.raises(ProviderBoundaryError, match="^provider_response_too_large$"):
        exchange(boundary)
    assert boundary["events"].count("send") == 1 and boundary["events"][-1] == "close"


@pytest.mark.parametrize(
    "field,value",
    [
        ("model", "another-model"),
        ("max_tokens", 999999),
        ("stream", False),
        ("thinking", {"type": "enabled"}),
        ("tools", []),
        ("response_format", {"type": "json_object"}),
    ],
)
def test_mismatched_dsh_wire_fails_before_dns_or_key(
    boundary: dict[str, Any],
    field: str,
    value: Any,
) -> None:
    wire = json.loads(boundary["payload"]["body"])
    wire[field] = value
    boundary["payload"]["body"] = json.dumps(wire)
    with pytest.raises(ProviderBoundaryError, match="^provider_configuration_invalid$"):
        exchange(boundary)
    assert boundary["events"] == []


def test_manifest_closed_owner_private_and_bundle_pin(tmp_path: Path) -> None:
    tmp_path = tmp_path.resolve()
    tmp_path.chmod(0o700)
    bundle = tmp_path / "bundle.mjs"
    bundle.write_text("synthetic artifact; never execute")
    value = {
        "node": str(tmp_path / "node"),
        "runner": str(tmp_path / "host-runner.mjs"),
        "bundle": str(bundle),
        "bundle_sha256": hashlib.sha256(bundle.read_bytes()).hexdigest(),
        "python": str(tmp_path / "python"),
        "index_root": str(tmp_path / "index"),
    }
    manifest = tmp_path / "artifact.json"
    manifest.write_text(json.dumps(value))
    manifest.chmod(0o600)
    result = host.DshArtifactConfiguration.from_manifest(manifest)
    assert result.bundle == bundle
    manifest.chmod(0o644)
    with pytest.raises(ValueError, match="^dsh_artifact_manifest$"):
        host.DshArtifactConfiguration.from_manifest(manifest)
    manifest.chmod(0o600)
    manifest.write_text(json.dumps(value | {"secret": "fixture-unused"}))
    with pytest.raises(ValueError, match="^dsh_artifact_manifest$"):
        host.DshArtifactConfiguration.from_manifest(manifest)
    manifest.write_text(json.dumps(value))
    bundle.write_text("changed")
    with pytest.raises(ValueError, match="^dsh_artifact_manifest$"):
        host.DshArtifactConfiguration.from_manifest(manifest)


def test_callback_timeout_has_one_slot_and_discards_late_credential() -> None:
    entered, release, finished = threading.Event(), threading.Event(), threading.Event()
    calls = []

    def hung() -> SecretStr:
        calls.append("one")
        entered.set()
        release.wait(2)
        finished.set()
        return SecretStr("fixture-late-not-dispatched")

    started = time.monotonic()
    try:
        with pytest.raises(ProviderBoundaryError, match="^provider_timeout$"):
            host._bounded_callback(hung, started + 0.1)
        assert entered.is_set() and time.monotonic() - started < 0.75
        with pytest.raises(ProviderBoundaryError, match="^provider_timeout$"):
            host._bounded_callback(hung, time.monotonic() + 1)
        assert calls == ["one"]
    finally:
        release.set()
        assert finished.wait(1)
    # Wait on the owned semaphore, not a sleep or a retry of the callback.
    assert host._CALLBACK_SLOT.acquire(timeout=1)
    host._CALLBACK_SLOT.release()
    assert host._bounded_callback(lambda: "fresh", time.monotonic() + 1) == "fresh"


def test_callback_copies_identity_context_and_propagates_failure() -> None:
    identity: ContextVar[str] = ContextVar("fixture_identity", default="missing")
    token = identity.set("fixture-owner")
    try:
        assert host._bounded_callback(identity.get, time.monotonic() + 1) == "fixture-owner"

        def rejected() -> bool:
            raise ValueError("synthetic_rejection")

        with pytest.raises(ValueError, match="^synthetic_rejection$"):
            host._bounded_callback(rejected, time.monotonic() + 1)
    finally:
        identity.reset(token)
