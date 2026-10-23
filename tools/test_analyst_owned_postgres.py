"""All Docker/DB calls are replaced; these tests create no containers or connections."""

import json
import os
import socket
import stat
import subprocess
import time
from copy import deepcopy
from dataclasses import asdict, replace
from pathlib import Path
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
        return SimpleNamespace(returncode=0, stdout=state.identifier if args[0] in ("stop", "restart")
                               else json.dumps(output))

    monkeypatch.setattr(pg, "_random_loopback_port", lambda: 49199)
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
    assert {"--rm", "--pull=never", "--platform=linux/arm64", "127.0.0.1:49199:5432"} <= set(run)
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


def test_private_roundtrip_read_is_pure_load_proves_and_write_is_exclusive(
    fake: SimpleNamespace, tmp_path: Path,
) -> None:
    path = tmp_path / "target.json"
    with pg.owned_postgres() as target:
        pg.write_owned_postgres(path, target)
        before = len(fake.calls)
        assert pg.read_owned_metadata(path) == asdict(target)
        assert len(fake.calls) == before
        assert pg.load_owned_postgres(path) == target and len(fake.calls) == before + 1
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
        saved = path.read_bytes()
        assert set(json.loads(saved)) == {
            "endpoint", "container_id", "name", "owner", "image_id", "port", "volume",
        }
        with pytest.raises(FileExistsError):
            pg.write_owned_postgres(path, target)
        assert path.read_bytes() == saved
        fake.mutate = lambda data: data.update(owner="d" * 32)
        with pytest.raises(ValueError, match="ownership_unproven"):
            pg.load_owned_postgres(path)
        fake.mutate = lambda data: None


@pytest.mark.parametrize("path", [Path("relative.json"), Path("/synthetic/../target.json")])
def test_metadata_path_must_be_absolute_without_parent_traversal(
    fake: SimpleNamespace, path: Path,
) -> None:
    with pytest.raises(ValueError, match="absolute_metadata_path_required"):
        pg.load_owned_postgres(path)
    assert not fake.calls and not fake.connect.called


@pytest.mark.parametrize("field,value", [
    ("extra", "forbidden"), ("owner", None), ("owner", "short"), ("container_id", "other"),
    ("name", "other"), ("image_id", "other"), ("volume", "other"), ("port", True),
    ("port", "49199"), ("port", 1023), ("port", 65536),
    *[("port", port) for port in (55432, 55433, 55434)],
    ("endpoint", "tcp://127.0.0.1:2375"), ("endpoint", "unix://host/path"),
    ("endpoint", "unix:relative"), ("endpoint", "unix:///path?query"), ("endpoint", 3),
])
def test_metadata_closed_structure_before_any_docker(
    fake: SimpleNamespace, tmp_path: Path, field: str, value: Any,
) -> None:
    with pg.owned_postgres() as target:
        data = asdict(target)
    data[field] = value
    path = tmp_path / "target.json"
    path.write_text(json.dumps(data))
    path.chmod(0o600)
    before = len(fake.calls)
    with pytest.raises(ValueError):
        pg.load_owned_postgres(path)
    assert len(fake.calls) == before


