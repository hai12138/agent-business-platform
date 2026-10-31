"""Real product processes on fresh owned databases; no inherited service targets.

The Gateway callback is a named synthetic transport and receives no executions. API,
authorization, worker, health CLI, pinned Gateway and public Flowable adapter remain real.
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import signal
import socket
import ssl
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Event
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import HTTPSHandler, ProxyHandler, build_opener

import psycopg
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from platform_gateway_owned_fixtures import (
    GatewayFactory,
    GatewayProcess,
    PinnedGateway,
    localhost_endpoint,
    process_alive,
)
from platform_gateway_test_callback import synthetic_callback
from psycopg import sql
from tools.analyst_owned_postgres import OwnedPg, _docker, closed_environment, owned_postgres
from tools.business_policy_owned_workflow import OwnedWorkflow, owned_workflow
from tools.local_acceptance.migrate import migration_plan

from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository

ROOT = Path(__file__).resolve().parents[3]


def require_opt_in() -> None:
    if os.environ.get("T24_OWNED_INTEGRATION") != "1":
        pytest.skip("T24_OWNED_INTEGRATION=1 required for fresh owned process integration")


def wait_for(predicate: Callable[[], bool], timeout: float = 10) -> None:
    deadline = time.monotonic() + timeout
    while not predicate():
        assert time.monotonic() < deadline, "owned process observation timed out"
        Event().wait(0.05)


def port_closed(port: int) -> bool:
    with socket.socket() as probe:
        probe.settimeout(0.1)
        return probe.connect_ex(("127.0.0.1", port)) != 0


def pg_removed(pg: OwnedPg) -> dict[str, bool]:
    # Docker stop can return before --rm finishes removing the anonymous volume.
    # Observe only this owned identity for a bounded interval; never issue extra cleanup.
    deadline = time.monotonic() + 10
    while True:
        removed = {
            "container_removed": pg.container_id not in _docker(
                pg.endpoint, "ps", "-aq", "--no-trunc"
            ).splitlines(),
            "volume_removed": pg.volume not in _docker(
                pg.endpoint, "volume", "ls", "-q"
            ).splitlines(),
            "port_closed": port_closed(pg.port),
        }
        if all(removed.values()) or time.monotonic() >= deadline:
            return removed  # Callers retain the strict all-removed assertion and evidence.
        Event().wait(0.05)


@pytest.fixture(scope="module")
def health_flowable(
    record_testsuite_property: Callable[[str, object], None],
) -> Iterator[OwnedWorkflow]:
    require_opt_in()
    target = None
    try:
        with owned_workflow() as target:
            record_testsuite_property("t24_owned_flowable", json.dumps(asdict(target)))
            yield target
    finally:
        if target is not None:
            removed = {
                **pg_removed(target.database),
                "flowable_removed": target.container not in _docker(
                    target.database.endpoint, "ps", "-aq", "--no-trunc"
                ).splitlines(),
                "network_removed": target.network not in _docker(
                    target.database.endpoint, "network", "ls", "-q", "--no-trunc"
                ).splitlines(),
                "flowable_port_closed": port_closed(target.port),
            }
            record_testsuite_property("t24_owned_flowable_cleanup", json.dumps(removed))
            assert all(removed.values()), "owned Flowable resources were not all removed"


def tls_files(directory: Path) -> tuple[Path, Path]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "T24 owned loopback")])
    now = datetime.now(UTC)
    certificate = (
        x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
        .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(minutes=1))
        .not_valid_after(now + timedelta(hours=1))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(x509.SubjectAlternativeName([
            x509.IPAddress(ipaddress.ip_address("127.0.0.1")), x509.DNSName("localhost"),
        ]), critical=False).sign(key, hashes.SHA256())
    )
    cert_path, key_path = directory / "loopback-ca.pem", directory / "loopback-key.pem"
    cert_path.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    descriptor = os.open(key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(key.private_bytes(serialization.Encoding.PEM,
                                      serialization.PrivateFormat.PKCS8,
                                      serialization.NoEncryption()))
    return cert_path, key_path


class OwnedProcess:
    def __init__(
        self, module: str, args: list[str], environment: dict[str, str], *,
        descriptors: tuple[int, ...] = (), port: int = 0,
    ) -> None:
        self.module, self.port, self.stopped = module, port, False
        self.output: tuple[str, str] | None = None
        self.process = subprocess.Popen(
            [sys.executable, "-B", "-m", module, *args], cwd=ROOT, env=environment,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, pass_fds=descriptors,
        )

    def pause(self) -> None:
        assert self.process.poll() is None
        self.process.send_signal(signal.SIGSTOP)
        self.stopped = True

        def suspended() -> bool:
            observed = subprocess.run(
                ["ps", "-p", str(self.process.pid), "-o", "state="],
                env=closed_environment(), capture_output=True, text=True, timeout=2,
            )
            assert observed.returncode == 0
            return observed.stdout.strip().startswith("T")

        wait_for(suspended)

    def resume(self) -> None:
        assert self.process.poll() is None
        self.process.send_signal(signal.SIGCONT)
        self.stopped = False

    def close(self) -> None:
        if self.process.poll() is None:
            if self.stopped:
                self.resume()
            self.process.terminate()
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=3)
        self.output = self.process.communicate(timeout=3)
        if self.port:
            wait_for(lambda: port_closed(self.port))
        assert self.process.returncode in (0, -signal.SIGTERM), "unexpected product process failure"
        assert "synthetic-test-only" not in "".join(self.output)
        assert not self.output[1], "product process wrote unexpected stderr"

    def evidence(self) -> dict[str, object]:
        return {"module": self.module, "pid": self.process.pid, "port": self.port,
                "exit": self.process.poll(), "port_closed": not self.port or port_closed(self.port)}


class HealthStack:
    def __init__(
        self, pg: OwnedPg, directory: Path, gateway_factory: GatewayFactory,
    ) -> None:
        self.pg, self.directory, self.gateway_factory = pg, directory, gateway_factory
        self.dsn = pg.dsn
        self.worker_status = directory / "worker.json"
        self.gateway_status = directory / "gateway.json"
        self.cert, self.key = tls_files(directory)
        self.processes: list[OwnedProcess] = []
        self.health_observations: list[dict[str, object]] = []
        self.cleanup_errors: list[Exception] = []
        self.environment = {
            **closed_environment(), "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONPATH": str(ROOT / "apps/api"), "PLATFORM_DATABASE_URL": self.dsn,
            "PLATFORM_AUTHORIZATION_ENVIRONMENT": "TEST",
            "KEYCLOAK_ISSUER": "https://http.example.test", "KEYCLOAK_AUDIENCE": "t24-synthetic",
            "KEYCLOAK_INTROSPECTION_CLIENT_ID": "t24-test",
            "KEYCLOAK_INTROSPECTION_CLIENT_SECRET": "synthetic-test-only",
        }
        self.gateway_factory.environment["PLATFORM_GATEWAY_STATUS"] = str(self.gateway_status)

    def start_api(self) -> OwnedProcess:
        # Uvicorn receives our already-bound loopback socket; no port discovery/target reuse.
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen(128)
            port = listener.getsockname()[1]
            target = OwnedProcess("uvicorn", [
                "agent_platform_api.main:app", "--fd", str(listener.fileno()),
                "--ssl-certfile", str(self.cert), "--ssl-keyfile", str(self.key),
                "--no-access-log", "--log-level", "error",
            ], self.environment, descriptors=(listener.fileno(),), port=port)
        self.processes.append(target)
        self.api = target
        wait_for(self.api_ready)
        return target

    def request(self, path: str) -> tuple[int, dict[str, Any]]:
        context = ssl.create_default_context(cafile=str(self.cert))
        opener = build_opener(ProxyHandler({}), HTTPSHandler(context=context))
        url = localhost_endpoint(self.api.port, tls=True) + path
        try:
            with opener.open(url, timeout=2) as response:
                return response.status, json.loads(response.read(4096))
        except HTTPError as error:
            with error:
                return error.code, json.loads(error.read(4096))

    def api_ready(self) -> bool:
        assert self.api.process.poll() is None, "real production API exited before readiness"
        try:
            return self.request("/health") == (200, {"status": "ok", "phase": "S0"})
        except (OSError, URLError):
            return False

    def start_worker(self) -> OwnedProcess:
        target = OwnedProcess("agent_platform_api.platform_worker", ["--poll", "--limit", "1"], {
            **self.environment, "PLATFORM_WORKER": "enabled",
            "PLATFORM_WORKER_STATUS": str(self.worker_status),
        })
        self.processes.append(target)
        self.worker = target

        def ready() -> bool:
            assert target.process.poll() is None, "real platform worker exited before readiness"
            body = self.worker_body()
            return body.get("pid") == target.process.pid and body.get("alive") is True

        wait_for(ready)
        return target

    def worker_body(self) -> dict[str, Any]:
        try:
            value = json.loads(self.worker_status.read_text())
            assert isinstance(value, dict)
            return value
        except (OSError, ValueError):
            return {}

    def start_gateway(self) -> GatewayProcess:
        target = self.gateway_factory.start()
        self.gateway = target

        def current() -> bool:
            try:
                return json.loads(self.gateway_status.read_text())["pid"] == target.node_pid
            except (OSError, ValueError, KeyError):
                return False

        wait_for(current)
        return target

    def health(self, *, gateway_enabled: bool = True) -> tuple[int, dict[str, str]]:
        environment = {
            **closed_environment(), "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONPATH": str(ROOT / "apps/api"), "SSL_CERT_FILE": str(self.cert),
            "PLATFORM_HEALTH_API": localhost_endpoint(self.api.port, tls=True) + "/health",
            "PLATFORM_WORKER_STATUS": str(self.worker_status),
            "PLATFORM_GATEWAY_STATUS": str(self.gateway_status),
        }
        if gateway_enabled:
            environment["PLATFORM_GATEWAY"] = "enabled"
        result = subprocess.run(
            [sys.executable, "-B", "-m", "agent_platform_api.platform_health"], cwd=ROOT,
            env=environment, capture_output=True, text=True, timeout=10,
        )
        assert result.returncode in (0, 1) and result.stderr == ""
        assert self.dsn not in result.stdout and "synthetic-test-only" not in result.stdout
        lines = dict(line.split(" ", 1) for line in result.stdout.splitlines())
        assert set(lines) == {"api", "worker", "ready", *(["gateway"] if gateway_enabled else [])}
        self.health_observations.append({"exit": result.returncode, "output": result.stdout})
        return result.returncode, lines

    def facts(self) -> dict[str, tuple[int, str]]:
        self.pg.verify()
        with psycopg.connect(self.dsn) as connection:
            tables = connection.execute(
                "SELECT table_schema, table_name FROM information_schema.tables "
                "WHERE table_type='BASE TABLE' AND table_schema LIKE 'platform_%' "
                "ORDER BY table_schema, table_name"
            ).fetchall()
            values = {}
            for schema, table in tables:
                rows = connection.execute(sql.SQL(
                    "SELECT to_jsonb(t)::text FROM {} t ORDER BY to_jsonb(t)::text"
                ).format(sql.Identifier(schema, table))).fetchall()
                digest = hashlib.sha256(json.dumps(rows).encode()).hexdigest()
                values[f"{schema}.{table}"] = (len(rows), digest)
            return values

    def assert_authorization(self) -> None:
        status, body = self.request("/v1/platform-users")
        assert status == 401 and body["code"] == "authentication_required"

    def close(self) -> list[dict[str, object]]:
        for target in reversed(self.processes):
            try:
                target.close()
            except Exception as error:
                self.cleanup_errors.append(error)
        for gateway in reversed(self.gateway_factory.processes):
            try:
                gateway.close()
                if gateway.port:
                    wait_for(gateway.port_closed)
            except Exception as error:
                self.cleanup_errors.append(error)
        evidence = [target.evidence() for target in self.processes]
        evidence.extend({
            "module": "agent_platform_api.platform_gateway", "pid": gateway.process.pid,
            "node_pid": gateway.node_pid, "node_observation": gateway.node_observation,
            "exit": gateway.process.poll(), "port_closed": gateway.port_closed(),
            "node_stopped": (not process_alive(gateway.node_pid)
                             if gateway.node_pid and gateway.node_observation == "owned"
                             else None),
        } for gateway in self.gateway_factory.processes)
        return evidence


@pytest.fixture
def health_stack(
    pinned_gateway: PinnedGateway, tmp_path: Path, request: pytest.FixtureRequest,
) -> Iterator[HealthStack]:
    require_opt_in()
    pg, stack = None, None
    try:
        with owned_postgres() as pg:
            request.node.user_properties.append(("t24_owned_platform_pg", json.dumps(asdict(pg))))
            dsn = pg.dsn
            with psycopg.connect(dsn) as connection:
                for _, statement in migration_plan():
                    connection.execute(statement)
                connection.execute("SET CONSTRAINTS ALL IMMEDIATE")
            IdentityService(PostgresIdentityRepository(dsn)).create_platform_user()
            with synthetic_callback() as callback:
                callback_port = int(callback.endpoint.rsplit(":", 1)[1])
                gateway_directory = tmp_path / "gateway"
                gateway_directory.mkdir(mode=0o700)
                factory = GatewayFactory(pinned_gateway, gateway_directory, callback)
                stack = HealthStack(pg, tmp_path, factory)
                try:
                    stack.start_api()
                    stack.start_worker()
                    stack.start_gateway()
                    yield stack
                finally:
                    callback.release.set()
                    request.node.user_properties.append((
                        "t24_health_observations", json.dumps(stack.health_observations)
                    ))
                    request.node.user_properties.append(("t24_product_cleanup",
                                                         json.dumps(stack.close())))
                    assert not stack.cleanup_errors, "owned product process cleanup failed"
                    assert callback.count() == 0, "health checks unexpectedly invoked a capability"
            wait_for(lambda: port_closed(callback_port))
            request.node.user_properties.append(("t24_callback_port_closed", True))
    finally:
        if pg is not None:
            removed = pg_removed(pg)
            request.node.user_properties.append(("t24_owned_platform_cleanup", json.dumps(removed)))
            assert all(removed.values()), "owned platform PG resources were not all removed"
