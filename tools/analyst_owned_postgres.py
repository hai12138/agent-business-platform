"""Fresh test-only PostgreSQL; no inherited targets, migrations or resource discovery."""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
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
        return make_conninfo(host="127.0.0.1", hostaddr="127.0.0.1", port=str(self.port),
                             user=USER, dbname=USER, password="synthetic-test-only")

    def ready(self) -> None:
        deadline = time.monotonic() + 30
        while True:
            try:
                with psycopg.connect(self.dsn, connect_timeout=1,
                                     options="-c statement_timeout=1000") as connection:
                    row = connection.execute(
                        "SELECT current_database(), current_user, EXISTS "
                        "(SELECT 1 FROM pg_namespace WHERE nspname LIKE 'platform_%')"
                    ).fetchone()
                    if row != (USER, USER, False):
                        raise ValueError("owned_postgres_fresh_database_required")
                return
            except psycopg.OperationalError:
                if time.monotonic() >= deadline:
                    raise TimeoutError("owned_postgres_readiness_timeout") from None
                time.sleep(0.2)


@contextmanager
def owned_postgres() -> Iterator[OwnedPg]:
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
    identifier = _docker(
        endpoint, "run", "--detach", "--rm", "--pull=never", "--platform=linux/arm64",
        "--name", name, "--label", LABEL + "=" + owner, "--publish", "127.0.0.1::5432",
        "--mount", "type=volume,destination=" + DATA, "--env", "POSTGRES_DB=" + USER,
        "--env", "POSTGRES_USER=" + USER, "--env", "POSTGRES_PASSWORD=synthetic-test-only", IMAGE,
    )
    if re.fullmatch("[a-f0-9]{64}", identifier) is None:
        raise RuntimeError("owned_postgres_creation_unknown_no_cleanup")
    # Until this first exact proof succeeds, no cleanup operation is authorized.
    port, volume = _binding(endpoint, identifier, name, owner, details[0])
    database = OwnedPg(endpoint, identifier, name, owner, details[0], port, volume)
    try:
        database.ready()
        yield database
    finally:
        database.verify()
        if _docker(endpoint, "stop", identifier) != identifier:
            raise RuntimeError("owned_postgres_cleanup_unproven")
