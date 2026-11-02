"""Pinned real Flowable on an owned disposable PostgreSQL, never a supplied target."""

from __future__ import annotations

import json
import re
import socket
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from tools.analyst_owned_postgres import (
    USER,
    OwnedPg,
    OwnedResourceLimits,
    _docker,
    _random_loopback_port,
    owned_postgres,
)

LABEL = "abp-bpp-owned-workflow"
# Read the canonical immutable amd64 record; no implicit pull/platform substitution.
LOCK = (Path(__file__).resolve().parents[1] / "infra/images.lock").read_text()
image_match = re.search(
    r"  flowable-rest:\n(?:    [^\n]+\n)*?    reference: ([^\n]+)", LOCK
)
assert image_match is not None
IMAGE = image_match.group(1)


def _localhost_endpoint(port: int) -> str:
    addresses = {(family, address[0]) for family, _, _, _, address in socket.getaddrinfo(
        "localhost", port, type=socket.SOCK_STREAM,
    )}
    if (socket.AF_INET, "127.0.0.1") not in addresses or not addresses <= {
        (socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1"),
    }:
        raise ValueError("owned_workflow_localhost_resolution_unproven")
    if (socket.AF_INET6, "::1") in addresses:
        with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as probe:
            probe.settimeout(0.1)
            if probe.connect_ex(("::1", port)) == 0:
                raise ValueError("owned_workflow_unowned_ipv6_listener")
    return f"http://localhost:{port}"


@dataclass(frozen=True)
class OwnedWorkflow:
    database: OwnedPg
    network: str
    container: str
    name: str
    owner: str
    image_id: str
    port: int

    def verify(self) -> None:
        self.database.verify()
        network = json.loads(
            _docker(self.database.endpoint, "network", "inspect", self.network)
        )[0]
        if (
            network["Id"] != self.network
            or network["Labels"] != {LABEL: self.owner}
            or set(network["Containers"])
            != {self.database.container_id, self.container}
        ):
            raise ValueError("owned_workflow_network_ownership_unproven")
        state = json.loads(_docker(self.database.endpoint, "inspect", self.container))[
            0
        ]
        if (
            state["Id"] != self.container
            or state["Name"] != "/" + self.name
            or state["Config"]["Image"] != IMAGE
            or state["Image"] != self.image_id
            or state["Config"]["Labels"].get(LABEL) != self.owner
            or state["Mounts"] != []
            or state["HostConfig"]["AutoRemove"] is not True
            or state["NetworkSettings"]["Ports"]
            != {"8080/tcp": [{"HostIp": "127.0.0.1", "HostPort": str(self.port)}]}
            or next(iter(state["NetworkSettings"]["Networks"].values()))["NetworkID"]
            != self.network
            or len(state["NetworkSettings"]["Networks"]) != 1
        ):
            raise ValueError("owned_workflow_container_ownership_unproven")

    def adapter(self):
        from workflow_adapter import WorkflowEngineAdapter

        self.verify()
        return WorkflowEngineAdapter(
            _localhost_endpoint(self.port) + "/flowable-rest/service",
            "bpp-synthetic",
            "synthetic-test-only",
            timeout=3,
        )

    def ready(self) -> None:
        engine = self.adapter()
        deadline = time.monotonic() + 150
        while engine.health(str(uuid4())).error is not None:
            if time.monotonic() > deadline:
                raise TimeoutError("owned_workflow_readiness_timeout")
            time.sleep(0.5)
        self.verify()


@contextmanager
def owned_workflow(
    *, resource_limits: OwnedResourceLimits | None = None,
    database_resource_limits: OwnedResourceLimits | None = None,
) -> Iterator[OwnedWorkflow]:
    database_scope = (owned_postgres() if database_resource_limits is None else
                      owned_postgres(resource_limits=database_resource_limits))
    with database_scope as database:
        endpoint = database.endpoint
        details = json.loads(_docker(endpoint, "image", "inspect", IMAGE))[0]
        if (
            (details["Os"], details["Architecture"]) != ("linux", "amd64")
            or details["Config"].get("Volumes")
            or not IMAGE.endswith(details["Id"])
        ):
            raise ValueError("owned_workflow_pinned_image_required")
        owner, name = uuid4().hex, "abp-bpp-flowable-" + uuid4().hex
        network = _docker(
            endpoint, "network", "create", "--label", LABEL + "=" + owner, name
        )
        if re.fullmatch(r"[a-f0-9]{64}", network) is None:
            raise ValueError("owned_workflow_network_creation_unknown")
        # Every mutation names only resources created in this scope.
        _docker(
            endpoint,
            "network",
            "connect",
            "--alias",
            "bpp-db",
            network,
            database.container_id,
        )
        port = _random_loopback_port()
        settings = {
            "SPRING_DATASOURCE_DRIVER_CLASS_NAME": "org.postgresql.Driver",
            "SPRING_DATASOURCE_URL": f"jdbc:postgresql://bpp-db:5432/{USER}",
            "SPRING_DATASOURCE_USERNAME": USER,
            "SPRING_DATASOURCE_PASSWORD": "synthetic-test-only",
            "FLOWABLE_DATABASE_SCHEMA_UPDATE": "true",
            "FLOWABLE_ASYNC_EXECUTOR_ACTIVATE": "true",
            "FLOWABLE_REST_APP_CREATE_DEMO_DEFINITIONS": "false",
            "FLOWABLE_REST_APP_ADMIN_USER_ID": "bpp-synthetic",
            "FLOWABLE_REST_APP_ADMIN_PASSWORD": "synthetic-test-only",
        }
        arguments = [
            part
            for key, value in settings.items()
            for part in ("--env", key + "=" + value)
        ]
        identifier = _docker(
            endpoint,
            "run",
            "--detach",
            "--rm",
            "--pull=never",
            "--platform=linux/amd64",
            *(() if resource_limits is None else resource_limits.arguments()),
            "--name",
            name,
            "--label",
            LABEL + "=" + owner,
            "--network",
            network,
            "--publish",
            f"127.0.0.1:{port}:8080",
            *arguments,
            IMAGE,
        )
        target = OwnedWorkflow(
            database, network, identifier, name, owner, details["Id"], port
        )
        target.verify()  # An uncertain creation/ownership never permits guessed cleanup.
        try:
            if resource_limits is not None:
                resource_limits.verify(endpoint, identifier)
            target.ready()
            yield target
        finally:
            target.verify()
            if resource_limits is not None:
                resource_limits.verify(endpoint, identifier)
            if _docker(endpoint, "stop", identifier) != identifier:
                raise RuntimeError("owned_workflow_stop_unproven")
            state = json.loads(_docker(endpoint, "network", "inspect", network))[0]
            if state["Labels"] != {LABEL: owner} or set(state["Containers"]) != {
                database.container_id
            }:
                raise ValueError("owned_workflow_cleanup_ownership_unproven")
            database.verify()
            _docker(endpoint, "network", "disconnect", network, database.container_id)
            if _docker(endpoint, "network", "rm", network) != network:
                raise RuntimeError("owned_workflow_network_cleanup_unproven")
