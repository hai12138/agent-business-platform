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
        pid = 4242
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
        pid = 4242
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


def completed(
    code: int = 0, out: str = "", err: str = ""
) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess([], code, out, err)


def entry(tmp_path: Path, restart: bool = True) -> sp.ContainerFile:
    source = tmp_path / "ca.pem"
    source.write_text("ca-bytes", encoding="utf-8")
    return sp.ContainerFile(
        "c1", source, "/etc/ca.crt", ("update-ca-certificates",), restart
    )


def docker_stub(
    monkeypatch: pytest.MonkeyPatch, remote_sha: str | None, fail: str | None = None
) -> list:
    calls: list[tuple[str, ...]] = []

    def run(*args: str) -> subprocess.CompletedProcess[str]:
        calls.append(args)
        if args[0] == "exec" and args[2] == "sha256sum":
            return (
                completed(0, remote_sha + "  /etc/ca.crt\\n")
                if remote_sha
                else completed(1)
            )
        if args[0] == fail:
            return completed(1, "", "boom")
        return completed()

    monkeypatch.setattr(sp, "_docker", run)
    monkeypatch.setattr(sp, "container_state", lambda _name: "running")
    return calls


def test_container_file_match_copies_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    item = entry(tmp_path)
    calls = docker_stub(monkeypatch, sp._file_sha256(item.source))
    assert sp.sync_container_files((item,), apply=True) == {
        "docker-file:c1:/etc/ca.crt": "match"
    }
    assert [c[0] for c in calls] == ["exec"]


def test_container_file_mismatch_copies_then_runs_after_then_restarts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    item = entry(tmp_path)
    calls = docker_stub(monkeypatch, "0" * 64)
    assert sp.sync_container_files((item,), apply=True) == {
        "docker-file:c1:/etc/ca.crt": "updated"
    }
    assert [c[0] for c in calls] == ["exec", "cp", "exec", "restart"]
    assert calls[2][2] == "update-ca-certificates"


def test_container_file_missing_in_container_is_a_mismatch_and_status_changes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    item = entry(tmp_path)
    calls = docker_stub(monkeypatch, None)
    assert sp.sync_container_files((item,), apply=False) == {
        "docker-file:c1:/etc/ca.crt": "mismatch"
    }
    assert [c[0] for c in calls] == ["exec"]


@pytest.mark.parametrize("failing", ["cp", "restart"])
def test_container_file_docker_failures_are_clear_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failing: str
) -> None:
    docker_stub(monkeypatch, "0" * 64, fail=failing)
    with pytest.raises(sp.ProfileError, match=f"docker {failing} 失败"):
        sp.sync_container_files((entry(tmp_path),), apply=True)


def test_container_file_after_failure_is_a_clear_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[str, ...]] = []

    def run(*args: str) -> subprocess.CompletedProcess[str]:
        calls.append(args)
        if args[0] == "exec" and args[2] == "sha256sum":
            return completed(1)
        return (
            completed(1, "", "no hook")
            if args[:3] == ("exec", "c1", "update-ca-certificates")
            else completed()
        )

    monkeypatch.setattr(sp, "_docker", run)
    with pytest.raises(sp.ProfileError, match="update-ca-certificates 失败"):
        sp.sync_container_files((entry(tmp_path),), apply=True)
    assert "restart" not in [c[0] for c in calls]


def test_absent_container_files_section_is_a_no_op(tmp_path: Path) -> None:
    assert sp.load_profile(write(tmp_path)).container_files == ()
    assert sp.sync_container_files((), apply=True) == {}


def test_container_files_section_is_validated_and_resolved(tmp_path: Path) -> None:
    good = {
        "container": "c",
        "source": "ca.pem",
        "target": "/t",
        "after": ["x"],
        "restart": True,
    }
    loaded = sp.load_profile(write(tmp_path, container_files=[good])).container_files[0]
    assert (
        loaded.source == (tmp_path / "ca.pem").resolve()
        and loaded.after == ("x",)
        and loaded.restart
    )
    for bad in (
        {**good, "extra": 1},
        {"container": "c", "source": "s"},
        {**good, "restart": "yes"},
    ):
        with pytest.raises(sp.ProfileError):
            sp.load_profile(write(tmp_path, container_files=[bad]))


def stop_profile(tmp_path: Path) -> sp.Profile:
    profile = sp.load_profile(write(tmp_path, log_dir="run/logs"))
    return profile


def test_stop_kills_the_pid_file_process_tree_children_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    profile = stop_profile(tmp_path)
    service = profile.services[0]
    command = " ".join(service.argv)
    sp.write_pid_file(profile, service, 10)
    table = [
        (10, 1, command),
        (11, 10, "gateway"),
        (12, 10, "worker"),
        (99, 1, "unrelated"),
    ]
    sent: list[tuple[int, bool]] = []

    def kill(pid: int, force: bool) -> None:
        sent.append((pid, force))
        table[:] = [row for row in table if row[0] != pid]

    monkeypatch.setattr(sp, "list_processes", lambda: list(table))
    monkeypatch.setattr(sp, "send_stop", kill)
    assert sp.stop_services(profile, force=False, wait_s=1) == {"api": "stopped"}
    assert {pid for pid, _ in sent} == {10, 11, 12} and sent[-1][0] == 10
    assert (99, 1, "unrelated") in table and not sp.pid_file(profile, service).exists()
    assert sp.stop_services(profile, force=False, wait_s=1) == {"api": "stopped"}


def test_a_stale_or_mismatched_pid_is_never_killed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    profile = stop_profile(tmp_path)
    service = profile.services[0]
    sp.write_pid_file(profile, service, 10)
    table = [(10, 1, "some other program reusing the pid")]
    sent: list[int] = []
    monkeypatch.setattr(sp, "list_processes", lambda: list(table))
    monkeypatch.setattr(sp, "send_stop", lambda pid, _f: sent.append(pid))
    assert sp.stop_services(profile, force=False, wait_s=1) == {"api": "stopped"}
    assert sent == []


def test_without_a_pid_file_an_exact_unique_argv_match_is_used(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    profile = stop_profile(tmp_path)
    command = " ".join(profile.services[0].argv)
    table = [(20, 1, command), (21, 1, command + " worker")]
    assert sp.find_owned_root(profile, profile.services[0], table) == 20
    assert (
        sp.find_owned_root(profile, profile.services[0], table + [(22, 1, command)])
        is None
    )


def test_stop_reports_survivors_and_force_escalates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    profile = stop_profile(tmp_path)
    service = profile.services[0]
    sp.write_pid_file(profile, service, 10)
    table = [(10, 1, " ".join(service.argv))]
    sent: list[tuple[int, bool]] = []

    def stubborn(pid: int, force: bool) -> None:
        sent.append((pid, force))
        if force:
            table.clear()

    monkeypatch.setattr(sp, "list_processes", lambda: list(table))
    monkeypatch.setattr(sp, "send_stop", stubborn)
    result = sp.stop_services(profile, force=False, wait_s=0)
    assert result["api"].startswith("仍在运行") and sent == [(10, False)]
    assert sp.stop_services(profile, force=True, wait_s=0) == {"api": "stopped"}
    assert sent[-1] == (10, True)


def test_start_writes_a_pid_file_with_the_exact_argv(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    profile = stop_profile(tmp_path)
    service = profile.services[0]
    sp.write_pid_file(profile, service, 77)
    record = json.loads(sp.pid_file(profile, service).read_text(encoding="utf-8"))
    assert record["pid"] == 77 and record["argv"] == list(service.argv)
