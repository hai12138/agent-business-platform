# mypy: disable-error-code="attr-defined,no-untyped-call,arg-type,no-untyped-def,misc,assignment"
"""Launcher additions in the package: init events, worker threads, session args, discovery."""

from __future__ import annotations

import json
import os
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


# -- operator integration settings ---------------------------------------------------------------
def operator_tree(
    tmp_path: Any, settings: Any = None, material: Any = None, mode: int = 0o600
) -> Any:
    import json as _json

    directory = tmp_path / ".local" / "integrations"
    directory.mkdir(parents=True)
    module = tmp_path / "pkg" / "x" / "launcher_extras.py"
    module.parent.mkdir(parents=True)
    module.write_text("")
    for name, value in (
        ("operator-settings.json", settings),
        ("credential-material.json", material),
    ):
        if value is not None:
            (directory / name).write_text(_json.dumps(value))
            (directory / name).chmod(mode)
    return module


CREDENTIAL = {
    "id": "a8900000-0000-4000-8000-000000000001",
    "environment": "TEST",
    "kind": "database_password",
    "variable": "OPERATOR_TEST_PASSWORD",
    "name": "演示库",
}
PERMIT = {
    "source_id": "a8900000-0000-4000-8000-000000000002",
    "environment": "TEST",
    "host": "127.0.0.1",
    "port": 55434,
    "addresses": ["127.0.0.1"],
    "database": "demo",
}


def test_operator_settings_absent_returns_base_unchanged(tmp_path: Any) -> None:
    module = tmp_path / "launcher_extras.py"
    module.write_text("")
    assert extras.operator_integration_settings(None, module) is None
    base = extras.IntegrationSettings()
    assert extras.operator_integration_settings(base, module) is base


def test_operator_settings_merge_with_base_and_export_only_listed_variables(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("OPERATOR_TEST_PASSWORD", raising=False)
    monkeypatch.delenv("OPERATOR_UNLISTED", raising=False)
    module = operator_tree(
        tmp_path,
        {"network_permits": [PERMIT], "credentials": [CREDENTIAL]},
        {"OPERATOR_TEST_PASSWORD": "pw-1", "OPERATOR_UNLISTED": "never"},
    )
    other = {**CREDENTIAL, "id": "a8900000-0000-4000-8000-000000000009", "variable": "BASE_VAR"}
    base = extras.IntegrationSettings.model_validate(
        {"credentials": [other], "network_permits": [PERMIT]}
    )
    merged = extras.operator_integration_settings(base, module)
    assert merged is not None
    assert [c.variable for c in merged.credentials] == ["BASE_VAR", "OPERATOR_TEST_PASSWORD"]
    assert len(merged.network_permits) == 2  # duplicate permits are allowed
    assert os.environ["OPERATOR_TEST_PASSWORD"] == "pw-1" and "OPERATOR_UNLISTED" not in os.environ
    only = extras.operator_integration_settings(None, module)
    assert only is not None and len(only.credentials) == 1


def test_operator_settings_refuse_bad_files_and_duplicates(tmp_path: Any) -> None:
    for mode in (0o644, 0o640, 0o604):
        module = operator_tree(tmp_path / str(mode), {"credentials": []}, None, mode)
        with pytest.raises(extras.OperatorSettingsError, match="owner_only"):
            extras.operator_integration_settings(None, module)
    module = operator_tree(tmp_path / "missing", {"credentials": [CREDENTIAL]}, {"OTHER": "x"})
    with pytest.raises(extras.OperatorSettingsError, match="material_missing"):
        extras.operator_integration_settings(None, module)
    module = operator_tree(tmp_path / "nomaterial", {"credentials": [CREDENTIAL]})
    with pytest.raises(extras.OperatorSettingsError, match="material_missing"):
        extras.operator_integration_settings(None, module)
    module = operator_tree(
        tmp_path / "bad",
        {"credentials": [{**CREDENTIAL, "kind": "x"}]},
        {"OPERATOR_TEST_PASSWORD": "p"},
    )
    with pytest.raises(extras.OperatorSettingsError, match="settings_invalid"):
        extras.operator_integration_settings(None, module)
    module = operator_tree(
        tmp_path / "dup", {"credentials": [CREDENTIAL]}, {"OPERATOR_TEST_PASSWORD": "p"}
    )
    duplicate = extras.IntegrationSettings.model_validate(
        {"credentials": [{**CREDENTIAL, "variable": "BASE_VAR"}]}
    )
    with pytest.raises(extras.OperatorSettingsError, match="duplicate"):
        extras.operator_integration_settings(duplicate, module)
    module = operator_tree(tmp_path / "link", {"credentials": []})
    target = tmp_path / "link" / ".local" / "integrations"
    (target / "operator-settings.json").unlink()
    (target / "real.json").write_text("{}")
    (target / "real.json").chmod(0o600)
    (target / "operator-settings.json").symlink_to(target / "real.json")
    with pytest.raises(extras.OperatorSettingsError, match="not_regular"):
        extras.operator_integration_settings(None, module)
