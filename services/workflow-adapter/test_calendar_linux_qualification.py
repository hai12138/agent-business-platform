"""Offline guards for the candidate entry; no Docker or native imports."""

import hashlib
import json
import os
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import calendar_linux_qualification as qualification
import pytest


@pytest.fixture
def specimen(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, dict[str, str]]:
    monkeypatch.setattr(qualification, "ROOT", tmp_path)
    folder = tmp_path / ".local" / "owned"
    site = folder / "candidate-site"
    site.mkdir(parents=True)
    wheel = folder / "synthetic.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr("native.so", b"synthetic; never executed")
    (site / "native.so").write_bytes(b"synthetic; never executed")
    return folder, {wheel.name: hashlib.sha256(wheel.read_bytes()).hexdigest()}


def test_exact_candidate_inventory_before_import(specimen: tuple[Path, dict[str, str]]) -> None:
    folder, pins = specimen
    assert qualification.verify_site(folder, pins) == folder / "candidate-site"


@pytest.mark.parametrize("mutation", ["wheel", "native", "extra", "link", "bytecode", "site_link"])
def test_modified_and_unverified_candidate_rejects(specimen: tuple[Path, dict[str, str]], mutation: str) -> None:
    folder, pins = specimen
    site = folder / "candidate-site"
    if mutation == "wheel":
        (folder / "synthetic.whl").write_bytes(b"changed")
    elif mutation == "native":
        (site / "native.so").write_bytes(b"changed")
    elif mutation in ("extra", "bytecode"):
        (site / ("extra.py" if mutation == "extra" else "extra.pyc")).write_bytes(b"unexpected")
    elif mutation == "link":
        (site / "link").symlink_to(site / "native.so")
    else:
        site.rename(folder / "saved-site")
        site.symlink_to(folder / "saved-site", target_is_directory=True)
    with pytest.raises(ValueError):
        qualification.verify_site(folder, pins)


@pytest.mark.parametrize("name", ["../outside", "/outside", "startup.pth", "injected.pyc"])
def test_malicious_archive_with_self_consistent_digest_rejects(specimen: tuple[Path, dict[str, str]], name: str) -> None:
    folder, pins = specimen
    with zipfile.ZipFile(folder / "synthetic.whl", "a") as archive:
        archive.writestr(name, b"untrusted")
    pins["synthetic.whl"] = hashlib.sha256((folder / "synthetic.whl").read_bytes()).hexdigest()
    with pytest.raises(ValueError):
        qualification.verify_site(folder, pins)


@pytest.mark.parametrize("name", ["old-platform-db", "armdev-original", "armdev-cal-owned;delete"])
def test_historical_or_shell_container_names_are_rejected(name: str, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="fresh_owned_container_required"):
        qualification.container_arguments(name, "arm64", tmp_path, {}, "weekday", "2026.5")


def test_entry_requests_hard_isolation_and_never_promotion(tmp_path: Path) -> None:
    profile = json.loads(qualification.LOCK.read_text())
    args = qualification.container_arguments("armdev-cal-owned", "arm64", tmp_path, profile, "weekday", "2026.5")
    assert args[args.index("--network")+1] == "none"
    assert args[args.index("--memory")+1] == args[args.index("--memory-swap")+1] == "268435456"
    assert "--read-only" in args and "--cap-drop" in args and "readonly" in args[args.index("--mount")+1]
    assert args[args.index("--user")+1] == "65534:65534"
    assert profile["qualification_only"] is True
    assert profile["production_consumption"] is False and profile["full_qualification"] is False


def test_output_eof_does_not_end_wall_deadline() -> None:
    started = time.monotonic()
    process, reason = qualification.bounded_attach(
        [sys.executable, "-I", "-c", "import os,time; os.close(1); os.close(2); time.sleep(10)"],
        {"PATH": os.defpath}, "synthetic-no-container")
    assert reason == "wall_deadline"
    assert process.returncode != 0
    assert 2.8 < time.monotonic()-started < 5


@pytest.mark.parametrize("stop_fails", [False, True])
def test_attach_exception_always_settles_only_owned_container(monkeypatch: pytest.MonkeyPatch, stop_fails: bool) -> None:
    calls: list[list[str]] = []
    running = True

    def attach(*args: object) -> None:
        raise subprocess.TimeoutExpired("synthetic", 1)

    def command(args: list[str]) -> subprocess.CompletedProcess[str]:
        nonlocal running
        calls.append(args)
        assert args[1] == "armdev-cal-synthetic-owned"
        if args[0] == "kill":
            if stop_fails:
                return subprocess.CompletedProcess(args, 1, "", "synthetic refusal")
            running = False
        return subprocess.CompletedProcess(args, 0, json.dumps({"State": {"Running": running}}), "")

    monkeypatch.setattr(qualification, "bounded_attach", attach)
    result = qualification.attach_owned([], {}, "armdev-cal-synthetic-owned", command)
    assert result["status"] == "FAIL"
    assert "attach:TimeoutExpired" in result["errors"]
    assert [call[0] for call in calls] == ["inspect", "kill", "inspect"]
    assert result["state"]["Running"] is stop_fails
    assert ("owned_container_stop_unconfirmed" in result["errors"]) is stop_fails


def test_exit_between_inspect_and_kill_requires_fresh_stopped_evidence(monkeypatch: pytest.MonkeyPatch) -> None:
    running = True
    calls: list[str] = []

    def command(args: list[str]) -> subprocess.CompletedProcess[str]:
        nonlocal running
        calls.append(args[0])
        if args[0] == "kill":
            running = False  # concurrent natural exit, not a successful kill
            return subprocess.CompletedProcess(args, 1, "", "already stopped")
        return subprocess.CompletedProcess(args, 0, json.dumps({"State": {"Running": running}}), "")

    monkeypatch.setattr(qualification, "bounded_attach", lambda *args: (subprocess.CompletedProcess([], -9, "", ""), "output_bound"))
    result = qualification.attach_owned([], {}, "armdev-cal-synthetic-owned", command)
    assert calls == ["inspect", "kill", "inspect"]
    assert result["errors"] == []
    assert result["settlement"] == {"stop_returncode": 1, "stop_error": "CalledProcessError"}
    assert result["state"]["Running"] is False
