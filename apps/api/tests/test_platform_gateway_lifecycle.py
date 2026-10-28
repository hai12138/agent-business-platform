"""Owned synthetic processes exercise launcher lifecycle without network or engines."""

import os
import select
import signal
import subprocess
import sys
import time
from pathlib import Path
from threading import Timer
from types import SimpleNamespace
from typing import cast

import pytest
from test_platform_gateway import _prepare

from agent_platform_api import platform_gateway as gateway

pytestmark = pytest.mark.skipif(os.name != "posix", reason="POSIX launcher lifecycle")


def prepare_lingering(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    node = _prepare(tmp_path, monkeypatch)
    node.write_text(node.read_text() + "import time\ntime.sleep(30)\n")
    return tmp_path / "state"


def cleanup(started: gateway.GatewayStart) -> None:
    # The fallback also reaps children during the intentional pre-fix red run.
    close = getattr(started, "close", None)
    if close is not None:
        close()
    else:
        gateway._stop(started.process)
        if started.process.stdout is not None:
            started.process.stdout.close()


def test_restart_reuses_operator_state_and_retains_receipt(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state = prepare_lingering(tmp_path, monkeypatch)
    receipt = state / "retained-receipt.json"
    receipt.write_text("original retained synthetic receipt")
    for _ in range(2):
        started = gateway.start_gateway()
        try:
            arguments = started.process.args
            assert isinstance(arguments, list)
            assert arguments[-1] == str(state)
            assert receipt.read_text() == "original retained synthetic receipt"
            configuration = Path(arguments[3])
            assert configuration.parent != state
            assert configuration.stat().st_mode & 0o777 == 0o600
            assert configuration.parent.stat().st_mode & 0o777 == 0o700
        finally:
            cleanup(started)
        assert not configuration.exists()
    assert receipt.read_text() == "original retained synthetic receipt"


def test_same_state_rejects_competing_launcher_until_child_exit(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state = prepare_lingering(tmp_path, monkeypatch)
    first = gateway.start_gateway()
    competing = None
    try:
        with pytest.raises((OSError, ValueError)):
            competing = gateway.start_gateway()
        assert (state / ".platform-gateway.lock").stat().st_mode & 0o777 == 0o600
    finally:
        if competing is not None:
            cleanup(competing)
        cleanup(first)
    replacement = gateway.start_gateway()
    cleanup(replacement)
    assert replacement.process.poll() is not None


@pytest.mark.parametrize("mode", [0o755, 0o777])
def test_nonprivate_state_rejected_before_spawn(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mode: int,
) -> None:
    state = prepare_lingering(tmp_path, monkeypatch)
    state.chmod(mode)

    def forbidden(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("private state must be checked before spawn")

    monkeypatch.setattr("agent_platform_api.platform_gateway.subprocess.Popen", forbidden)
    with pytest.raises(ValueError, match="platform_gateway_unavailable"):
        gateway.start_gateway()


def test_symlink_lock_rejected_without_touching_target(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state = prepare_lingering(tmp_path, monkeypatch)
    target = tmp_path / "unrelated"
    target.write_text("protected")
    (state / ".platform-gateway.lock").symlink_to(target)
    started = None
    try:
        with pytest.raises((OSError, ValueError)):
            started = gateway.start_gateway()
    finally:
        if started is not None:
            cleanup(started)
    assert target.read_text() == "protected"


def test_failed_spawn_releases_lock_and_cleans_only_temporary_configuration(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    state = prepare_lingering(tmp_path, monkeypatch)
    receipt = state / "retained.json"
    receipt.write_text("protected receipt")

    def unavailable(*_args: object, **_kwargs: object) -> None:
        raise OSError("sensitive operator path")

    with monkeypatch.context() as patch:
        patch.setattr("agent_platform_api.platform_gateway.subprocess.Popen", unavailable)
        assert gateway.main([]) == 1
    assert capsys.readouterr().out == "FAIL: platform gateway unavailable\n"
    assert {item.name for item in state.iterdir()} == {"retained.json", ".platform-gateway.lock"}
    assert receipt.read_text() == "protected receipt"
    replacement = gateway.start_gateway()
    cleanup(replacement)


def test_startup_deadline_covers_incomplete_line() -> None:
    read_fd, write_fd = os.pipe()
    stream = os.fdopen(read_fd, "r")
    process = cast(subprocess.Popen[str], SimpleNamespace(stdout=stream))
    os.write(write_fd, b"{")
    completion = Timer(0.3, lambda: os.write(write_fd, b'"port":9}\n'))
    completion.start()
    entered = time.monotonic()
    try:
        with pytest.raises(ValueError, match="platform_gateway_unavailable"):
            gateway._read_port(process, 0.03)
        assert time.monotonic() - entered < 0.2
    finally:
        completion.cancel()
        completion.join()
        stream.close()
        os.close(write_fd)


@pytest.mark.parametrize("output", [b"", b"bad\n", b'{"port":true}\n',
                                  b'{"port":65536}\n', b' ' * 1024 + b'{"port":9}\n'])
def test_startup_rejects_eof_malformed_and_oversized_lines(output: bytes) -> None:
    read_fd, write_fd = os.pipe()
    os.write(write_fd, output)
    os.close(write_fd)
    with os.fdopen(read_fd, "r") as stream:
        process = cast(subprocess.Popen[str], SimpleNamespace(stdout=stream))
        with pytest.raises(ValueError, match="platform_gateway_unavailable"):
            gateway._read_port(process, 0.1)


def wrapper_environment() -> dict[str, str]:
    names = ("PLATFORM_GATEWAY", "PLATFORM_GATEWAY_NODE", "PLATFORM_GATEWAY_ARTIFACT",
             "PLATFORM_GATEWAY_BINDINGS", "PLATFORM_GATEWAY_STATE", "PLATFORM_GATEWAY_CALLBACK",
             "DSH_GATEWAY_CONTEXT_KEY", "DSH_PLATFORM_FORWARD_KEY")
    return {name: os.environ[name] for name in names} | {
        "PYTHONPATH": str(Path(gateway.__file__).resolve().parents[1]),
        "PYTHONDONTWRITEBYTECODE": "1",
    }


def wait_file(path: Path) -> None:
    deadline = time.monotonic() + 3
    while not path.exists():
        assert time.monotonic() < deadline, "owned synthetic process did not start"
        time.sleep(0.01)


@pytest.mark.parametrize("ready", [False, True], ids=["startup", "ready"])
@pytest.mark.parametrize("stop_signal", [signal.SIGTERM, signal.SIGINT])
def test_wrapper_signal_reaps_owned_child_and_releases_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ready: bool, stop_signal: signal.Signals,
) -> None:
    node = _prepare(tmp_path, monkeypatch)
    pid_path = tmp_path / "owned.pid"
    node.write_text("#!" + sys.executable + "\nimport json, os, pathlib, time\n"
                    + f"pathlib.Path({str(pid_path)!r}).write_text(str(os.getpid()))\n"
                    + ("print(json.dumps(dict(port=9)), flush=True)\n" if ready else "")
                    + "time.sleep(30)\n")
    wrapper = subprocess.Popen(
        [sys.executable, "-B", "-m", "agent_platform_api.platform_gateway"],
        env=wrapper_environment(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    child = None
    try:
        wait_file(pid_path)
        child = int(pid_path.read_text())
        if ready:
            assert wrapper.stdout is not None and select.select([wrapper.stdout], [], [], 3)[0]
            assert wrapper.stdout.readline() == "gateway port=9\n"
        wrapper.send_signal(stop_signal)
        stdout, stderr = wrapper.communicate(timeout=3)
        assert wrapper.returncode == 0
        assert "Traceback" not in stderr and "sensitive" not in stdout + stderr
        with pytest.raises(ProcessLookupError):
            os.kill(child, 0)
        descriptor = gateway._state_lock(tmp_path / "state")
        os.close(descriptor)
        assert not list((tmp_path / "state").glob(".launcher-*"))
    finally:
        if wrapper.poll() is None:
            wrapper.kill()
        wrapper.communicate(timeout=3)
        if child is not None:
            try:
                os.kill(child, signal.SIGKILL)
            except ProcessLookupError:
                pass


def test_failed_stop_retains_state_lock_until_exit_is_proven(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    state = prepare_lingering(tmp_path, monkeypatch)
    started = gateway.start_gateway()
    try:
        with monkeypatch.context() as patch:
            def unconfirmed(*_args: object, **_kwargs: object) -> None:
                raise subprocess.TimeoutExpired("owned synthetic child", 2)
            patch.setattr(gateway, "_stop", unconfirmed)
            with pytest.raises(subprocess.TimeoutExpired):
                started.close()
            with pytest.raises(BlockingIOError):
                gateway._state_lock(state)
    finally:
        cleanup(started)
    descriptor = gateway._state_lock(state)
    os.close(descriptor)


def test_child_holds_state_lock_after_wrapper_crash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    state = prepare_lingering(tmp_path, monkeypatch)
    wrapper = subprocess.Popen(
        [sys.executable, "-B", "-c", "import os; from agent_platform_api.platform_gateway "
         "import start_gateway; child = start_gateway(); print(child.process.pid, flush=True); "
         "os._exit(0)"], env=wrapper_environment(), stdout=subprocess.PIPE, text=True,
    )
    child = None
    try:
        output, _ = wrapper.communicate(timeout=3)
        assert wrapper.returncode == 0
        child = int(output.strip())
        with pytest.raises(BlockingIOError):
            gateway._state_lock(state)
        os.kill(child, signal.SIGTERM)
        deadline = time.monotonic() + 3
        while True:
            try:
                descriptor = gateway._state_lock(state)
                os.close(descriptor)
                break
            except BlockingIOError:
                assert time.monotonic() < deadline
                time.sleep(0.01)
    finally:
        if wrapper.poll() is None:
            wrapper.kill()
        wrapper.communicate(timeout=3)
        if child is not None:
            try:
                os.kill(child, signal.SIGKILL)
            except ProcessLookupError:
                pass
