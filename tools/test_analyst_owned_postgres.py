"""All Docker/DB calls are replaced; these tests create no containers or connections."""

import json
import os
import subprocess
import time
from copy import deepcopy
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict

from tools import analyst_owned_postgres as pg


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    monkeypatch.setattr(os, "environ", {"PATH": "/synthetic/bin", "HOME": "/synthetic"})
    state = SimpleNamespace(endpoint="unix:///synthetic/docker.sock", calls=[], row=(pg.USER, pg.USER,
                            False), mutate=lambda data: None, run_error=None, run_status=0,
                            identifier="a" * 64)
    state.data = {"id": state.identifier, "image": "sha256:" + "b" * 64, "reference": pg.IMAGE,
                  "remove": True, "ports": {"5432/tcp": [{"HostIp": "127.0.0.1", "HostPort": "49199"}]},
                  "mounts": [{"Name": "c" * 64, "Type": "volume", "Destination": pg.DATA,
                              "Driver": "local", "RW": True}]}

    def run(command: list[str], **kwargs: Any) -> SimpleNamespace:
        state.calls.append((command, kwargs))
        args = command[3:] if command[1] == "--host" else command[1:]
        output: Any = state.endpoint
        if args[0] == "image":
            output = [state.data["image"], "linux", "arm64", {pg.DATA: {}}]
        if args[0] == "run":
            if state.run_error:
                raise state.run_error
            state.data.update(name="/" + args[args.index("--name") + 1],
                              owner=args[args.index("--label") + 1].split("=", 1)[1])
            return SimpleNamespace(returncode=state.run_status, stdout=state.identifier)
        if args[0] == "inspect":
            output = deepcopy(state.data)
            state.mutate(output)
        return SimpleNamespace(returncode=0, stdout=state.identifier if args[0] == "stop"
                               else json.dumps(output))

    state.connect = MagicMock()
    state.connect.return_value.__enter__.return_value.execute.return_value.fetchone.side_effect = (
        lambda: state.row
    )
    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(psycopg, "connect", state.connect)
    return state


def test_fresh_pinned_loopback_anonymous_volume_and_exact_cleanup(fake: SimpleNamespace) -> None:
    with pg.owned_postgres() as owned:
        dsn = conninfo_to_dict(owned.dsn)
        assert (dsn["host"], dsn["hostaddr"], dsn["port"], dsn["user"], dsn["dbname"]) == (
            "127.0.0.1", "127.0.0.1", "49199", pg.USER, pg.USER,
        )
        assert owned.volume == "c" * 64 and len(owned.owner) == 32
    run = next(command for command, _ in fake.calls if "run" in command)
    assert {"--rm", "--pull=never", "--platform=linux/arm64", "127.0.0.1::5432"} <= set(run)
    assert run[run.index("--mount") + 1] == "type=volume,destination=" + pg.DATA
    assert run[-1] == pg.IMAGE and fake.calls[-1][0][-2:] == ["stop", "a" * 64]
    assert all(command[1:3] == ["--host", fake.endpoint] for command, _ in fake.calls[1:])
    assert all(options["env"] == {"PATH": "/synthetic/bin", "HOME": "/synthetic"}
               for _, options in fake.calls)


@pytest.mark.parametrize("key", ["PGHOST", "PLATFORM_DATABASE_URL", "MODEL_API_KEY", "DOCKER_HOST"])
def test_inherited_target_rejected_before_io(fake: SimpleNamespace, key: str) -> None:
    os.environ[key] = "synthetic-forbidden"
    with pytest.raises(ValueError), pg.owned_postgres():
        pass
    assert not fake.calls and not fake.connect.called


@pytest.mark.parametrize("endpoint", ["tcp://127.0.0.1:2375", "ssh://host", "unix://relative"])
def test_remote_or_relative_endpoint_rejected(fake: SimpleNamespace, endpoint: str) -> None:
    fake.endpoint = endpoint
    with pytest.raises(ValueError), pg.owned_postgres():
        pass
    assert len(fake.calls) == 1 and not fake.connect.called


@pytest.mark.parametrize("path,value", [
    (("id",), "d" * 64), (("name",), "/other"), (("owner",), "other"),
    (("image",), "sha256:" + "e" * 64), (("reference",), "other"), (("remove",), False),
    (("ports", "5432/tcp", 0, "HostIp"), "0.0.0.0"),
    *[(("ports", "5432/tcp", 0, "HostPort"), str(port)) for port in (55432, 55433, 55434)],
    (("ports",), {}), (("mounts",), []), (("mounts", 0, "Type"), "bind"),
    (("ports", "5432/tcp"), [{"HostIp": "127.0.0.1", "HostPort": "49199"}] * 2),
    (("mounts",), [{"Name": "c" * 64}] * 2),
    (("mounts", 0, "Destination"), "/other"), (("mounts", 0, "Name"), "existing-volume"),
    (("mounts", 0, "RW"), False), (("mounts", 0, "Driver"), "remote"),
])
def test_unproved_initial_binding_never_connects_or_cleans(
    fake: SimpleNamespace, path: tuple[Any, ...], value: Any,
) -> None:
    def mutate(data: Any) -> None:
        for key in path[:-1]:
            data = data[key]
        data[path[-1]] = value
    fake.mutate = mutate
    with pytest.raises(ValueError), pg.owned_postgres():
        pass
    assert not fake.connect.called and not any("stop" in c for c, _ in fake.calls)


@pytest.mark.parametrize("failure", [
    "body", "database", "changed", "unknown", "timeout", "id", "denied",
])
def test_failures_only_cleanup_after_exact_proof(
    fake: SimpleNamespace, failure: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    if failure == "database":
        fake.row = ("wrong", pg.USER, False)
    if failure == "unknown":
        fake.run_error = subprocess.TimeoutExpired("synthetic-docker", 30)
    if failure == "timeout":
        fake.connect.side_effect = psycopg.OperationalError("synthetic unavailable")
        monkeypatch.setattr(time, "monotonic", iter([0, 31]).__next__)
    if failure == "id":
        fake.identifier = "unproven"
    if failure == "denied":
        fake.run_status = 1
    expected = {"database": ValueError, "timeout": TimeoutError,
                "unknown": subprocess.TimeoutExpired, "changed": ValueError}.get(failure, RuntimeError)
    match = {"database": "fresh_database_required", "timeout": "readiness_timeout"}.get(failure)
    with pytest.raises(expected, match=match), pg.owned_postgres():
        if failure == "changed":
            fake.data["mounts"][0]["Name"] = "d" * 64
        elif failure == "body":
            raise RuntimeError("synthetic body failure")
        else:
            pytest.fail("invalid creation or database must never reach the consumer")
    assert any("stop" in c for c, _ in fake.calls) == (failure in {"body", "database", "timeout"})
    if failure in {"unknown", "id", "denied"}:
        assert not fake.connect.called and not any("--type=container" in c for c, _ in fake.calls)
