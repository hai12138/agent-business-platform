"""Fresh test-only PostgreSQL; no inherited targets, migrations or resource discovery."""

from __future__ import annotations

import json
import os
import re
import socket
import stat
import subprocess
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from uuid import uuid4

import psycopg
from psycopg.conninfo import make_conninfo

IMAGE = json.loads((Path(__file__).resolve().parents[1] / "infra/images.arm64-dev.lock.json")
                   .read_text())["images"]["postgres"]["reference"]
USER, DATA, LABEL = "analyst_synthetic_test", "/var/lib/postgresql/data", "abp-analyst-owned"
INSPECT = ('{"id":{{json .Id}},"name":{{json .Name}},"image":{{json .Image}},'
           '"reference":{{json .Config.Image}},"owner":{{json (index .Config.Labels '
           '"abp-analyst-owned")}},"ports":{{json .NetworkSettings.Ports}},'
           '"mounts":{{json .Mounts}},"remove":{{json .HostConfig.AutoRemove}}}')



@dataclass(frozen=True)
class OwnedResourceLimits:
    """Explicit disposable-fixture caps; not production deployment configuration."""

    memory_mib: int
    cpus: int

    def __post_init__(self) -> None:
        if (type(self.memory_mib) is not int or not 256 <= self.memory_mib <= 2048
                or type(self.cpus) is not int or not 1 <= self.cpus <= 4):
            raise ValueError("owned_resource_limits_invalid")

    def arguments(self) -> tuple[str, ...]:
        memory = str(self.memory_mib) + "m"
        return ("--memory", memory, "--memory-swap", memory, "--cpus", str(self.cpus))

    def verify(self, endpoint: str, identifier: str) -> None:
        actual = json.loads(_docker(endpoint, "inspect", "--type=container", "--format",
            '[{{json .HostConfig.Memory}},{{json .HostConfig.MemorySwap}},'
            '{{json .HostConfig.NanoCpus}}]', identifier))
        memory = self.memory_mib * 1024 * 1024
        if actual != [memory, memory, self.cpus * 1_000_000_000]:
            raise ValueError("owned_resource_limits_changed")


def closed_environment() -> dict[str, str]:
    forbidden = ("PG", "PLATFORM_", "S1_TEST_", "DSH_", "MODEL_", "PROVIDER_", "DOCKER_")
    if any(key.startswith(forbidden) or key in {"DATABASE_URL", "SSLKEYLOGFILE"}
           for key in os.environ):
        raise ValueError("owned_postgres_requires_clean_environment")
    return {key: os.environ[key] for key in ("PATH", "HOME", "LANG", "TMPDIR") if key in os.environ}


def _docker(endpoint: str, *arguments: str) -> str:
    result = subprocess.run(
        ["docker", *(["--host", endpoint] if endpoint else []), *arguments],
        env=closed_environment(), capture_output=True, text=True, timeout=30, check=False,
    )
    if result.returncode:
        raise RuntimeError("owned_postgres_docker_failed")
    return result.stdout.strip()


def _binding(endpoint: str, identifier: str, name: str, owner: str, image: str) -> tuple[int, str]:
    value: Any = json.loads(_docker(endpoint, "inspect", "--type=container", "--format",
                                   INSPECT, identifier))
    try:
        port = int(value["ports"]["5432/tcp"][0]["HostPort"])
        mounts = value["mounts"]
        volume = mounts[0]["Name"]
        valid = (
            (value["id"], value["name"], value["owner"], value["image"], value["reference"])
            == (identifier, "/" + name, owner, image, IMAGE)
            and value["remove"] is True
            and 1024 <= port <= 65535 and port not in (55432, 55433, 55434)
            and value["ports"] == {"5432/tcp": [{"HostIp": "127.0.0.1", "HostPort": str(port)}]}
            and len(mounts) == 1 and re.fullmatch("[a-f0-9]{64}", volume) is not None
            and (mounts[0]["Type"], mounts[0]["Destination"], mounts[0]["Driver"])
            == ("volume", DATA, "local") and mounts[0]["RW"] is True
        )
    except (KeyError, IndexError, TypeError, ValueError):
        valid = False
    if not valid:
        raise ValueError("owned_postgres_ownership_unproven:" + identifier)
    return port, volume


