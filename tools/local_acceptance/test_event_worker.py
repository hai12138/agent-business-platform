"""Explicit event-delivery entry with synthetic records; no database, worker loop or process."""

import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from agent_platform_api.events import worker as events_worker

from tools.local_acceptance import event_worker, initialize
from tools.local_acceptance.launch import ROOT
from tools.local_acceptance.test_initialization import approval
from tools.local_acceptance.test_provider_runtime import flags

PROFILE = str(ROOT / "infra/local-acceptance/profile.example.json")


def worker_args(
    tmp_path: Path, *subscriptions: str, action: str = event_worker.ACTION
) -> list[str]:
    record = tmp_path / "event-approval.json"
    record.write_text(json.dumps(approval(action)))
    arguments = ["--profile", PROFILE, "--operator-record", str(record)]
    for subscription in subscriptions or (str(uuid4()),):
        arguments += ["--subscription", subscription]
    return arguments


def no_state(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        initialize, "new_service_configuration", lambda *a: pytest.fail("service secret read")
    )


def test_parent_starts_isolated_child_with_closed_environment_and_named_subscriptions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(os, "environ", {"PATH": "/synthetic", "HTTPS_PROXY": "synthetic"})
    no_state(monkeypatch)
    calls = []

    def child(arguments: list[str], **kwargs: Any) -> Any:
        calls.append((arguments, kwargs))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", child)
    first, second = str(uuid4()), str(uuid4())
    assert event_worker.main(worker_args(tmp_path, first, second) + ["--poll"]) == 0
    arguments, options = calls[0]
    assert arguments[1:3] == ["-I", "-B"]
    assert arguments[4:6] == ["local-acceptance-event-worker", "--serve"]
    assert arguments[-7:] == [
        "--subscription",
        first,
        "--subscription",
        second,
        "--limit",
        "100",
        "--poll",
    ]
    assert options["env"] == {"PATH": "/synthetic"} and options["cwd"] == ROOT


@pytest.mark.parametrize(
    "fault",
    [
        "duplicate-subscription",
        "too-many-subscriptions",
        "zero-limit",
        "large-limit",
        "inherited-database",
        "inherited-enable",
        "libpq-override",
        "keylog",
        "wrong-action",
        "expired-record",
    ],
)
def test_ambiguous_or_unapproved_requests_fail_before_any_process_or_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    environment = {"PATH": "/synthetic"}
    subscription = str(uuid4())
    arguments = worker_args(tmp_path)
    if fault == "duplicate-subscription":
        arguments = worker_args(tmp_path, subscription, subscription)
    elif fault == "too-many-subscriptions":
        arguments = worker_args(tmp_path, *(str(uuid4()) for _ in range(33)))
    elif fault == "zero-limit":
        arguments += ["--limit", "0"]
    elif fault == "large-limit":
        arguments += ["--limit", "101"]
    elif fault == "inherited-database":
        environment["PLATFORM_DATABASE_URL"] = "postgresql://synthetic"
    elif fault == "inherited-enable":
        environment["PLATFORM_EVENT_DELIVERY"] = "enabled"
    elif fault == "libpq-override":
        environment["PGSERVICE"] = "synthetic"
    elif fault == "keylog":
        environment["SSLKEYLOGFILE"] = ""
    elif fault == "wrong-action":
        arguments = worker_args(tmp_path, action="start_local_api")
    else:
        record = json.loads(Path(arguments[3]).read_text())
        record["expires_at"] = "2020-01-01T00:00:00+00:00"
        Path(arguments[3]).write_text(json.dumps(record))
    monkeypatch.setattr(os, "environ", environment)
    no_state(monkeypatch)
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("process started"))
    assert event_worker.main(arguments) == 2


@pytest.mark.parametrize("fault", ["not-isolated", "unexpected-key", None])
def test_child_reads_state_only_when_closed_and_runs_the_contract_worker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str | None
) -> None:
    monkeypatch.setattr(
        os,
        "environ",
        {"PATH": "/synthetic"} | ({"EXTRA": "1"} if fault == "unexpected-key" else {}),
    )
    monkeypatch.setattr(sys, "flags", flags(0 if fault == "not-isolated" else 1))
    calls: list[object] = []

    # Record before checking: the entry redacts exceptions, so a failing assertion inside a
    # double would be indistinguishable from the guard rejecting the request.
    def state(*_args: object) -> dict[str, str]:
        calls.append("state")
        return {"LOCAL_PLATFORM_PASSWORD": "synthetic"}

    def run(argv: list[str]) -> int:
        calls.append(argv)
        calls.append(
            (os.environ.get("PLATFORM_EVENT_DELIVERY"), os.environ.get("PLATFORM_DATABASE_URL"))
        )
        return 0

    monkeypatch.setattr(initialize, "new_service_configuration", state)
    monkeypatch.setattr(initialize, "service_dsn", lambda *a: "synthetic-dsn")
    monkeypatch.setattr(events_worker, "main", run)
    subscription = str(uuid4())
    arguments = worker_args(tmp_path, subscription) + ["--limit", "5", "--serve"]
    assert event_worker.main(arguments) == (0 if fault is None else 2)
    expected = [
        "state",
        ["--subscription", subscription, "--limit", "5"],
        ("enabled", "synthetic-dsn"),
    ]
    assert calls == (expected if fault is None else [])
