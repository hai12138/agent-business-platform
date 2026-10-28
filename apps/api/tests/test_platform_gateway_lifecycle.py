"""Owned synthetic processes exercise launcher lifecycle without network or engines."""

import os
from pathlib import Path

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
