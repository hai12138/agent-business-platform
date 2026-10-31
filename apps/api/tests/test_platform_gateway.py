"""Product Gateway startup uses operator paths and does not call Flowable."""

import json
import os
import socket
import stat
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from platform_gateway_owned_fixtures import (
    GatewayFactory,
    assert_flowable_unchanged,
    localhost_endpoint,
)
from platform_gateway_owned_fixtures import gateway_factory as gateway_factory
from platform_gateway_owned_fixtures import owned_gateway_flowable as owned_gateway_flowable
from platform_gateway_owned_fixtures import pinned_gateway as pinned_gateway
from tools.business_policy_owned_workflow import OwnedWorkflow
from workflow_lifecycle_fixtures import LifecycleEngine

from agent_platform_api import platform_gateway
from agent_platform_api.platform_gateway import main

CONTEXT = "a" * 64
FORWARD = "b" * 64


def _prepare(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, **overrides: str) -> Path:
    node = tmp_path / "node"
    node.write_text(
        "#!" + sys.executable + "\n"
        "import json, os, pathlib, stat, sys\n"
        "config = pathlib.Path(sys.argv[3])\n"
        "pathlib.Path(sys.argv[0] + '.config').write_text(config.read_text())\n"
        "pathlib.Path(sys.argv[0] + '.mode').write_text(str(stat.S_IMODE(config.stat().st_mode)))\n"
        "pathlib.Path(sys.argv[0] + '.env').write_text('\\n'.join(sorted(os.environ)))\n"
        "print(json.dumps({'port': 9}), flush=True)\n"
    )
    node.chmod(node.stat().st_mode | stat.S_IEXEC)
    artifact = tmp_path / "gateway.mjs"
    artifact.write_text("// pinned artifact stand-in\n")
    bindings = tmp_path / "bindings.json"
    bindings.write_text(json.dumps([
        {
            "capability_id": "11111111-1111-1111-1111-111111111111",
            "capability_version": "1",
            "mode": "query",
            "tool": "platform_query",
        }
    ]))
    state = tmp_path / "state"
    state.mkdir(mode=0o700, exist_ok=True)
    values = {
        "PLATFORM_GATEWAY": "enabled",
        "PLATFORM_GATEWAY_NODE": str(node),
        "PLATFORM_GATEWAY_ARTIFACT": str(artifact),
        "PLATFORM_GATEWAY_BINDINGS": str(bindings),
        "PLATFORM_GATEWAY_STATE": str(state),
        "PLATFORM_GATEWAY_CALLBACK": "http://127.0.0.1:9/internal/agent-invocations/execute",
        "DSH_GATEWAY_CONTEXT_KEY": CONTEXT,
        "DSH_PLATFORM_FORWARD_KEY": FORWARD,
    }
    values.update(overrides)
    for name in (
        "PLATFORM_GATEWAY",
        "PLATFORM_GATEWAY_NODE",
        "PLATFORM_GATEWAY_ARTIFACT",
        "PLATFORM_GATEWAY_BINDINGS",
        "PLATFORM_GATEWAY_STATE",
        "PLATFORM_GATEWAY_CALLBACK",
        "DSH_GATEWAY_CONTEXT_KEY",
        "DSH_PLATFORM_FORWARD_KEY",
        "PLATFORM_DATABASE_URL",
    ):
        monkeypatch.delenv(name, raising=False)
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("PLATFORM_DATABASE_URL", "postgresql://secret@127.0.0.1:1/secret")
    return node


