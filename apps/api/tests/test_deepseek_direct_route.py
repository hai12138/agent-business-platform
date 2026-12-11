"""deepseek-chat/1 without the macOS DSH sandbox goes straight to the pinned HTTPS client."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import SecretStr
from test_deepseek_protocol import configured, response
from test_openai_compatible import admission

from agent_platform_api.provider_boundary import ProviderBoundaryError
from agent_platform_api.provider_execution import dsh_offline, dsh_transport, transport
from agent_platform_api.provider_execution.dsh_transport import DshExecutionTransport
from agent_platform_api.provider_execution.transport import AdmittedHTTPStransport


class FakeConnection:
    status = 200
    requests: list[dict[str, Any]] = []

    def __init__(self, *args: Any) -> None:
        self.sock = None
        self.body = b""

    def connect(self) -> None:
        self.sock = SimpleNamespace(settimeout=lambda value: None)  # type: ignore[assignment]

    def request(self, method: str, path: str, *, body: bytes, headers: dict[str, str]) -> None:
        type(self).requests.append({"method": method, "path": path, "body": json.loads(body)})

    def getresponse(self) -> Any:
        status = type(self).status
        body = response()
        body["choices"][0]["message"]["content"] = json.dumps(
            {"kind": "questions", "questions": ["q"]}
        )
        raw = json.dumps(body).encode() if status == 200 else b"{}"
        state = {"raw": raw}

        def read1(size: int) -> bytes:
            part, state["raw"] = state["raw"][:size], state["raw"][size:]
            return part

        return SimpleNamespace(
            status=status, getheader=lambda *_: "application/json", read1=read1, read=read1
        )

    def settimeout(self, value: float) -> None: ...
    def close(self) -> None: ...


@pytest.fixture
def direct(monkeypatch: pytest.MonkeyPatch) -> type[FakeConnection]:
    FakeConnection.requests, FakeConnection.status = [], 200
    monkeypatch.setattr(
        transport, "resolve_destination", lambda a, d: ("api.deepseek.com", 443, ("93.184.216.34",))
    )
    monkeypatch.setattr(transport, "PinnedHTTPSConnection", FakeConnection)
    return FakeConnection


def deepseek_admission() -> Any:
    from uuid import UUID

    from agent_platform_api.business.domain import ResourceReference
    from agent_platform_api.provider_boundary import ProviderOperatorConfiguration

    raw = configured().model_dump(mode="json")
    for key, number, version in (
        ("model", 2, "2"),
        ("policy", 3, "1"),
        ("credential_reference", 5, "1"),
    ):
        raw["evidence"][key] = ResourceReference(
            resource_id=UUID(int=number), version=version
        ).model_dump(mode="json")
    raw["allowed_context"] = "analyst-context/1"
    raw["evidence"].update(
        pool="platform_ai", task="business_modeling", egress_classification="Public"
    )
    return admission(ProviderOperatorConfiguration.model_validate(raw), model_name="deepseek-flash")


def run_direct() -> Any:
    return AdmittedHTTPStransport().run(
        deepseek_admission(),
        {"input": "fiction"},
        lambda: SecretStr("sk-test-0000"),
        lambda: False,
    )


def test_the_direct_client_sends_one_deepseek_request_and_reads_usage(
    direct: type[FakeConnection],
) -> None:
    result = run_direct()
    assert len(direct.requests) == 1 and direct.requests[0]["path"] == "/chat/completions"
    assert direct.requests[0]["body"]["model"] == "deepseek-flash"
    assert (result.input_tokens, result.output_tokens) == (20, 10)
    assert result.output == {"kind": "questions", "questions": ["q"]}


def test_a_rejected_key_is_a_provider_invalid_key_not_an_unknown(
    direct: type[FakeConnection],
) -> None:
    direct.status = 401
    with pytest.raises(ProviderBoundaryError) as caught:
        run_direct()
    assert caught.value.code == "provider_invalid_key"


def routed(
    monkeypatch: pytest.MonkeyPatch, *, sandbox: bool, profile: str | None = None
) -> list[str]:
    calls: list[str] = []
    monkeypatch.setattr(dsh_transport, "dsh_model_sandbox_available", lambda: sandbox)
    monkeypatch.setattr(
        AdmittedHTTPStransport, "run", lambda self, *a, **k: calls.append("direct") or "direct"
    )
    monkeypatch.setattr(dsh_transport, "require_standalone_dispatch", lambda: None)
    monkeypatch.setattr(
        dsh_transport._DshExecutionTransport,
        "run_claim",
        lambda self, *a, **k: calls.append("dsh") or "dsh",
    )
    config = configured()
    if profile:
        config = SimpleNamespace(protocol=config.protocol, execution_profile=profile)  # type: ignore[assignment]
    carrier = SimpleNamespace(configuration=config)
    instance = DshExecutionTransport.__new__(DshExecutionTransport)
    try:
        instance.run_claim(None, carrier, {}, lambda: SecretStr("x"), lambda: False)  # type: ignore[arg-type]
    except ProviderBoundaryError as error:
        calls.append(error.code)
    return calls


def test_without_the_macos_sandbox_deepseek_uses_the_direct_client(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert routed(monkeypatch, sandbox=False) == ["direct"]


def test_with_the_macos_sandbox_deepseek_keeps_the_dsh_route(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert routed(monkeypatch, sandbox=True) == ["dsh"]


def test_the_reasoning_max_analyst_is_never_silently_downgraded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert routed(monkeypatch, sandbox=False, profile="business-analyst-max/1") == [
        "provider_sandbox_unavailable"
    ]


def test_the_dsh_child_is_never_started_where_its_sandbox_proof_cannot_pass(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(dsh_offline.sys, "platform", "linux")
    assert dsh_offline.dsh_model_sandbox_available() is False
    instance = DshExecutionTransport.__new__(DshExecutionTransport)
    with pytest.raises(ProviderBoundaryError) as caught:
        instance._run_claim(None, None, {}, lambda: SecretStr("x"), lambda: False)  # type: ignore[arg-type]
    assert caught.value.code == "provider_sandbox_unavailable"
    monkeypatch.setattr(dsh_offline.sys, "platform", "darwin")
    assert dsh_offline.dsh_model_sandbox_available() is True
