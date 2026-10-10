"""Disposable TEST UI environment; real HTTP/platform/PostgreSQL, synthetic identity/model/workflow.

Uses only fresh, owned Docker containers. Never accepts a DB URL or reads an .env file.
Required dependencies/artifacts must already be installed; no pull or package install occurs.
Gateway execution is optional, uses the verified existing Linux artifact, and never forges
passing evidence. This fixture proves neither real IdP/model/Flowable nor V1 acceptance.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener
from uuid import UUID, uuid4


def reject_inherited_configuration() -> None:
    forbidden = (
        "PG",
        "PLATFORM_",
        "KEYCLOAK_",
        "S1_TEST_",
        "S3_FLOWABLE_",
        "DSH_",
        "MODEL_",
        "PROVIDER_",
        "CONTENT_",
        "INTEGRATION_",
    )
    if (
        any(name.startswith(forbidden) for name in os.environ)
        or "SSLKEYLOGFILE" in os.environ
    ):
        raise ValueError("fixture_requires_clean_environment")


# main.py creates its default app when imported. Reject inherited targets before
# importing it or any other platform module; never let a fixture read real config.
if __name__ == "__main__":
    reject_inherited_configuration()


ROOT = Path(__file__).resolve().parents[1]
for directory in (
    ROOT,
    ROOT / "apps/api",
    ROOT / "apps/api/tests",
    ROOT / "services/workflow-adapter",
    ROOT / "services/dsh-gateway/forwarding",
):
    sys.path.insert(0, str(directory))

import psycopg
import uvicorn
from agent_platform_api.agent.action_dispatch import ConversationActionDispatcher
from agent_platform_api.agent.context import LayeredContext
from agent_platform_api.agent.entry import AgentRuntimeAdministration
from agent_platform_api.agent.gateway_authentication import GatewayForwardVerifier
from agent_platform_api.agent.model_policy import (
    AgentTestModelBinding,
    AgentTestModelPolicies,
)
from agent_platform_api.agent.router import IntentClassification
from agent_platform_api.agent.runtime_composition import build_agent_runtime_services
from agent_platform_api.agent.runtime_evidence_worker import AgentRuntimeTestWorker
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.catalog import ACTION_CATALOG
from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.dsh.profile import DshGatewayProfile
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.main import create_app
from agent_platform_api.persistence.agent_entry_repository import (
    PostgresAgentEntryRepository,
)
from agent_platform_api.persistence.agent_repository import PostgresAgentRepository
from agent_platform_api.persistence.identity_repository import (
    PostgresIdentityRepository,
)
from agent_platform_api.persistence.role_repository import (
    PostgresBusinessRoleRepository,
    PostgresPlatformRoleRepository,
)
from agent_platform_api.role.service import PlatformRoleService
from agent_platform_api.runtime.dispatch import RuntimeDispatcher
from agent_platform_api.runtime.service import RuntimeService
from publication_fixtures import publication_scenario
from test_ordinary_runtime_browser import BrowserTokenVerifier, _mount_browser
from test_runtime_dispatch import ExternalEngine, ExternalRecord, ExternalResult

from tools.local_acceptance.migrate import migration_plan

MODEL_POLICY = ResourceReference(
    resource_id=UUID("77777777-7777-4777-8777-777777777777"), version="synthetic-test/1"
)
DB_IMAGE = json.loads((ROOT / "infra/images.arm64-dev.lock.json").read_text())[
    "images"
]["postgres"]["reference"]
GATEWAY_LOCK = ROOT / "services/dsh-gateway/forwarding/linux/artifact.lock.json"
DB_USER = "lifecycle_synthetic_test"


def closed_environment() -> dict[str, str]:
    reject_inherited_configuration()
    return {
        name: os.environ[name]
        for name in ("PATH", "HOME", "LANG", "TMPDIR")
        if name in os.environ
    }


def docker(*arguments: str, timeout: int = 30) -> str:
    completed = subprocess.run(
        ["docker", *arguments],
        env=closed_environment(),
        text=True,
        capture_output=True,
        check=False,
        timeout=timeout,
    )
    if completed.returncode:
        raise RuntimeError(
            "owned_fixture_docker_operation_failed: " + completed.stderr.strip()[:500]
        )
    return completed.stdout.strip()


def fresh_name(kind: str) -> str:
    return "agent-test-lifecycle-" + kind + "-" + uuid4().hex[:12]


@contextmanager
def isolated_database():
    """No arbitrary target or teardown SQL; the database dies with our exact container ID."""
    name = fresh_name("db")
    identifier = docker(
        "run",
        "--detach",
        "--rm",
        "--pull=never",
        "--platform=linux/arm64",
        "--name",
        name,
        "--label",
        "agent-test-lifecycle=synthetic-only",
        "--publish",
        "127.0.0.1::5432",
        "--tmpfs",
        "/var/lib/postgresql/data",
        "--env",
        "POSTGRES_DB=" + DB_USER,
        "--env",
        "POSTGRES_USER=" + DB_USER,
        "--env",
        "POSTGRES_PASSWORD=synthetic-test-only",
        DB_IMAGE,
    )
    try:
        port = int(docker("port", identifier, "5432/tcp").split(":")[-1])
        if port in (55432, 55433, 55434):
            raise ValueError("shared_database_port_forbidden")
        print(
            json.dumps(
                {
                    "fixture_resource": "postgres",
                    "event": "created",
                    "container_id": identifier,
                    "container_name": name,
                    "loopback_port": port,
                    "storage": "tmpfs",
                }
            ),
            flush=True,
        )
        dsn = f"postgresql://{DB_USER}:synthetic-test-only@127.0.0.1:{port}/{DB_USER}"
        deadline = time.monotonic() + 30
        while True:
            try:
                with psycopg.connect(dsn, connect_timeout=1) as connection:
                    if connection.execute("SELECT current_database()").fetchone() != (
                        DB_USER,
                    ):
                        raise ValueError("unexpected_fixture_database")
                break
            except psycopg.OperationalError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.2)
        with psycopg.connect(dsn) as connection:
            if connection.execute(
                "SELECT 1 FROM pg_namespace WHERE nspname LIKE 'platform_%'"
            ).fetchone():
                raise ValueError("fresh_database_required")
            for _name, sql in migration_plan():
                connection.execute(sql)
        yield dsn
    finally:
        docker("stop", identifier)
        print(
            json.dumps(
                {
                    "fixture_resource": "postgres",
                    "event": "removed",
                    "container_id": identifier,
                }
            ),
            flush=True,
        )


def verify_gateway(path: Path) -> Path:
    path = path.resolve(strict=True)
    lock = json.loads(GATEWAY_LOCK.read_text())
    manifest_bytes = (path / "contents.sha256.json").read_bytes()
    if hashlib.sha256(manifest_bytes).hexdigest() != lock["payload_sha256"]:
        raise ValueError("gateway_manifest_mismatch")
    manifest = json.loads(manifest_bytes)
    actual = {
        item.relative_to(path).as_posix() for item in path.rglob("*") if item.is_file()
    }
    if actual != set(manifest) | {"contents.sha256.json"}:
        raise ValueError("gateway_contents_mismatch")
    for name, digest in manifest.items():
        target = (path / name).resolve(strict=True)
        if (
            not target.is_relative_to(path)
            or hashlib.sha256(target.read_bytes()).hexdigest() != digest
        ):
            raise ValueError("gateway_payload_mismatch")
    return path


@contextmanager
def gateway_for_claim(
    installation: Path,
    api_port: int,
    capabilities,
    context_key: bytes,
    forward_key: bytes,
    *,
    mode: str = "query",
):
    if mode not in ("query", "action"):
        raise ValueError("fixture_gateway_mode_invalid")
    lock = json.loads(GATEWAY_LOCK.read_text())
    with tempfile.TemporaryDirectory(
        prefix="agent-test-lifecycle-gateway-"
    ) as temporary:
        path = Path(temporary)
        (path / "gateway.json").write_text(
            json.dumps(
                {
                    "bindings": [
                        {
                            "capability_id": str(cap.publication_id),
                            "capability_version": cap.capability_version,
                            "mode": mode,
                            "tool": "platform_" + mode,
                        }
                        for cap in capabilities
                    ],
                    "platform_callback_url": "http://127.0.0.1:18103/internal/agent-invocations/execute",
                    "callback_timeout_ms": 5000,
                }
            )
        )
        gateway_name = fresh_name("gateway")
        identifier = docker(
            "run",
            "--detach",
            "--rm",
            "--pull=never",
            "--platform=linux/amd64",
            "--name",
            gateway_name,
            "--label",
            "agent-test-lifecycle=synthetic-only",
            "--publish",
            "127.0.0.1::18101",
            "--tmpfs",
            "/state",
            "--mount",
            f"type=bind,src={installation},dst=/gateway,readonly",
            "--mount",
            f"type=bind,src={path},dst=/fixture,readonly",
            "--mount",
            f"type=bind,src={ROOT / 'tools/test_lifecycle_gateway_bridge.cjs'},dst=/bridge.cjs,readonly",
            "--env",
            "DSH_GATEWAY_CONTEXT_KEY=" + context_key.hex(),
            "--env",
            "DSH_PLATFORM_FORWARD_KEY=" + forward_key.hex(),
            lock["bundle_image"],
            "node",
            "/bridge.cjs",
            str(api_port),
        )
        try:
            port = int(docker("port", identifier, "18101/tcp").split(":")[-1])
            print(
                json.dumps(
                    {
                        "fixture_resource": "gateway",
                        "event": "created",
                        "container_id": identifier,
                        "container_name": gateway_name,
                        "loopback_port": port,
                        "api_loopback_port": api_port,
                        "storage": "tmpfs",
                        "mode": mode,
                    }
                ),
                flush=True,
            )
            endpoint = f"http://127.0.0.1:{port}"
            deadline = time.monotonic() + 30
            while True:
                try:
                    with build_opener(ProxyHandler({})).open(
                        endpoint + "/health", timeout=1
                    ) as response:
                        health = json.load(response)
                    if health["payload_sha256"] != lock["payload_sha256"]:
                        raise ValueError("gateway_health_mismatch")
                    break
                except (OSError, URLError):
                    if time.monotonic() >= deadline:
                        raise RuntimeError(
                            "owned_gateway_not_ready: "
                            + docker("logs", identifier)[-1000:]
                        )
                    time.sleep(0.2)
            yield endpoint
        finally:
            docker("stop", identifier)
            print(
                json.dumps(
                    {
                        "fixture_resource": "gateway",
                        "event": "removed",
                        "container_id": identifier,
                    }
                ),
                flush=True,
            )


class SyntheticWorkflow(ExternalEngine):
    """External Workflow Port substitute with distinct retained process identities."""

    def start(
        self, definition_id: str, business_key: str, trace_id: str
    ) -> ExternalResult:
        self.instances.append((definition_id, business_key))
        return self.find_instances(definition_id, business_key, trace_id)

    def find_instances(
        self, definition_id: str, business_key: str, trace_id: str
    ) -> ExternalResult:
        return ExternalResult(
            records=tuple(
                ExternalRecord(
                    "synthetic-process-" + str(index),
                    definition_id=definition,
                    business_key=key,
                    ended=False,
                )
                for index, (definition, key) in enumerate(self.instances, start=1)
                if (definition, key) == (definition_id, business_key)
            )
        )


class SyntheticIntent:
    """Explicit deterministic external-model substitute, no network or paid supplier."""

    def classify(self, context: LayeredContext) -> IntentClassification:
        # Explicit fixture marker, never a claim of natural-language model quality.
        # The router supplied only currently eligible exact references; classification
        # still cannot confirm a Human Action or grant execution authority.
        kind = (
            "Action" if "synthetic-start-process" in context.layers[5].text else "Query"
        )
        selected = tuple(item for item in context.layers[2].items if item.kind == kind)
        if kind == "Action" and len(selected) != 1:
            return IntentClassification()
        return IntentClassification(
            matching_publication_ids=tuple(
                item.reference.publication_id for item in selected
            )
        )


def build_fixture(dsn: str, origin: str, frontend: Path):
    source = publication_scenario(dsn, operations=("instances", "start"))
    human = source.services.testing.queries.human
    deployment = RuntimeService(human.runtime, human.versions).deploy(
        source.version.business_id,
        source.version.id,
        actor_id=source.subject.id,
        key="synthetic-fixture-deployment",
        trace_id=uuid4(),
    )
    workflow = SyntheticWorkflow(
        human.runtime.deployment(deployment.target_id).process_key
    )
    dispatcher = RuntimeDispatcher(
        human.runtime, workflow, human.authorization, admission=source.services.actions
    )
    if dispatcher.dispatch(deployment.id).state != "succeeded":
        raise ValueError("synthetic_workflow_deployment_failed")
    identities = IdentityService(PostgresIdentityRepository(dsn))
    identities.bind_identity(
        platform_user_id=source.other.id,
        issuer="https://http.example.test",
        subject="admin",
    )
    roles = PlatformRoleService(PostgresPlatformRoleRepository(dsn))
    manager = roles.create_role(
        code="synthetic-test-lifecycle", name="Synthetic TEST lifecycle authority"
    )
    roles.assign_user(manager.id, source.subject.id)
    resources = {
        "business_definition",
        "business_publication",
        "agent_definition",
        "agent_test_runtime",
        "model_policy",
        "knowledge_asset",
    }
    source.access.replace_role_policies(
        PermissionDomain.PLATFORM,
        manager.id,
        tuple(
            PermissionPolicy(
                uuid4(),
                manager.id,
                PermissionDomain.PLATFORM,
                action.action,
                action.resource_type,
                DecisionEffect.ALLOW,
                # Existing publication_scenario bootstraps Control Plane in default;
                # its independent Business/Agent Runtime authorities remain TEST.
                environment="default"
                if action.resource_type == "business_definition"
                else "TEST",
            )
            for action in ACTION_CATALOG
            if action.domain is PermissionDomain.PLATFORM
            and action.resource_type in resources
        ),
        expected_version=source.access.policy_snapshot().version,
        actor_id=source.subject.id,
    )
    tokens = {
        "synthetic-reader-token": ("reader", int(time.time()) + 7200),
        "synthetic-denied-token": ("admin", int(time.time()) + 7200),
    }
    authority = source.services.publications.authority
    access = AccessApplication(
        authority.repository,
        authority.directory,
        BrowserTokenVerifier(tokens),
        authority.authorization,
    )
    administration = AgentRuntimeAdministration(
        PostgresAgentEntryRepository(dsn),
        PostgresAgentRepository(dsn),
        authority,
        PostgresBusinessRoleRepository(dsn),
    )
    runtime = build_agent_runtime_services(
        dsn,
        source.services,
        administration,
        AgentTestModelPolicies(
            (
                AgentTestModelBinding(
                    MODEL_POLICY, "synthetic-ui-intent", "1", SyntheticIntent()
                ),
            )
        ),
    )
    # This process was rejected above if any deployment environment was inherited.
    os.environ["PLATFORM_DATABASE_URL"] = dsn
    try:
        app = create_app(access_application=access, agent_runtime_services=runtime)
    finally:
        del os.environ["PLATFORM_DATABASE_URL"]
    context_key, forward_key = secrets.token_bytes(32), secrets.token_bytes(32)
    app.state.gateway_forward_verifier = GatewayForwardVerifier(forward_key)
    info = {
        "evidence": "REAL_HTTP_PLATFORM_POSTGRES_SYNTHETIC_IDP_MODEL",
        "environment": "TEST",
        "actor_id": str(source.subject.id),
        "denied_actor_id": str(source.other.id),
        "business_id": str(source.version.business_id),
        "business_version_id": str(source.version.id),
        "capability_id": str(source.candidate.mapping.capability_id),
        "candidate_id": str(source.candidate.id),
        "action_candidate_id": str(source.companions[0].id),
        "action_capability_id": str(source.companions[0].mapping.capability_id),
        "deployment_id": str(deployment.target_id),
        "model_policy": MODEL_POLICY.model_dump(mode="json"),
        "worker": "not_started",
        "worker_errors": {},
        "ordinary_action_deliveries": {},
    }

    @app.get("/__test_fixture/info")
    def fixture_info():
        # Read-only assertions for this disposable synthetic database, never a
        # public-product diagnostics endpoint or caller-supplied execution result.
        with psycopg.connect(dsn) as connection:
            counts = connection.execute(
                "SELECT (SELECT count(*) FROM platform_agent.action_offers), "
                "(SELECT count(*) FROM platform_agent.action_confirmations), "
                "(SELECT count(*) FROM platform_agent.action_executions), "
                "(SELECT count(*) FROM platform_agent.runtime_test_results)"
            ).fetchone()
        return {
            **info,
            "ordinary_action_counts": dict(
                zip(
                    ("offers", "confirmations", "executions", "test_results"),
                    counts,
                    strict=True,
                )
            ),
            "synthetic_workflow_start_count": len(workflow.instances),
        }

    _mount_browser(app, origin, frontend.resolve(), tokens)
    return app, runtime, info, context_key, forward_key, dispatcher


def process_claims(
    dsn,
    runtime,
    info,
    installation,
    api_port,
    context_key,
    forward_key,
    stopped,
    dispatcher,
):
    attempted: set[UUID] = set()
    attempted_actions: set[UUID] = set()
    conversation_dispatcher = RuntimeDispatcher(
        dispatcher.repository,
        dispatcher.engine,
        dispatcher.authorization,
        admission=runtime.execution,
    )
    info["worker"] = (
        "verified_gateway_synthetic_model" if installation else "disabled_no_gateway"
    )
    if installation is None:
        return
    while not stopped.wait(0.5):
        for command in dispatcher.repository.pending_commands():
            admission = dispatcher.repository.admission(command.id)
            selected = (
                conversation_dispatcher
                if admission is not None
                and admission.authority == "conversation_action"
                else dispatcher
            )
            selected.dispatch(command.id)
        try:
            runtime.worker.run_once()
        except Exception as error:  # noqa: BLE001 -- explicit failure, no model replay
            info["worker_errors"]["ordinary_routing"] = (
                type(error).__name__ + ": " + str(error)[:500]
            )
        with psycopg.connect(dsn) as connection:
            confirmations = connection.execute(
                "SELECT c.id FROM platform_agent.action_confirmations c "
                "JOIN platform_conversation.heads v ON v.id=c.conversation_id "
                "WHERE v.mode='runtime' AND NOT EXISTS ("
                "SELECT 1 FROM platform_agent.action_executions e WHERE e.invocation_id=c.id) "
                "ORDER BY c.id"
            ).fetchall()
        for (identifier,) in confirmations:
            if identifier in attempted_actions:
                continue
            attempted_actions.add(identifier)
            try:
                invocation = runtime.confirmations.repository.get(identifier)
                with gateway_for_claim(
                    installation,
                    api_port,
                    (invocation.capability,),
                    context_key,
                    forward_key,
                    mode="action",
                ) as endpoint:
                    delivered = ConversationActionDispatcher(
                        runtime.execution,
                        endpoint,
                        context_key,
                        profile=DshGatewayProfile.PLATFORM_FORWARDING_LINUX,
                    ).dispatch(identifier)
                info["ordinary_action_deliveries"][str(identifier)] = {
                    "status": delivered.status,
                    "code": delivered.code,
                    "outcome_unknown": delivered.outcome_unknown,
                    "gateway_payload_sha256": json.loads(GATEWAY_LOCK.read_text())[
                        "payload_sha256"
                    ],
                }
                if (
                    delivered.status != "success"
                    or delivered.code
                    or delivered.outcome_unknown
                ):
                    raise ValueError("ordinary_action_delivery_unproven")
            except Exception as error:  # noqa: BLE001 -- retain unknown delivery, never replay it
                info["worker_errors"]["action:" + str(identifier)] = (
                    type(error).__name__ + ": " + str(error)[:500]
                )
        with psycopg.connect(dsn) as connection:
            rows = connection.execute(
                "SELECT id FROM platform_agent.runtime_test_claims ORDER BY created_at"
            ).fetchall()
        for (identifier,) in rows:
            if identifier in attempted:
                continue
            attempted.add(identifier)
            claim = runtime.testing.repository.claim(identifier)
            try:
                with gateway_for_claim(
                    installation, api_port, claim.capabilities, context_key, forward_key
                ) as endpoint:
                    AgentRuntimeTestWorker(
                        runtime.testing,
                        runtime.invocations,
                        endpoint,
                        context_key,
                        profile=DshGatewayProfile.PLATFORM_FORWARDING_LINUX,
                    ).run(identifier)
            except Exception as error:  # noqa: BLE001 -- retain explicit worker failure, never pass
                # A failed worker remains requested/partial in canonical readback; no fake result.
                info["worker_errors"][str(identifier)] = (
                    type(error).__name__ + ": " + str(error)[:500]
                )


def main() -> None:
    closed_environment()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=18141)
    parser.add_argument("--frontend", type=Path, required=True)
    parser.add_argument("--gateway-install", type=Path)
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535 or args.port in (55432, 55433, 55434):
        raise ValueError("dedicated_fixture_port_required")
    if not (args.frontend / "index.html").is_file():
        raise ValueError("api_mode_frontend_build_required")
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", args.port))
    installation = (
        verify_gateway(args.gateway_install) if args.gateway_install else None
    )
    with isolated_database() as dsn:
        origin = f"http://127.0.0.1:{args.port}"
        app, runtime, info, context_key, forward_key, dispatcher = build_fixture(
            dsn, origin, args.frontend
        )
        stopped = threading.Event()
        worker = threading.Thread(
            target=process_claims,
            args=(
                dsn,
                runtime,
                info,
                installation,
                args.port,
                context_key,
                forward_key,
                stopped,
                dispatcher,
            ),
            daemon=True,
        )
        worker.start()
        print(
            json.dumps({"origin": origin, "fixture_pid": os.getpid(), **info}),
            flush=True,
        )
        try:
            uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")
        finally:
            stopped.set()
            worker.join(timeout=40)


if __name__ == "__main__":
    main()
