"""start_platform: profile validation, closed environment, skip/refuse paths and Windows flags."""

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
import start_platform as sp


def service(**changes: Any) -> dict[str, Any]:
    value = {
        "name": "api",
        "argv": ["python", "serve.py"],
        "cwd": "work",
        "env": {
            "inherit": ["HOME", {"key": "LANG", "default": "en_US.UTF-8"}],
            "set": {"A": "path:ca.pem"},
        },
        "health": ["https://localhost:19444/health"],
        "ready_timeout_s": 5,
    }
    value.update(changes)
    return value


def write(tmp_path: Path, **changes: Any) -> Path:
    profile = {"services": [service()], **changes}
    path = tmp_path / "profile.json"
    path.write_text(json.dumps(profile), encoding="utf-8")
    return path


def test_relative_paths_resolve_against_the_profile_and_values_load(
    tmp_path: Path,
) -> None:
    profile = sp.load_profile(write(tmp_path, ca_file="ca.pem", log_dir="logs"))
    api = profile.services[0]
    assert api.cwd == (tmp_path / "work").resolve()
    assert profile.ca_file == (tmp_path / "ca.pem").resolve()
    assert api.set_env["A"] == str((tmp_path / "ca.pem").resolve())
    assert profile.log_dir == (tmp_path / "logs").resolve()


@pytest.mark.parametrize(
    "changes",
    [
        {"surprise": 1},
        {"services": [service(extra=1)]},
        {"services": []},
        {"services": [service(env={"inherit": [], "other": {}})]},
        {"services": [service(ready_timeout_s=0)]},
    ],
)
def test_unknown_keys_and_bad_fields_are_errors(
    tmp_path: Path, changes: dict[str, Any]
) -> None:
    with pytest.raises(sp.ProfileError):
        sp.load_profile(write(tmp_path, **changes))


def test_missing_required_field_and_missing_file_message(tmp_path: Path) -> None:
    broken = service()
    del broken["health"]
    with pytest.raises(sp.ProfileError, match="缺少字段"):
        sp.load_profile(write(tmp_path, services=[broken]))
    with pytest.raises(sp.ProfileError, match="start-profile.example.json"):
        sp.load_profile(tmp_path / "absent.json")


def test_environment_is_closed_with_defaults(tmp_path: Path) -> None:
    api = sp.load_profile(write(tmp_path)).services[0]
    env = sp.build_env(api, {"HOME": "/h", "SECRET": "x", "LANG": ""})
    assert set(env) == {"HOME", "LANG", "A"}
    assert env["LANG"] == ""
    assert sp.build_env(api, {"HOME": "/h"})["LANG"] == "en_US.UTF-8"


def profile_for(tmp_path: Path) -> sp.Profile:
    return sp.load_profile(write(tmp_path, log_dir="logs"))


def test_healthy_service_is_skipped_and_nothing_is_started(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    profile = profile_for(tmp_path)
    monkeypatch.setattr(sp, "url_ok", lambda *_a: True)
    monkeypatch.setattr(
        subprocess, "Popen", lambda *_a, **_k: pytest.fail("must not start")
    )
    assert sp.start_service(profile.services[0], profile, {}) == "running"


def test_busy_but_unhealthy_port_is_refused_without_starting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    profile = profile_for(tmp_path)
    monkeypatch.setattr(sp, "url_ok", lambda *_a: False)
    monkeypatch.setattr(sp, "port_busy", lambda _port: True)
    monkeypatch.setattr(
        subprocess, "Popen", lambda *_a, **_k: pytest.fail("must not start")
    )
    with pytest.raises(sp.ProfileError, match="已被占用"):
        sp.start_service(profile.services[0], profile, {})


def test_start_detaches_logs_privately_and_waits_for_health(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    profile = profile_for(tmp_path)
    (tmp_path / "work").mkdir()
    seen: dict[str, Any] = {}
    answers = iter([False, True])

    class Process:
        returncode = None

        def poll(self) -> None:
            return None

    def popen(argv: list[str], **kwargs: Any) -> Process:
        seen.update(kwargs, argv=argv)
        return Process()

    monkeypatch.setattr(sp, "url_ok", lambda *_a: next(answers))
    monkeypatch.setattr(sp, "port_busy", lambda _port: False)
    monkeypatch.setattr(subprocess, "Popen", popen)
    assert sp.start_service(profile.services[0], profile, {"HOME": "/h"}) == "started"
    assert seen["stdin"] == subprocess.DEVNULL and seen["env"]["HOME"] == "/h"
    assert next(profile.log_dir.glob("api-*.log")).exists()


def test_early_exit_reports_log_tail(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    profile = profile_for(tmp_path)
    (tmp_path / "work").mkdir()

    class Process:
        returncode = 3

        def poll(self) -> int:
            return 3

    monkeypatch.setattr(sp, "url_ok", lambda *_a: False)
    monkeypatch.setattr(sp, "port_busy", lambda _port: False)
    monkeypatch.setattr(subprocess, "Popen", lambda *_a, **_k: Process())
    with pytest.raises(sp.ProfileError, match="提前退出"):
        sp.start_service(profile.services[0], profile, {})


def test_windows_uses_creation_flags_and_posix_a_new_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sp.os, "name", "nt")
    assert sp.popen_options()["creationflags"] == 0x200 | 0x8
    monkeypatch.setattr(sp.os, "name", "posix")
    assert sp.popen_options() == {"start_new_session": True}
