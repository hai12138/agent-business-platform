"""Explicit opt-in: exact installed Gateway through the product CLI, never a private launcher."""

import hashlib
import json
import os
import select
import shutil
import signal
import socket
import subprocess
import sys
import tarfile
import time
from collections.abc import Callable, Iterator
from dataclasses import asdict, dataclass
from pathlib import Path
from threading import Event
from typing import Any
from uuid import uuid4

import pytest
from platform_gateway_test_callback import (
    CALLBACK_PATH,
    CONTEXT_KEY,
    CONTRACT,
    FORWARD_KEY,
    Callback,
    events,
    execution,
    health,
    post,
    synthetic_callback,
)
from tools.business_policy_owned_workflow import OwnedWorkflow, owned_workflow

ROOT = Path(__file__).resolve().parents[3]
# Existing approved macOS distribution: docs/tasks/V1-mac-resume-validation-20261008.md:67.
NODE_ARCHIVE_SHA = "d595961e563fcae057d4a0fb992f175a54d97fcc4a14dc2d474d92ddeea3b9f8"


def require_opt_in() -> None:
    if os.environ.get("T22_OWNED_INTEGRATION") != "1":
        pytest.skip("T22_OWNED_INTEGRATION=1 required for owned real Gateway/Flowable")


def configured_file(name: str) -> Path:
    configured = os.environ.get(name)
    assert configured, f"Explicit {name} required; no fallback to an existing service"
    path = Path(configured)
    assert path.is_absolute() and path.is_file()
    return path.resolve(strict=True)


@dataclass(frozen=True)
class PinnedGateway:
    node: Path
    artifact: Path
    payload_sha: str
    dsh_version: str
    source_commit: str


@pytest.fixture(scope="session")
def pinned_gateway(
    tmp_path_factory: pytest.TempPathFactory,
    record_testsuite_property: Callable[[str, object], None],
) -> PinnedGateway:
    require_opt_in()
    node, node_archive, archive = (configured_file(name) for name in (
        "T22_GATEWAY_NODE", "T22_NODE_ARCHIVE", "T22_GATEWAY_ARCHIVE"
    ))
    assert hashlib.sha256(node_archive.read_bytes()).hexdigest() == NODE_ARCHIVE_SHA
    with tarfile.open(node_archive) as source:
        member = source.extractfile("node-v24.13.0-darwin-arm64/bin/node")
        assert member is not None and member.read() == node.read_bytes()
    runtime = subprocess.run(
        [str(node), "-p", "[process.version,process.platform,process.arch].join(':')"],
        env={}, capture_output=True, text=True, timeout=5, check=True,
    )
    assert runtime.stdout.strip() == "v24.13.0:darwin:arm64"
    lock = json.loads((ROOT / "services/dsh-gateway/forwarding/artifact.lock.json").read_bytes())
    assert hashlib.sha256(archive.read_bytes()).hexdigest() == lock["sha256"]
    installed = tmp_path_factory.mktemp("t22-pinned") / "installed"
    subprocess.run(
        [sys.executable, "-B", str(ROOT / "services/dsh-gateway/install.py"),
         "--artifact", str(archive), "--sha256", lock["sha256"], "--output", str(installed)],
        env={"PYTHONDONTWRITEBYTECODE": "1"}, capture_output=True, timeout=10, check=True,
    )
    manifest = (installed / "contents.sha256.json").read_bytes()
    assert hashlib.sha256(manifest).hexdigest() == lock["payload_sha256"]
    provenance = json.loads((installed / "provenance.json").read_bytes())
    assert provenance["gateway_version"] == lock["gateway_version"] == "1.1.0"
    assert provenance["source_commit"] == lock["source_commit"]
    assert provenance["dsh_version"] == lock["source_tag"].removeprefix("dsh-v")
    assert provenance["runtime"] == "node@24.13.0" and provenance["core_clean"] is True
    record_testsuite_property("t22_pinned_inputs", json.dumps({
        "archive_sha256": lock["sha256"], "payload_sha256": lock["payload_sha256"],
        "node_sha256": hashlib.sha256(node.read_bytes()).hexdigest(),
        "node_archive_sha256": NODE_ARCHIVE_SHA, "runtime": runtime.stdout.strip(),
        "contract": CONTRACT, "dsh_version": provenance["dsh_version"],
        "source_commit": lock["source_commit"],
    }))
    return PinnedGateway(node, installed / "gateway.mjs", lock["payload_sha256"],
                         provenance["dsh_version"], lock["source_commit"])


def wait_until(predicate: Callable[[], bool], timeout: float = 5) -> None:
    deadline = time.monotonic() + timeout
    while not predicate():
        assert time.monotonic() < deadline, "owned process/socket did not stop within deadline"
        Event().wait(0.02)


def process_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False