@pytest.mark.parametrize("fault", [
    "missing", "duplicate", "oversize", "mode", "hardlink", "file_symlink",
    "parent_symlink", "parent_mode", "parent_uid", "file_uid", "directory", "fifo",
])
def test_private_metadata_boundary_rejects_before_docker(
    fake: SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str,
) -> None:
    path = tmp_path / "target.json"
    with pg.owned_postgres() as target:
        pg.write_owned_postgres(path, target)
    if fault in ("missing", "duplicate", "oversize"):
        data = asdict(target)
        del data["owner"]
        path.write_text(json.dumps(data) if fault == "missing" else (
            '{"port":1,"port":2}' if fault == "duplicate" else " " * 4097
        ))
    elif fault == "mode":
        path.chmod(0o644)
    elif fault == "hardlink":
        os.link(path, tmp_path / "second.json")
    elif fault in ("file_symlink", "directory", "fifo"):
        path.rename(tmp_path / "saved.json")
        if fault == "file_symlink":
            path.symlink_to(tmp_path / "saved.json")
        elif fault == "directory":
            path.mkdir(mode=0o600)
        else:
            os.mkfifo(path, 0o600)
    elif fault == "parent_symlink":
        link = tmp_path / "linked"
        link.symlink_to(tmp_path, target_is_directory=True)
        path = link / path.name
    elif fault == "parent_mode":
        tmp_path.chmod(0o755)
    elif fault == "parent_uid":
        uid = os.getuid()
        monkeypatch.setattr(os, "getuid", lambda: uid + 1)
    else:
        original = os.fstat
        def foreign_file(descriptor: int) -> Any:
            info = original(descriptor)
            return SimpleNamespace(st_mode=info.st_mode, st_uid=info.st_uid + 1,
                                   st_nlink=info.st_nlink, st_size=info.st_size) if (
                stat.S_ISREG(info.st_mode)
            ) else info
        monkeypatch.setattr(os, "fstat", foreign_file)
    before = len(fake.calls)
    with pytest.raises((ValueError, OSError)):
        pg.load_owned_postgres(path)
    assert len(fake.calls) == before


def test_restart_exact_target_preserves_data_and_fresh_gate(
    fake: SimpleNamespace, tmp_path: Path,
) -> None:
    with pg.owned_postgres() as target:
        fake.row = (pg.USER, pg.USER, True)
        target.restart()
        assert [command[-2:] for command, _ in fake.calls if "restart" in command] == [
            ["restart", target.container_id],
        ]
        with pytest.raises(ValueError, match="fresh_database_required"):
            target.ready()
        fake.row = ("wrong", pg.USER, True)
        with pytest.raises(ValueError, match="fresh_database_required"):
            target.ready(fresh=False)
        with pytest.raises(ValueError, match="metadata_too_large"):
            pg.write_owned_postgres(tmp_path / "large.json", replace(target, endpoint="unix:///" + "a" * 4096))
        assert not (tmp_path / "large.json").exists()


@pytest.mark.parametrize("stage", ["before", "after", "reply"])
def test_restart_refuses_changed_binding_and_unproven_reply(
    fake: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, stage: str,
) -> None:
    with pg.owned_postgres() as target:
        original = pg._docker
        def docker(endpoint: str, *arguments: str) -> str:
            result = original(endpoint, *arguments)
            if arguments[0] == "restart":
                if stage == "reply":
                    return "unknown"
                fake.data["mounts"][0]["Name"] = "d" * 64
            return result
        with monkeypatch.context() as patch:
            patch.setattr(pg, "_docker", docker)
            if stage == "before":
                fake.data["mounts"][0]["Name"] = "d" * 64
            fake.connect.reset_mock()
            with pytest.raises((ValueError, RuntimeError)):
                target.restart()
            assert not fake.connect.called
            assert any("restart" in command for command, _ in fake.calls) == (stage != "before")
        fake.data["mounts"][0]["Name"] = "c" * 64


@pytest.mark.parametrize("port", [49199, 1023, 65536, 55432, 55433, 55434])
def test_random_port_is_loopback_only_and_excludes_existing_targets(
    monkeypatch: pytest.MonkeyPatch, port: int,
) -> None:
    channel = MagicMock()
    channel.__enter__.return_value = channel
    channel.getsockname.return_value = ("127.0.0.1", port)
    factory = MagicMock(return_value=channel)
    monkeypatch.setattr(socket, "socket", factory)
    if port == 49199:
        assert pg._random_loopback_port() == port
    else:
        with pytest.raises(ValueError, match="port_not_allowed"):
            pg._random_loopback_port()
    factory.assert_called_once_with(socket.AF_INET, socket.SOCK_STREAM)
    channel.bind.assert_called_once_with(("127.0.0.1", 0))
    channel.__exit__.assert_called_once()


def test_different_initial_port_is_rejected_before_connect_or_cleanup(fake: SimpleNamespace) -> None:
    fake.data["ports"]["5432/tcp"][0]["HostPort"] = "49200"
    with pytest.raises(ValueError, match="initial_port_changed"), pg.owned_postgres():
        pass
    assert not fake.connect.called and not any("stop" in c for c, _ in fake.calls)
