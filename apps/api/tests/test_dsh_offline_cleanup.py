"""Pure process-lifecycle tests: no subprocess, signal, credential, network or DB."""

import hashlib
import json
import os
import selectors
import signal
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace
from typing import cast
from uuid import uuid4

import pytest
from dsh_integration_support import CountingTransport, IntegrationCase
from pydantic import SecretStr

from agent_platform_api.provider_boundary import ProviderBoundaryError
from agent_platform_api.provider_execution import dsh_offline
from agent_platform_api.provider_execution.observer import ProviderStage, ProviderStageEvent


class Process:
    pid = 12345

    def __init__(self, results: list[int | None]) -> None:
        self.results = iter(results)
        self.returncode: int | None = None
        self.waits: list[float] = []

    def wait(self, timeout: float) -> int:
        self.waits.append(timeout)
        result = next(self.results)
        if result is None:
            raise subprocess.TimeoutExpired("synthetic", timeout)
        self.returncode = result
        return result

    def poll(self) -> int | None:
        return self.returncode


def test_normal_terminal_waits_within_original_deadline_without_signalling(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    process = Process([0])
    monkeypatch.setattr(time, "monotonic", lambda: 9.75)

    def forbidden(*_args: object) -> None:
        raise AssertionError("normal_exit_must_not_signal")

    monkeypatch.setattr(os, "killpg", forbidden)
    result = dsh_offline._finish_process(
        cast(subprocess.Popen[bytes], process), terminal_received=True, deadline=10.0
    )
    assert result == "natural_exit" and process.waits == [0.25]


def test_signal_denial_is_retained_without_fallback_or_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    process = Process([None])
    monkeypatch.setattr(time, "monotonic", lambda: 10.0)
    attempts = []

    def denied(pid: int, signal: int) -> None:
        attempts.append((pid, signal))
        raise PermissionError("synthetic OS rejection")

    monkeypatch.setattr(os, "killpg", denied)
    result = dsh_offline._finish_process(
        cast(subprocess.Popen[bytes], process), terminal_received=True, deadline=10.0
    )
    assert result == "signal_denied"
    assert process.waits == [0.0]
    assert attempts == [(process.pid, signal.SIGKILL)]


def test_nonterminal_process_must_have_observed_exit_after_termination(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    process = Process([None])
    monkeypatch.setattr(time, "monotonic", lambda: 10.0)
    attempts = []
    monkeypatch.setattr(os, "killpg", lambda *args: attempts.append(args))
    result = dsh_offline._finish_process(
        cast(subprocess.Popen[bytes], process), terminal_received=False, deadline=10.0
    )
    assert result == "cleanup_unproven" and process.waits == [0.0]
    assert attempts == [(process.pid, signal.SIGKILL)]


@pytest.mark.parametrize("status", [1, -9])
def test_nonzero_exit_cannot_confirm_a_delivered_terminal(
    monkeypatch: pytest.MonkeyPatch, status: int
) -> None:
    process = Process([status])
    monkeypatch.setattr(time, "monotonic", lambda: 9.5)
    result = dsh_offline._finish_process(
        cast(subprocess.Popen[bytes], process), terminal_received=True, deadline=10.0
    )
    assert result == "cleanup_unproven" and process.waits == [0.5]


class Pipe:
    def __init__(self, descriptor: int) -> None:
        self.descriptor = descriptor

    def fileno(self) -> int:
        return self.descriptor

    def close(self) -> None:
        pass


class FakeSelector:
    def __init__(self) -> None:
        self.items: dict[int, SimpleNamespace] = {}

    def register(self, pipe: Pipe, _mask: int) -> None:
        self.items[pipe.fileno()] = SimpleNamespace(fileobj=pipe)

    def unregister(self, pipe: Pipe) -> None:
        del self.items[pipe.fileno()]

    def get_map(self) -> dict[int, SimpleNamespace]:
        return self.items

    def select(self, _timeout: float) -> list[tuple[SimpleNamespace, int]]:
        # Deliver queued host writes before the scripted EOF on the read pipe.
        return [(self.items[descriptor], 0) for descriptor in sorted(self.items)]

    def close(self) -> None:
        pass


@pytest.mark.parametrize("released", [False, True])
def test_lost_stdio_after_credential_is_unknown_even_without_dispatch_notice(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, released: bool
) -> None:
    # Exercise the real exchange loop over fake pipes, including credential handoff.
    # No interpreter or subprocess is started and no OS signal is sent.
    profile = tmp_path / "deny-network.sb"
    profile.write_text("(version 1)\n(allow default)\n(deny network*)\n")
    bundle = tmp_path / "bundle.mjs"
    bundle.write_bytes(b"synthetic bundle bytes; never executed")
    pin = hashlib.sha256(bundle.read_bytes()).hexdigest()
    adapter = dsh_offline.DshOfflineExecutionTransport(
        node=tmp_path / "node",
        runner=tmp_path / "runner.mjs",
        bundle=bundle,
        bundle_sha256=pin,
        python=tmp_path / "python",
        index_root=tmp_path / "index",
        fixture={},
        allowed_credential="synthetic-stdio-only",
    )
    child = SimpleNamespace(
        pid=12345,
        stdin=Pipe(100),
        stdout=Pipe(101),
        poll=lambda: 0,
    )
    messages = [{"type": "ready", "sandbox": True, "bundle_sha256": pin}]
    if released:
        messages.append({"type": "callback", "id": 1, "operation": "credential"})
    chunks = iter([("\n".join(json.dumps(row) for row in messages) + "\n").encode(), b""])
    monkeypatch.setattr(subprocess, "Popen", lambda *_args, **_kwargs: child)
    monkeypatch.setattr(selectors, "DefaultSelector", FakeSelector)
    monkeypatch.setattr(os, "set_blocking", lambda *_args: None)
    monkeypatch.setattr(os, "read", lambda *_args: next(chunks))
    writes: list[bytes] = []

    def write(_fd: int, value: bytearray) -> int:
        writes.append(bytes(value))
        return len(value)

    monkeypatch.setattr(os, "write", write)
    with pytest.raises(ProviderBoundaryError, match="^provider_response_unproven$") as caught:
        adapter._exchange(
            {"execution_id": "00000000-0000-4000-8000-000000000001"},
            lambda: SecretStr("synthetic-stdio-only"),
            lambda: False,
            time.monotonic() + 5,
        )
    assert caught.value.outcome_unknown is released
    assert adapter.sent == 0 and adapter.cleanup_status == "natural_exit"
    assert any(b'"type":"reply"' in item for item in writes) is released


@pytest.mark.parametrize("cleanup", ["signal_denied", "cleanup_unproven"])
@pytest.mark.parametrize("origin", ["deadline_before_send", "deadline_after_send", "refusal"])
def test_cleanup_failure_preserves_timeout_and_still_blocks_result(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, cleanup: str, origin: str
) -> None:
    adapter, process, signals = _cleanup_exchange(monkeypatch, tmp_path, cleanup, origin)
    with pytest.raises(ProviderBoundaryError, match="^provider_timeout$") as caught:
        adapter._exchange(
            {"execution_id": "00000000-0000-4000-8000-000000000002"},
            lambda: SecretStr("synthetic-cleanup-only"),
            lambda: False,
            10.0,
        )
    assert caught.value.outcome_unknown is True
    assert adapter.cleanup_status == cleanup
    assert adapter.sent == (0 if origin == "deadline_before_send" else 1)
    assert signals == [(process.pid, signal.SIGKILL)]
    assert adapter.last_observation is None


@pytest.mark.parametrize("cleanup", ["signal_denied", "cleanup_unproven"])
def test_cleanup_failure_cannot_return_a_terminal_result(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, cleanup: str
) -> None:
    adapter, process, signals = _cleanup_exchange(monkeypatch, tmp_path, cleanup, "result")
    with pytest.raises(
        ProviderBoundaryError, match="^provider_offline_cleanup_unproven$"
    ) as caught:
        adapter._exchange(
            {"execution_id": "00000000-0000-4000-8000-000000000002"},
            lambda: SecretStr("synthetic-cleanup-only"),
            lambda: False,
            10.0,
        )
    assert caught.value.outcome_unknown is True
    assert adapter.sent == 1 and adapter.cleanup_status == cleanup
    assert signals == [(process.pid, signal.SIGKILL)]
    assert adapter.last_observation == {"dispatch_count": 1, "cleanup_status": cleanup}


class ExchangeProcess(Process):
    def __init__(self) -> None:
        super().__init__([None, None])
        self.stdin, self.stdout = Pipe(100), Pipe(101)


class Capture:
    def __init__(self) -> None:
        self.events: list[ProviderStageEvent] = []

    def observe(self, event: ProviderStageEvent) -> None:
        self.events.append(event)


@pytest.mark.parametrize("cleanup", ["signal_denied", "cleanup_unproven"])
def test_timeout_cleanup_records_unknown_with_timeout_without_retry(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, cleanup: str
) -> None:
    # Real credential authority and provider ledger service; only persistence and IPC are synthetic.
    adapter, process, signals = _cleanup_exchange(
        monkeypatch, tmp_path, cleanup, "deadline_after_send"
    )
    case, transport, sink = IntegrationCase(), CountingTransport(adapter), Capture()
    accepted, command, execution = case.accept_probe(transport)
    execution._observer = sink
    result = case.credentials.run_once(accepted.id, uuid4())
    assert result.status == "unknown" and result.attempt_count == 1
    receipt = case.ledger.completion(accepted.id)
    assert receipt is not None
    assert receipt.status == "unknown" and receipt.diagnostic_code == "timeout"
    assert (
        receipt.cost_minor_units,
        receipt.input_tokens,
        receipt.output_tokens,
        receipt.output_hash,
        receipt.evidence_kind,
    ) == (None, None, None, None, None)
    assert transport.last_error == "provider_timeout"
    assert adapter.cleanup_status == cleanup
    assert signals == [(process.pid, signal.SIGKILL)]
    assert [event.stage for event in sink.events] == [
        ProviderStage.DISPATCH_ENTERED,
        ProviderStage.DISPATCH_FAILED,
        ProviderStage.RECEIPT_COMMITTED,
    ]
    assert all(
        set(event.projection())
        == {"claim_id", "admission_id", "trace_id", "stage", "failure_class", "elapsed_ms"}
        for event in sink.events
    )
    assert case.credentials.accept_test(case.registry_id, command, case.actor, uuid4()) == result
    assert case.credentials.run_once(accepted.id, uuid4()) == result
    assert transport.calls == adapter.sent == len(case.state.data["claims"]) == 1
    assert len(case.state.data["completions"]) == 1 and len(sink.events) == 3


def _cleanup_exchange(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, cleanup: str, origin: str
) -> tuple[dsh_offline.DshOfflineExecutionTransport, ExchangeProcess, list[tuple[int, int]]]:
    """Real exchange/cleanup control flow with synthetic time, pipes and signal refusal."""
    (tmp_path / "deny-network.sb").write_text("(version 1)\n(allow default)\n(deny network*)\n")
    bundle = tmp_path / "bundle.mjs"
    bundle.write_bytes(b"synthetic bundle bytes; never executed")
    pin = hashlib.sha256(bundle.read_bytes()).hexdigest()
    adapter = dsh_offline.DshOfflineExecutionTransport(
        node=tmp_path / "node",
        runner=tmp_path / "runner.mjs",
        bundle=bundle,
        bundle_sha256=pin,
        python=tmp_path / "python",
        index_root=tmp_path / "index",
        fixture={},
        allowed_credential="synthetic-cleanup-only",
    )
    child = ExchangeProcess()
    signals: list[tuple[int, int]] = []
    now = [9.0]
    messages: list[dict[str, object]] = [{"type": "ready", "sandbox": True, "bundle_sha256": pin}]
    if origin != "deadline_before_send":
        messages.append({"type": "dispatch", "count": 1})
    if origin == "refusal":
        messages.append({"type": "refusal", "code": "timeout"})
    if origin == "result":
        messages.append({"type": "result", "receipt": {"dispatch_count": 1}})
    chunks = iter([("\n".join(json.dumps(row) for row in messages) + "\n").encode()])

    def read(_fd: int, _size: int) -> bytes:
        if origin.startswith("deadline"):
            now[0] = 1000.0
        return next(chunks)

    def kill(pid: int, sent_signal: int) -> None:
        signals.append((pid, sent_signal))
        if cleanup == "signal_denied":
            raise PermissionError("synthetic OS rejection")

    monkeypatch.setattr(subprocess, "Popen", lambda *_args, **_kwargs: child)
    monkeypatch.setattr(selectors, "DefaultSelector", FakeSelector)
    monkeypatch.setattr(os, "set_blocking", lambda *_args: None)
    monkeypatch.setattr(os, "read", read)
    monkeypatch.setattr(os, "write", lambda _fd, value: len(value))
    monkeypatch.setattr(os, "killpg", kill)
    monkeypatch.setattr(time, "monotonic", lambda: now[0])
    return adapter, child, signals