def test_disabled_gateway_does_not_spawn(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _prepare(tmp_path, monkeypatch, PLATFORM_GATEWAY="off")

    def boom(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("spawn")

    monkeypatch.setattr("agent_platform_api.platform_gateway.subprocess.Popen", boom)
    assert main([]) == 1


def test_bad_callback_and_reused_key_do_not_spawn(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("spawn")

    monkeypatch.setattr("agent_platform_api.platform_gateway.subprocess.Popen", boom)
    _prepare(tmp_path, monkeypatch, PLATFORM_GATEWAY_CALLBACK="http://example.test/callback")
    assert main([]) == 1
    _prepare(tmp_path, monkeypatch, DSH_PLATFORM_FORWARD_KEY=CONTEXT)
    assert main([]) == 1


def test_child_environment_is_closed_and_flowable_stays_idle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    node = _prepare(tmp_path, monkeypatch)
    engine = LifecycleEngine()
    assert main([]) == 0
    assert engine.health_calls == 0
    captured = capsys.readouterr()
    assert captured.out == "gateway port=9\n"
    assert CONTEXT not in captured.out + captured.err
    assert "secret" not in captured.out + captured.err
    names = set((node.with_name("node.env")).read_text().splitlines())
    assert {"DSH_GATEWAY_CONTEXT_KEY", "DSH_PLATFORM_FORWARD_KEY"} <= names
    assert "PLATFORM_DATABASE_URL" not in names
    assert "PATH" not in names and "HOME" not in names
    source = Path(platform_gateway.__file__).read_text().lower()
    assert ".local" not in source and "flowable" not in source and "psycopg" not in source
    configuration = node.with_name("node.config")
    body = json.loads(configuration.read_text())
    assert body["callback_timeout_ms"] == 5000
    assert body["bindings"][0]["tool"] == "platform_query"
    assert int(node.with_name("node.mode").read_text()) == 0o600


@pytest.mark.parametrize("tls", [False, True])
def test_owned_localhost_endpoint_requires_unambiguous_loopback(
    monkeypatch: pytest.MonkeyPatch, tls: bool,
) -> None:
    monkeypatch.setattr(socket, "getaddrinfo", lambda *_args, **_kwargs: [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 12345)),
    ])
    assert localhost_endpoint(12345, tls=tls) == (
        "https://localhost:12345" if tls else "http://localhost:12345"
    )


def test_owned_localhost_endpoint_rejects_non_loopback_resolution(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(socket, "getaddrinfo", lambda *_args, **_kwargs: [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 12345)),
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.0.2.1", 12345)),
    ])
    with pytest.raises(AssertionError):
        localhost_endpoint(12345)


@pytest.mark.parametrize("ipv6_connected", [False, True])
def test_owned_localhost_endpoint_rejects_a_second_ipv6_listener(
    monkeypatch: pytest.MonkeyPatch, ipv6_connected: bool,
) -> None:
    from unittest.mock import MagicMock

    monkeypatch.setattr(socket, "getaddrinfo", lambda *_args, **_kwargs: [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 12345)),
        (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("::1", 12345, 0, 0)),
    ])
    probe = MagicMock()
    probe.__enter__.return_value = probe
    probe.connect_ex.return_value = 0 if ipv6_connected else 61
    monkeypatch.setattr(socket, "socket", lambda *_args: probe)
    if ipv6_connected:
        with pytest.raises(AssertionError, match="unowned IPv6 localhost listener"):
            localhost_endpoint(12345)
    else:
        assert localhost_endpoint(12345) == "http://localhost:12345"
    probe.connect_ex.assert_called_once_with(("::1", 12345))


@pytest.mark.integration
@pytest.mark.skipif(
    os.environ.get("T22_OWNED_INTEGRATION") != "1",
    reason="T22 owned Flowable opt-in required",
)
def test_owned_flowable_is_unchanged_by_gateway_start(
    gateway_factory: GatewayFactory, owned_gateway_flowable: OwnedWorkflow,
) -> None:
    flowable = owned_gateway_flowable
    flowable.verify()
    adapter_factory: Callable[[], Any] = flowable.adapter
    engine = adapter_factory()
    before = engine.health(str(uuid4()))
    assert before.error is None
    observed = assert_flowable_unchanged(gateway_factory, flowable)
    assert observed["status"] == "ok" and observed["runtime"] == "v24.13.0"
    assert observed["payload_sha256"] == gateway_factory.pinned.payload_sha
    assert observed["dsh_commit"] == gateway_factory.pinned.source_commit
    after = engine.health(str(uuid4()))
    assert after.error is None and after.engine_version == before.engine_version
    flowable.verify()
