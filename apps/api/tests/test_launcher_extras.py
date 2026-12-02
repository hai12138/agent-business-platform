# mypy: disable-error-code="attr-defined,no-untyped-call,arg-type,no-untyped-def,misc,assignment"
"""Launcher additions in the package: init events, worker threads, session args, discovery."""

from __future__ import annotations

import json
import shutil
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from agent_platform_api import launcher_extras as extras
from agent_platform_api.browser import site_key, wiring

BROWSER_DIR = Path(wiring.__file__).resolve().parent


class Recorder:
    def __init__(self) -> None:
        self.records: list[tuple[str, str, str, dict[str, Any]]] = []
        self.lock = threading.Lock()

    def __call__(self, kind: str, identity: object, outcome: str, **extra: object) -> None:
        with self.lock:
            self.records.append((kind, str(identity), outcome, dict(extra)))

    def of(self, kind: str) -> list[tuple[str, str, dict[str, Any]]]:
        with self.lock:
            return [(i, o, e) for k, i, o, e in self.records if k == kind]

    def wait(self, kind: str, count: int) -> None:
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if len(self.of(kind)) >= count:
                return
            time.sleep(0.01)
        raise AssertionError(f"{kind}: {self.of(kind)}")


def finite(error: Exception) -> str:
    return "finite:" + type(error).__name__


@pytest.fixture(autouse=True)
def fast_ticks(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(extras, "TICK_SECONDS", 0.01)


class ModelWorker:
    def __init__(self, results: list[Any]) -> None:
        self.results, self.limits = results, list[int]()

    def run_once(self, limit: int = 1) -> int:
        self.limits.append(limit)
        if not self.results:
            return 0
        value = self.results.pop(0)
        if isinstance(value, Exception):
            raise value
        return int(value)


class Projection:
    def __init__(self, results: list[Any]) -> None:
        self.results, self._failures, self.calls = results, 0, 0

    def run_once(self) -> int:
        self.calls += 1
        if not self.results:
            return 0
        value = self.results.pop(0)
        if isinstance(value, tuple):
            value, self._failures = value
        if isinstance(value, Exception):
            raise value
        return int(value)


def test_disabled_workers_only_record_their_init(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(extras, "build_model_worker", lambda app: None)
    monkeypatch.setattr(extras, "build_projection_loop", lambda environ: None)
    monkeypatch.setenv("PLATFORM_X", "1")
    event = Recorder()
    before = {t.name for t in threading.enumerate()}
    extras.start_worker_extras(SimpleNamespace(), "dsn", event, finite)
    assert event.of("analytics_model_worker") == [("init", "disabled", {})]
    projection = event.of("analytics_projection")
    assert projection[0][:2] == ("init", "disabled") and "PLATFORM_X" in projection[0][2]["keys"]
    assert {t.name for t in threading.enumerate()} == before


def test_workers_run_in_named_daemon_threads_with_the_same_tick_events(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    worker = ModelWorker([1, RuntimeError("x"), 0])
    projection = Projection([3, (0, 2), RuntimeError("y")])
    seen: dict[str, Any] = {}

    def build_projection(environ: dict[str, str]) -> Projection:
        seen["dsn"] = environ["PLATFORM_DATABASE_URL"]
        return projection

    monkeypatch.setattr(extras, "build_model_worker", lambda app: worker)
    monkeypatch.setattr(extras, "build_projection_loop", build_projection)
    event = Recorder()
    extras.start_worker_extras(SimpleNamespace(), "the-dsn", event, finite)
    assert seen["dsn"] == "the-dsn"
    event.wait("analytics_model_worker", 3)
    event.wait("analytics_projection", 4)
    assert event.of("analytics_model_worker")[:3] == [
        ("init", "enabled", {}),
        ("tick", "ok", {}),
        ("tick", "finite:RuntimeError", {}),
    ]
    ticks = [r for r in event.of("analytics_projection") if r[0] == "tick"]
    assert ticks[0] == ("tick", "ok", {"projected": 3, "failures": 0})
    assert ticks[1] == ("tick", "failed", {"projected": 0, "failures": 2})
    assert ticks[2][1] == "finite:RuntimeError"
    assert set(worker.limits) == {1}
    names = {t.name: t.daemon for t in threading.enumerate()}
    assert names["analytics-model-worker"] and names["analytics-projection"]


def test_session_extras_merge_analytics_and_browser_and_record_the_sandbox(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    egress, app, calls = object(), SimpleNamespace(), list[Any]()

    def analytics(a: Any, e: Any) -> dict[str, int]:
        calls.append((a, e))
        return {"analytics": 1}

    monkeypatch.setattr(extras, "analytics_session_args", analytics)
    monkeypatch.setattr(extras, "browser_session_args", lambda dsn: {"browser": dsn})
    event = Recorder()
    assert extras.session_extras(app, egress, "d", event) == {"analytics": 1, "browser": "d"}
    assert calls == [(app, egress)]
    assert event.of("browser_sandbox") == [("init", "enabled", {})]
    monkeypatch.setattr(extras, "browser_session_args", lambda dsn: {})
    assert extras.session_extras(app, egress, "d", event) == {"analytics": 1}
    assert event.of("browser_sandbox")[-1] == ("init", "disabled", {})


def test_attach_api_extras_sets_the_model_port_on_the_app(monkeypatch: pytest.MonkeyPatch) -> None:
    made: list[Any] = []
    monkeypatch.setattr(
        extras, "RealAnalyticsModelProvider", lambda runtime, dsn: ("provider", runtime, dsn)
    )
    monkeypatch.setattr(extras, "ProviderAnalyticsModelPort", lambda provider: ("port", provider))
    app = SimpleNamespace(state=SimpleNamespace())

    def runtime() -> str:
        return "runtime"

    extras.attach_api_extras(app, runtime, "d")
    assert app.state.analytics_model_port == ("port", ("provider", runtime, "d"))
    assert not made


def test_discovery_walks_past_the_candidate_tree_to_the_repository_root(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    (root / ".local/browser").mkdir(parents=True)
    (root / ".local/browser/sandbox.json").write_text(
        json.dumps({"endpoint": "ws://127.0.0.1:1/", "own_hosts": "localhost"}), encoding="utf-8"
    )
    (root / ".local/browser/site-credentials.key").write_text("k", encoding="utf-8")
    copy = root / ".local/a/b/candidate/apps/api/agent_platform_api/browser"
    copy.mkdir(parents=True)
    for name in ("wiring.py", "site_key.py"):
        shutil.copy(BROWSER_DIR / name, copy / name)
    assert wiring.discover_config(copy / "wiring.py") == {
        "BROWSER_SANDBOX_ENDPOINT": "ws://127.0.0.1:1/",
        "BROWSER_OWN_HOSTS": "localhost",
    }
    assert site_key.discover(copy / "site_key.py") == root / ".local/browser/site-credentials.key"
    bare = tmp_path / "elsewhere/apps/browser"
    bare.mkdir(parents=True)
    assert wiring.discover_config(bare / "wiring.py") == {}
    assert site_key.discover(bare / "site_key.py") is None
