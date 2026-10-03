"""Explicit real DSH -> Platform HTTP -> PostgreSQL gate; only model and IdP are test Ports."""

import hashlib
import json
import os
import secrets
import shutil
import socket
import subprocess
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from queue import Empty, Queue
from threading import Event, Thread
from typing import Any, Literal
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener
from uuid import uuid4

import pytest
import uvicorn
from agent_platform_api.agent.action_confirmation_domain import (
    ConfirmedActionInvocation,
)
from agent_platform_api.agent.domain import AssembledCapability
from agent_platform_api.agent.gateway_authentication import GatewayForwardVerifier
from agent_platform_api.agent.invocation_dispatch import AgentInvocationDispatcher
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.dsh.profile import DshGatewayProfile
from agent_platform_api.main import create_app
from agent_platform_api.runtime.query_models import InstancePage
from fastapi import FastAPI
from test_access_http import SyntheticVerifier
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_agent_assembly_integrity import assembled_agent as assembled_agent
from test_agent_entry_authority import entry_authority as entry_authority
from test_agent_entry_configuration import entry_database as entry_database
from test_agent_invocation_integrity import InvocationScenario
from test_agent_invocation_integrity import stored_invocation as stored_invocation
from test_agent_invocations import (
    agent_invocation_database as agent_invocation_database,
)
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_conversation_routing import routing_database as routing_database
from test_conversation_service import conversation_database as conversation_database
from test_conversation_turns import turn_database as turn_database
from test_runtime_postgres import runtime_database as runtime_database

pytestmark = pytest.mark.integration


def configured_gateway_profile() -> DshGatewayProfile:
    target = os.environ.get("S5_GATEWAY_TARGET", "win32-x64")
    if target not in ("win32-x64", "linux-x64"):
        pytest.fail("Unknown explicit test Gateway target")
    return (DshGatewayProfile.PLATFORM_FORWARDING_LINUX if target == "linux-x64"
            else DshGatewayProfile.PLATFORM_FORWARDING)


@pytest.fixture(scope="session")
def installed_forwarding_gateway() -> Path:
    configured = os.environ.get("S5_FORWARDING_INSTALL")
    if not configured:
        pytest.fail("S5_FORWARDING_INSTALL required: this real Gateway gate must not skip")
    installed = Path(configured).resolve(strict=True)
    root = Path(__file__).resolve().parents[3]
    linux = configured_gateway_profile() is DshGatewayProfile.PLATFORM_FORWARDING_LINUX
    lock_path = root / "services/dsh-gateway/forwarding"
    lock = json.loads((lock_path / ("linux/artifact.lock.json" if linux else "artifact.lock.json"))
                      .read_text(encoding="utf-8"))
    assert lock["gateway_version"] == "1.1.0"
    assert lock["sha256"] == (
        "7b905a64af355cc0c61318289b2f41be138c90b3d538b114e095680f72927ba7" if linux else
        "49faffa334389029be1de42946a1ae73fe130cd08ea509bc01384555461163fc"
    )
    manifest_bytes = (installed / "contents.sha256.json").read_bytes()
    assert hashlib.sha256(manifest_bytes).hexdigest() == lock["payload_sha256"]
    assert (
        lock["payload_sha256"] == configured_gateway_profile().payload_sha256
    )
    manifest = json.loads(manifest_bytes)
    assert isinstance(manifest, dict)
    actual = {
        item.relative_to(installed).as_posix() for item in installed.rglob("*") if item.is_file()
    }
    assert actual == set(manifest) | {"contents.sha256.json"}
    for name, digest in manifest.items():
        assert isinstance(name, str) and isinstance(digest, str)
        relative = PurePosixPath(name)
        assert not relative.is_absolute() and ".." not in relative.parts and "\\" not in name
        target = (installed / name).resolve(strict=True)
        assert target.is_relative_to(installed)
        assert hashlib.sha256(target.read_bytes()).hexdigest() == digest
    provenance = json.loads((installed / "provenance.json").read_bytes())
    assert provenance["format"] == "platform-dsh-gateway-artifact/1"
    assert provenance["gateway_version"] == "1.1.0"
    assert provenance["source_url"] == "https://github.com/deepseek-ai/deepseek-harness.git"
    assert provenance["source_commit"] == "ddefc45fbc7f8e46dd73185e68295696d1297887"
    assert provenance["source_tag"] == "dsh-v0.1.6-alpha.2"
    assert provenance["dsh_version"] == "0.1.6-alpha.2"
    assert provenance["runtime"] == "node@24.13.0" and provenance["core_clean"] is True
    if linux:
        assert provenance["target_platform"] == provenance["bundle_platform"] == "linux-x64"
    return installed