@dataclass(frozen=True)
class OwnedPg:
    endpoint: str
    container_id: str
    name: str
    owner: str
    image_id: str
    port: int
    volume: str

    def verify(self) -> None:
        if _binding(self.endpoint, self.container_id, self.name, self.owner, self.image_id) != (
            self.port, self.volume
        ):
            raise ValueError("owned_postgres_binding_changed:" + self.container_id)

    @property
    def dsn(self) -> str:
        self.verify()
        return make_conninfo(host="localhost", hostaddr="127.0.0.1", port=str(self.port),
                             user=USER, dbname=USER, password="synthetic-test-only")

    def ready(self, *, fresh: bool = True) -> None:
        deadline = time.monotonic() + 30
        while True:
            try:
                with psycopg.connect(self.dsn, connect_timeout=1,
                                     options="-c statement_timeout=1000") as connection:
                    row = connection.execute(
                        "SELECT current_database(), current_user, EXISTS "
                        "(SELECT 1 FROM pg_namespace WHERE nspname LIKE 'platform_%')"
                    ).fetchone()
                    if row not in ((USER, USER, False), (USER, USER, True)) or (
                        fresh and row != (USER, USER, False)
                    ):
                        raise ValueError("owned_postgres_fresh_database_required")
                return
            except psycopg.OperationalError:
                if time.monotonic() >= deadline:
                    raise TimeoutError("owned_postgres_readiness_timeout") from None
                time.sleep(0.2)

    def restart(self) -> None:
        self.verify()
        if _docker(self.endpoint, "restart", self.container_id) != self.container_id:
            raise RuntimeError("owned_postgres_restart_unproven")
        self.verify()
        self.ready(fresh=False)


def _metadata(value: Any) -> dict[str, Any]:
    patterns = {
        "container_id": "[a-f0-9]{64}", "name": "abp-analyst-test-[a-f0-9]{32}",
        "owner": "[a-f0-9]{32}", "image_id": "sha256:[a-f0-9]{64}", "volume": "[a-f0-9]{64}",
    }
    if (not isinstance(value, dict) or set(value) != {*patterns, "endpoint", "port"}
            or any(type(value[key]) is not str or re.fullmatch(pattern, value[key]) is None
                   for key, pattern in patterns.items())
            or type(value["port"]) is not int or not 1024 <= value["port"] <= 65535
            or value["port"] in (55432, 55433, 55434) or type(value["endpoint"]) is not str):
        raise ValueError("owned_postgres_invalid_metadata")
    target = urlsplit(value["endpoint"])
    if (target.scheme != "unix" or target.netloc or not target.path.startswith("/")
            or target.query or target.fragment):
        raise ValueError("owned_postgres_local_unix_endpoint_required")
    return value


@contextmanager
def _private_parent(path: Path) -> Iterator[int]:
    if not path.is_absolute() or ".." in path.parts or not path.name:
        raise ValueError("owned_postgres_absolute_metadata_path_required")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    descriptor = os.open("/", flags)
    try:
        for part in path.parts[1:-1]:
            child = os.open(part, flags, dir_fd=descriptor)
            os.close(descriptor)
            descriptor = child
        info = os.fstat(descriptor)
        if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise ValueError("owned_postgres_private_parent_required")
        yield descriptor
    finally:
        os.close(descriptor)


def _private_file(descriptor: int) -> None:
    info = os.fstat(descriptor)
    if (not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600
            or info.st_uid != os.getuid() or info.st_nlink != 1 or info.st_size > 4096):
        raise ValueError("owned_postgres_private_file_required")


