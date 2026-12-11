"""deepseek-chat/1 always runs in the isolated DSH child; no direct fallback."""

from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import SecretStr

from agent_platform_api.provider_boundary import ProviderBoundaryError
from agent_platform_api.provider_execution import dsh_offline, dsh_transport
from agent_platform_api.provider_execution.dsh_transport import DshExecutionTransport
from agent_platform_api.provider_execution.transport import AdmittedHTTPStransport

VALIDATION = (
    Path(dsh_offline.__file__).resolve().parents[4] / "services/dsh-gateway/model-validation"
)


@pytest.mark.parametrize(
    ("platform", "launcher", "expected"),
    [
        ("darwin", None, True),
        ("linux", "/usr/local/bin/abp-sandbox-exec", True),
        ("linux", None, False),
        ("win32", "/x", False),
    ],
)
def test_the_child_is_available_on_macos_or_with_the_linux_container_launcher(
    monkeypatch: pytest.MonkeyPatch, platform: str, launcher: str | None, expected: bool
) -> None:
    monkeypatch.setattr(dsh_offline.sys, "platform", platform)
    monkeypatch.delenv("PLATFORM_SANDBOX_EXEC", raising=False)
    if launcher:
        monkeypatch.setenv("PLATFORM_SANDBOX_EXEC", launcher)
    assert dsh_offline.dsh_model_sandbox_available() is expected


def routed(monkeypatch: pytest.MonkeyPatch, *, sandbox: bool, protocol: str) -> list[str]:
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
    carrier = SimpleNamespace(
        configuration=SimpleNamespace(
            protocol=protocol, execution_profile="business-analyst-max/1", timeout_seconds=5
        )
    )
    instance = DshExecutionTransport.__new__(DshExecutionTransport)
    try:
        instance.run_claim(None, carrier, {}, lambda: SecretStr("x"), lambda: False)  # type: ignore[arg-type]
    except ProviderBoundaryError as error:
        calls.append(error.code)
    return calls


def test_deepseek_stays_on_the_child_wherever_its_sandbox_is_provable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert routed(monkeypatch, sandbox=True, protocol="deepseek-chat/1") == ["dsh"]


def test_deepseek_without_a_provable_sandbox_fails_and_never_goes_direct(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert routed(monkeypatch, sandbox=False, protocol="deepseek-chat/1") == [
        "provider_sandbox_unavailable"
    ]


def test_openai_compatible_and_dashscope_keep_their_direct_route(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for protocol in ("openai-compatible/1", "dashscope-compatible/1"):
        assert routed(monkeypatch, sandbox=False, protocol=protocol) == ["direct"]


def test_run_claim_itself_refuses_where_the_sandbox_cannot_be_proven(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(dsh_offline, "dsh_model_sandbox_available", lambda: False)
    instance = DshExecutionTransport.__new__(DshExecutionTransport)
    with pytest.raises(ProviderBoundaryError) as caught:
        instance._run_claim(None, None, {}, lambda: SecretStr("x"), lambda: False)  # type: ignore[arg-type]
    assert caught.value.code == "provider_sandbox_unavailable"


def exchange_with_child_output(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, frames: list[str]
) -> ProviderBoundaryError:
    bundle = tmp_path / "bundle.mjs"
    bundle.write_text("// pinned")
    transport = DshExecutionTransport.__new__(DshExecutionTransport)
    transport.runner = VALIDATION / "host-runner.mjs"
    transport.bundle = bundle
    transport.bundle_sha256 = hashlib.sha256(bundle.read_bytes()).hexdigest()
    transport.index_root = tmp_path / "index"
    transport.node = transport.python = Path(sys.executable)
    transport.sent = 0
    transport.last_observation = None
    transport.cleanup_status = "not_started"
    script = "import sys\n" + "".join(f"sys.stdout.write({frame!r} + '\\n')\n" for frame in frames)
    script += "sys.stdout.flush()\nimport time\ntime.sleep(2)\n"
    real = subprocess.Popen

    def popen(command: list[str], **kwargs: Any) -> Any:
        return real([sys.executable, "-c", script], **kwargs)

    monkeypatch.setattr(dsh_offline.subprocess, "Popen", popen)
    import time as _time

    with pytest.raises(ProviderBoundaryError) as caught:
        transport._exchange(
            {"contract": "x", "execution_id": "e"},
            lambda: SecretStr("x"),
            lambda: False,
            _time.monotonic() + 10,
        )
    return caught.value


def test_a_failure_frame_before_ready_is_a_sandbox_failure_not_an_unproven_response(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    error = exchange_with_child_output(
        monkeypatch, tmp_path, ['{"type":"failure","code":"runner_failed"}']
    )
    assert error.code == "provider_sandbox_unavailable" and error.outcome_unknown is False