def localhost_endpoint(port: int, *, tls: bool = False) -> str:
    """Use localhost without accidentally reaching a different IPv6 listener.

    These owned processes bind IPv4 explicitly. A separate process can occupy the
    same numeric port on ::1, which urllib may try first. Refuse that ambiguity
    before making an HTTP request; ownership checks still verify the IPv4 process.
    """
    assert 0 < port < 65536
    addresses = {(family, address[0]) for family, _, _, _, address in socket.getaddrinfo(
        "localhost", port, type=socket.SOCK_STREAM,
    )}
    assert (socket.AF_INET, "127.0.0.1") in addresses
    assert addresses <= {(socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")}
    if (socket.AF_INET6, "::1") in addresses:
        with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as probe:
            probe.settimeout(0.1)
            assert probe.connect_ex(("::1", port)) != 0, "unowned IPv6 localhost listener"
    return f"{'https' if tls else 'http'}://localhost:{port}"


class GatewayProcess:
    def __init__(self, environment: dict[str, str], pinned: PinnedGateway) -> None:
        self.pinned, self.node_pid, self.port = pinned, 0, 0
        self.state = environment["PLATFORM_GATEWAY_STATE"]
        self.node_command, self.node_observation = "", "not_observed"
        self.process = subprocess.Popen(
            [sys.executable, "-B", "-m", "agent_platform_api.platform_gateway"],
            cwd=ROOT, env=environment, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )

    @property
    def endpoint(self) -> str:
        assert self.port
        return localhost_endpoint(self.port)

    def node_identity(self, pid: int) -> tuple[int, int, str] | None:
        ps = shutil.which("ps")
        assert ps is not None
        observed = subprocess.run(
            [ps, "-p", str(pid), "-o", "ppid=,pgid=,command="],
            capture_output=True, text=True, timeout=2, check=False,
        )
        if observed.returncode == 1 and not observed.stdout.strip():
            return None
        assert observed.returncode == 0
        parent, group, command = observed.stdout.strip().split(maxsplit=2)
        return int(parent), int(group), command

    def snapshot_node(self) -> None:
        if self.process.poll() is not None:
            return  # A missing ownership observation is unknown, never proof of child exit.
        pgrep = shutil.which("pgrep")
        assert pgrep is not None
        observed = subprocess.run(
            [pgrep, "-P", str(self.process.pid)],
            capture_output=True, text=True, timeout=2, check=False,
        )
        assert observed.returncode in (0, 1)
        children = observed.stdout.split()
        if not children:
            return
        self.node_observation = "ownership_unproven"
        assert len(children) == 1
        pid = int(children[0])
        identity = self.node_identity(pid)
        if identity is None:
            return
        parent, group, command = identity
        prefix = f"{self.pinned.node} {self.pinned.artifact} 0 {self.state}/.launcher-"
        if (parent != self.process.pid or group != pid or not command.startswith(prefix)
                or not command.endswith(f"/gateway.json {self.state}")):
            return  # Pre-exec/transient or unrecognized child; never signal it by assumption.
        assert self.node_pid in (0, pid)
        self.node_pid, self.node_command, self.node_observation = pid, command, "owned"

    def ready(self) -> None:
        self.snapshot_node()
        assert self.process.stdout is not None
        data, deadline = b"", time.monotonic() + 10
        while not data.endswith(b"\n"):
            remaining = deadline - time.monotonic()
            assert remaining > 0 and select.select([self.process.stdout], [], [], remaining)[0]
            chunk = os.read(self.process.stdout.fileno(), 256)
            assert chunk, "product Gateway CLI exited before announcing readiness"
            data += chunk
            assert len(data) < 1024
        assert data.startswith(b"gateway port=") and data.count(b"\n") == 1
        self.port = int(data.removeprefix(b"gateway port=").strip())
        self.snapshot_node()
        assert self.node_pid and self.node_observation == "owned"
        observed = health(self.endpoint)
        assert observed["contract"] == CONTRACT
        assert observed["dsh_version"] == self.pinned.dsh_version
        assert observed["dsh_commit"] == self.pinned.source_commit
        assert observed["status"] == "ok" and observed["gateway_version"] == "1.1.0"
        assert observed["runtime"] == "v24.13.0"
        assert observed["payload_sha256"] == self.pinned.payload_sha
        assert observed["streaming"] == "lifecycle"

    def port_closed(self) -> bool:
        with socket.socket() as probe:
            probe.settimeout(0.1)
            return probe.connect_ex(("127.0.0.1", self.port)) != 0

    def stop(self, sig: int = signal.SIGTERM) -> None:
        self.process.send_signal(sig)
        assert self.process.wait(timeout=10) == 0
        wait_until(lambda: not process_alive(self.node_pid))
        wait_until(self.port_closed)

    def interrupt_node(self) -> None:
        assert self.node_pid and self.process.poll() is None
        os.kill(self.node_pid, signal.SIGKILL)  # Only the exact child discovered under our wrapper.
        assert self.process.wait(timeout=10) == 1
        wait_until(lambda: not process_alive(self.node_pid))
        wait_until(self.port_closed)

    def close(self) -> None:
        observation_error = None
        try:
            self.snapshot_node()  # Preserve exact owned identity before ending the wrapper.
        except Exception as error:
            observation_error = error
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=2)
        if self.node_pid and process_alive(self.node_pid):
            identity = self.node_identity(self.node_pid)
            if identity is not None:
                assert identity[1:] == (self.node_pid, self.node_command)
                os.kill(self.node_pid, signal.SIGKILL)
            wait_until(lambda: not process_alive(self.node_pid))
        out, err = self.process.communicate(timeout=2)
        assert CONTEXT_KEY.encode() not in out + err and FORWARD_KEY.encode() not in out + err
        assert err == b""
        if observation_error is not None:
            raise observation_error


class GatewayFactory:
    def __init__(self, pinned: PinnedGateway, directory: Path, callback: Callback) -> None:
        self.pinned, self.directory, self.callback = pinned, directory, callback
        self.processes: list[GatewayProcess] = []
        state = directory / "state"
        state.mkdir(mode=0o700)
        bindings = directory / "bindings.json"
        bindings.write_text(json.dumps([{
            "capability_id": f"test.{mode}", "capability_version": "1",
            "mode": mode, "tool": f"platform_{mode}",
        } for mode in ("query", "action")]))
        self.environment = {
            "PYTHONPATH": str(ROOT / "apps/api"), "PYTHONDONTWRITEBYTECODE": "1",
            "PLATFORM_GATEWAY": "enabled", "PLATFORM_GATEWAY_NODE": str(pinned.node),
            "PLATFORM_GATEWAY_ARTIFACT": str(pinned.artifact), "PLATFORM_GATEWAY_STATE": str(state),
            "PLATFORM_GATEWAY_BINDINGS": str(bindings),
            "PLATFORM_GATEWAY_CALLBACK": callback.endpoint + CALLBACK_PATH,
            "DSH_GATEWAY_CONTEXT_KEY": CONTEXT_KEY, "DSH_PLATFORM_FORWARD_KEY": FORWARD_KEY,
        }

    def start(self) -> GatewayProcess:
        target = GatewayProcess(self.environment, self.pinned)
        self.processes.append(target)
        try:
            target.ready()
        except BaseException:
            target.close()  # Cleanup also handles failure before stdout/health is ready.
            raise
        return target

    def reject_concurrent(self) -> None:
        target = GatewayProcess(self.environment, self.pinned)
        self.processes.append(target)
        output, error = target.process.communicate(timeout=10)
        assert target.process.returncode == 1
        assert output == b"FAIL: platform gateway unavailable\n" and error == b""


@pytest.fixture
def gateway_factory(
    pinned_gateway: PinnedGateway, tmp_path: Path, request: pytest.FixtureRequest,
) -> Iterator[GatewayFactory]:
    with synthetic_callback() as callback:
        factory = GatewayFactory(pinned_gateway, tmp_path, callback)
        try:
            yield factory
        finally:
            callback.release.set()
            failures: list[Exception] = []
            try:
                for process in reversed(factory.processes):
                    try:
                        process.close()
                    except Exception as error:
                        failures.append(error)
            finally:
                request.node.user_properties.append(("t22_owned_processes", json.dumps([
                    {"wrapper": item.process.pid, "node": item.node_pid, "port": item.port,
                     "exit": item.process.poll(),
                     "node_observation": item.node_observation,
                     "node_stopped": (not process_alive(item.node_pid)
                                      if item.node_pid and item.node_observation == "owned"
                                      else None)}
                    for item in factory.processes
                ])))
            assert failures == [], "owned Gateway process cleanup failed"


@pytest.fixture(scope="session")
def owned_gateway_flowable(
    record_testsuite_property: Callable[[str, object], None],
) -> Iterator[OwnedWorkflow]:
    require_opt_in()
    with owned_workflow() as target:
        record_testsuite_property("t22_owned_workflow", json.dumps(asdict(target)))
        yield target
    record_testsuite_property("t22_owned_workflow_cleanup", "complete")


def assert_flowable_unchanged(
    factory: GatewayFactory, flowable: OwnedWorkflow,
) -> dict[str, Any]:
    flowable.verify()
    adapter_factory: Callable[[], Any] = flowable.adapter
    engine = adapter_factory()
    before = engine.health(str(uuid4()))
    assert before.error is None
    gateway = factory.start()
    observed = health(gateway.endpoint)
    status, payload = post(gateway.endpoint, execution())
    assert status == 200 and events(payload)[-1]["result"]["status"] == "success"
    assert factory.callback.count() == 1
    gateway.stop()
    after = engine.health(str(uuid4()))
    assert after.error is None and after.engine_version == before.engine_version
    flowable.verify()
    return observed