def http_json(url: str, *, token: str | None = None) -> dict[str, Any]:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    request = Request(url, headers=headers)
    with build_opener(ProxyHandler({})).open(request, timeout=2) as response:
        result = json.load(response)
    assert isinstance(result, dict)
    return result


@contextmanager
def live_platform(application: FastAPI) -> Iterator[str]:
    # The existing approved uvicorn/h11 stack serves the actual public ASGI routes.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(128)
        endpoint = f"http://127.0.0.1:{listener.getsockname()[1]}"
        server = uvicorn.Server(
            uvicorn.Config(
                application,
                loop="asyncio",
                http="h11",
                ws="none",
                lifespan="off",
                log_config=None,
                log_level="error",
                access_log=False,
                timeout_graceful_shutdown=5,
            )
        )
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 10
            while True:
                try:
                    document = http_json(endpoint + "/openapi.json")
                    assert "/internal/agent-invocations/execute" in document["paths"]
                    break
                except (OSError, URLError):
                    if not thread.is_alive() or time.monotonic() >= deadline:
                        pytest.fail("the real Platform HTTP service did not start")
                    Event().wait(0.02)
            yield endpoint
        finally:
            server.should_exit = True
            thread.join(timeout=10)
            assert not thread.is_alive(), "owned Platform HTTP thread did not stop"


@contextmanager
def live_gateway(
    installed: Path,
    temporary: Path,
    platform_endpoint: str,
    context_key: bytes,
    forward_key: bytes,
    scenario: InvocationScenario | ConfirmedActionInvocation,
) -> Iterator[str]:
    invocation = scenario.invocation if isinstance(scenario, InvocationScenario) else scenario
    with live_gateway_for_capability(
        installed,
        temporary,
        platform_endpoint,
        context_key,
        forward_key,
        invocation.capability,
        invocation.mode,
    ) as endpoint:
        yield endpoint


@contextmanager
def live_gateway_for_capability(
    installed: Path,
    temporary: Path,
    platform_endpoint: str,
    context_key: bytes,
    forward_key: bytes,
    reference: AssembledCapability,
    mode: Literal["query", "action"],
) -> Iterator[str]:
    """A configured exact binding does not require fabricating an execution before startup."""
    with live_gateway_for_bindings(
        installed,
        temporary,
        platform_endpoint,
        context_key,
        forward_key,
        ((reference, mode),),
    ) as endpoint:
        yield endpoint