def write_owned_postgres(path: Path, target: OwnedPg) -> None:
    """Create one private file; never overwrite a record or store connection credentials."""
    payload = json.dumps(_metadata(asdict(target)), sort_keys=True).encode()
    if len(payload) > 4096:
        raise ValueError("owned_postgres_metadata_too_large")
    target.verify()
    with _private_parent(path) as parent:
        descriptor = os.open(path.name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                             0o600, dir_fd=parent)
        with os.fdopen(descriptor, "wb") as output:
            _private_file(output.fileno())
            output.write(payload)


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError("owned_postgres_duplicate_metadata_field")
    return value


def read_owned_metadata(path: Path) -> dict[str, Any]:
    """Validate private metadata only; this does not establish live Docker ownership."""
    with _private_parent(path) as parent:
        descriptor = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        with os.fdopen(descriptor, "rb") as source:
            _private_file(source.fileno())
            payload = source.read(4097)
            if len(payload) > 4096:
                raise ValueError("owned_postgres_metadata_too_large")
    return _metadata(json.loads(payload, object_pairs_hook=_unique_object))


def load_owned_postgres(path: Path) -> OwnedPg:
    target = OwnedPg(**read_owned_metadata(path))
    target.verify()
    return target


def _random_loopback_port() -> int:
    # Docker may reallocate an empty HostPort on restart. Pick once, then pin it.
    # A competitor may claim the released port; Docker must fail, never retry.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        port = int(listener.getsockname()[1])
    if not 1024 <= port <= 65535 or port in (55432, 55433, 55434):
        raise ValueError("owned_postgres_port_not_allowed")
    return port


@contextmanager
def owned_postgres(
    *, resource_limits: OwnedResourceLimits | None = None,
) -> Iterator[OwnedPg]:
    """A failed ownership proof never grants permission to stop or find another container."""
    endpoint = json.loads(_docker("", "context", "inspect", "--format",
                                  "{{json .Endpoints.docker.Host}}"))
    target = urlsplit(endpoint)
    if (target.scheme != "unix" or target.netloc or not target.path.startswith("/")
            or target.query or target.fragment):
        raise ValueError("owned_postgres_local_unix_endpoint_required")
    details = json.loads(_docker(endpoint, "image", "inspect", "--format",
                                '[{{json .Id}},{{json .Os}},{{json .Architecture}},'
                                '{{json .Config.Volumes}}]', IMAGE))
    if (details[1:] != ["linux", "arm64", {DATA: {}}]
            or re.fullmatch("sha256:[a-f0-9]{64}", details[0]) is None):
        raise ValueError("owned_postgres_pinned_image_required")
    name, owner = "abp-analyst-test-" + uuid4().hex, uuid4().hex
    selected_port = _random_loopback_port()
    identifier = _docker(
        endpoint, "run", "--detach", "--rm", "--pull=never", "--platform=linux/arm64",
        *(() if resource_limits is None else resource_limits.arguments()),
        "--name", name, "--label", LABEL + "=" + owner,
        "--publish", f"127.0.0.1:{selected_port}:5432",
        "--mount", "type=volume,destination=" + DATA, "--env", "POSTGRES_DB=" + USER,
        "--env", "POSTGRES_USER=" + USER, "--env", "POSTGRES_PASSWORD=synthetic-test-only", IMAGE,
    )
    if re.fullmatch("[a-f0-9]{64}", identifier) is None:
        raise RuntimeError("owned_postgres_creation_unknown_no_cleanup")
    # Until this first exact proof succeeds, no cleanup operation is authorized.
    port, volume = _binding(endpoint, identifier, name, owner, details[0])
    if port != selected_port:
        raise ValueError("owned_postgres_initial_port_changed:" + identifier)
    database = OwnedPg(endpoint, identifier, name, owner, details[0], port, volume)
    try:
        if resource_limits is not None:
            resource_limits.verify(endpoint, identifier)
        database.ready()
        yield database
    finally:
        database.verify()
        if resource_limits is not None:
            resource_limits.verify(endpoint, identifier)
        if _docker(endpoint, "stop", identifier) != identifier:
            raise RuntimeError("owned_postgres_cleanup_unproven")