@contextmanager
def live_gateway_for_bindings(
    installed: Path,
    temporary: Path,
    platform_endpoint: str,
    context_key: bytes,
    forward_key: bytes,
    bindings: tuple[tuple[AssembledCapability, Literal["query", "action"]], ...],
) -> Iterator[str]:
    """One pinned Gateway process; each binding stays an exact capability and mode."""
    configuration = temporary / "gateway.json"
    configuration.write_text(
        json.dumps(
            {
                "bindings": [
                    {
                        "capability_id": str(reference.publication_id),
                        "capability_version": reference.capability_version,
                        "mode": mode,
                        "tool": f"platform_{mode}",
                    }
                    for reference, mode in bindings
                ],
                "platform_callback_url": platform_endpoint + "/internal/agent-invocations/execute",
                "callback_timeout_ms": 5000,
            }
        ),
        encoding="utf-8",
    )
    node = shutil.which("node")
    assert node is not None, "Explicit Node runtime required"
    process = subprocess.Popen(
        [
            node,
            str(installed / "gateway.mjs"),
            "0",
            str(configuration),
            str(temporary / "state"),
        ],
        cwd=temporary,
        env={
            "SystemRoot": os.environ.get("SystemRoot", ""),
            "TEMP": os.environ.get("TEMP", ""),
            "DSH_GATEWAY_CONTEXT_KEY": context_key.hex(),
            "DSH_PLATFORM_FORWARD_KEY": forward_key.hex(),
        },
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    ready: Queue[str] = Queue()

    def read_ready() -> None:
        assert process.stdout is not None
        ready.put(process.stdout.readline())

    reader = Thread(target=read_ready, daemon=True)
    reader.start()
    try:
        try:
            line = ready.get(timeout=10)
        except Empty:
            pytest.fail("the owned standalone Gateway did not announce its loopback port")
        announcement = json.loads(line)
        assert 0 < announcement["port"] <= 65535
        endpoint = f"http://127.0.0.1:{announcement['port']}"
        health = http_json(endpoint + "/health")
        assert health["gateway_version"] == "1.1.0" and health["streaming"] == "lifecycle"
        assert (
            health["payload_sha256"]
            == configured_gateway_profile().payload_sha256
        )
        yield endpoint
    finally:
        if process.poll() is None:
            process.terminate()
        try:
            process.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate(timeout=2)
        reader.join(timeout=2)


def test_real_gateway_dispatch_reaches_authorized_platform_query_and_retains_pg_receipt(
    installed_forwarding_gateway: Path,
    stored_invocation: InvocationScenario,
    tmp_path: Path,
) -> None:
    scenario = stored_invocation
    original = scenario.invocation
    authority = scenario.source.authority.assembly.service.authority
    owner = scenario.source.authority.assembly.source.other
    scenario.source.authority.identities.bind_identity(
        platform_user_id=owner.id, issuer="https://http.example.test", subject="admin"
    )
    app = create_app(
        access_application=AccessApplication(
            authority.repository,
            authority.directory,
            SyntheticVerifier(),
            authority.authorization,
        )
    )
    context_key, forward_key = secrets.token_bytes(32), secrets.token_bytes(32)
    assert context_key != forward_key
    app.state.agent_invocations = scenario.service
    app.state.gateway_forward_verifier = GatewayForwardVerifier(forward_key)
    runtime = scenario.source.queries.queries.human.runtime
    facts = (runtime.list_instances(), runtime.pending_commands(), runtime.outbox())
    assert scenario.repository.receipt(original.id) is None
    with (
        live_platform(app) as platform_endpoint,
        live_gateway(
            installed_forwarding_gateway,
            tmp_path,
            platform_endpoint,
            context_key,
            forward_key,
            scenario,
        ) as gateway_endpoint,
    ):
        dispatcher = AgentInvocationDispatcher(
            scenario.service, gateway_endpoint, context_key, profile=configured_gateway_profile()
        )
        result = dispatcher.dispatch(original.id)
        assert result.status == "success" and result.code is None
        assert result.execution_id == original.execution_id and result.trace_id == original.trace_id
        assert result.outcome_unknown is False
        receipt = scenario.repository.receipt(original.id)
        assert receipt is not None and receipt.model_dump(mode="json") == result.data
        assert receipt.invocation_ref == original.id
        assert isinstance(receipt.result.data, InstancePage) and receipt.result.data.items == ()
        assert scenario.service.receipt(original.id, subject=owner, trace_id=uuid4()) == receipt
        assert http_json(
            platform_endpoint + f"/v1/agent-invocations/{original.id}/receipt",
            token="admin-token",
        ) == receipt.model_dump(mode="json")
        assert dispatcher.dispatch(original.id) == result
        assert scenario.repository.receipt(original.id) == receipt
        assert (
            runtime.list_instances(),
            runtime.pending_commands(),
            runtime.outbox(),
        ) == facts
        assert http_json(gateway_endpoint + "/health")["active_executions"] == 0
    assert scenario.repository.get(original.id) == original
    assert scenario.routing.repository.response(original.turn_id) == scenario.response
