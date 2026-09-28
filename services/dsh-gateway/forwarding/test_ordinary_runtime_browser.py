"""Ordinary Runtime browser loop on the formal frontend and the formal API.

Real components: disposable PostgreSQL, pinned forwarding Gateway, Platform services,
and the already running Flowable. Substitutes, only in this process: synthetic OIDC and
the marker test_adapter. Model quality stays NOT_VALIDATED.

Start and Task confirmation are browser requests. The existing routing, Gateway,
RuntimeDispatcher and TaskDispatcher workers consume those committed requests.
"""

from __future__ import annotations

import os
import secrets
import shutil
import socket
import subprocess
import threading
import time
from base64 import urlsafe_b64encode
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode
from uuid import UUID, uuid4

import psycopg
import pytest
import uvicorn
from access_browser_server import (
    OIDC_PREFIX,
    PRINCIPALS,
    PUBLIC_CLIENT,
    AuthorizationCode,
    unique_fields,
)
from agent_platform_api.agent.action_confirmations import ConversationActions
from agent_platform_api.agent.action_dispatch import ConversationActionDispatcher
from agent_platform_api.agent.action_execution import ConversationActionExecution
from agent_platform_api.agent.action_intents import StartActionInput, TaskActionInput
from agent_platform_api.agent.action_projection import BusinessActionProjection
from agent_platform_api.agent.availability import AgentRuntimeAvailability
from agent_platform_api.agent.availability_domain import AgentRuntimeDeployRequest
from agent_platform_api.agent.capability_queries import BusinessCapabilityQueries
from agent_platform_api.agent.conversation import ConversationService
from agent_platform_api.agent.conversation_domain import ConversationRequest
from agent_platform_api.agent.domain import AgentConfiguration
from agent_platform_api.agent.entry import AgentEntryService, AgentRuntimeAdministration
from agent_platform_api.agent.entry_domain import AgentEntryPolicy, HumanEntrySelector
from agent_platform_api.agent.gateway_authentication import GatewayForwardVerifier
from agent_platform_api.agent.invocations import AgentInvocationService
from agent_platform_api.agent.model_policy import AgentTestModelBinding, AgentTestModelPolicies
from agent_platform_api.agent.router import AgentRouter
from agent_platform_api.agent.routing import ConversationRouting
from agent_platform_api.agent.runtime_evidence import AgentRuntimeTesting
from agent_platform_api.agent.runtime_evidence_domain import AgentRuntimeTestRequest
from agent_platform_api.agent.runtime_evidence_worker import AgentRuntimeTestWorker
from agent_platform_api.agent.runtime_interaction import ConversationInteractionService
from agent_platform_api.agent.runtime_worker import ConversationRuntimeWorker
from agent_platform_api.agent.turn import ConversationTurns
from agent_platform_api.authentication import AuthenticatedExternalIdentity, AuthenticationError
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.main import create_app
from agent_platform_api.persistence.action_confirmation_repository import (
    PostgresActionConfirmationRepository,
)
from agent_platform_api.persistence.action_execution_repository import (
    PostgresActionExecutionRepository,
)
from agent_platform_api.persistence.agent_availability_repository import (
    PostgresAgentAvailabilityRepository,
)
from agent_platform_api.persistence.agent_entry_repository import PostgresAgentEntryRepository
from agent_platform_api.persistence.agent_invocation_repository import (
    PostgresAgentInvocationRepository,
)
from agent_platform_api.persistence.agent_runtime_evidence_repository import (
    PostgresAgentRuntimeEvidenceRepository,
)
from agent_platform_api.persistence.conversation_repository import PostgresConversationRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.role_repository import (
    PostgresBusinessRoleRepository,
    PostgresPlatformRoleRepository,
)
from agent_platform_api.persistence.routing_repository import PostgresRoutingRepository
from agent_platform_api.persistence.runtime_diagnostics import PostgresRuntimeDiagnostics
from agent_platform_api.persistence.turn_repository import PostgresTurnRepository
from agent_platform_api.role.service import PlatformRoleService
from agent_platform_api.runtime.dispatch import RuntimeDispatcher
from agent_platform_api.runtime.service import RuntimeService
from agent_platform_api.runtime.task_dispatch import TaskDispatcher
from agent_platform_api.runtime.task_observer import TaskObserver
from fastapi import HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from publication_fixtures import publication_scenario
from test_agent_assembly import assembly_service, grant_agent_authoring
from test_agent_runtime_ordinary_flowable_e2e import (
    FLOWABLE_URL,
    MarkerIntent,
)
from test_agent_runtime_ordinary_flowable_e2e import (
    ordinary_runtime_database as ordinary_runtime_database,
)
from test_conversation_action_execution import (
    action_confirmation_database as action_confirmation_database,
)
from test_conversation_action_execution import (
    action_execution_database as action_execution_database,
)
from test_conversation_action_execution import agent_database as agent_database
from test_conversation_action_execution import (
    conversation_database as conversation_database,
)
from test_conversation_action_execution import database as database
from test_conversation_action_execution import entry_database as entry_database
from test_conversation_action_execution import modeling_database as modeling_database
from test_conversation_action_execution import (
    publication_database as publication_database,
)
from test_conversation_action_execution import routing_database as routing_database
from test_conversation_action_execution import runtime_database as runtime_database
from test_conversation_action_execution import turn_database as turn_database
from test_platform_integration import (
    installed_forwarding_gateway as installed_forwarding_gateway,
)
from test_platform_integration import live_gateway_for_bindings
from workflow_adapter import WorkflowEngineAdapter

pytestmark = pytest.mark.integration

ROOT = Path(__file__).resolve().parents[3]
ISSUER_SUBJECTS = {"admin", "reader"}


class BrowserTokenVerifier:
    """PKCE tokens issued by this process, mapped to the scenario's existing subjects."""

    def __init__(self, tokens: dict[str, tuple[str, int]]) -> None:
        self.tokens = tokens

    def verify(self, token: str) -> AuthenticatedExternalIdentity:
        entry = self.tokens.get(token)
        if entry is None or entry[1] <= time.time() or entry[0] not in ISSUER_SUBJECTS:
            raise AuthenticationError()
        return AuthenticatedExternalIdentity("https://http.example.test", entry[0])


def _free_port() -> int:
    for port in range(18084, 18120):
        with socket.socket() as probe:
            probe.settimeout(0.2)
            if probe.connect_ex(("127.0.0.1", port)) != 0:
                return port
    pytest.fail("no free loopback port; existing listeners were left running")


def _build_frontend(origin: str) -> Path:
    web = ROOT / "apps" / "web"
    env = os.environ.copy()
    env.update(
        {
            "VITE_DATA_MODE": "api",
            "VITE_API_BASE_URL": origin,
            "VITE_OIDC_ISSUER": origin + "/synthetic-oidc",
            "VITE_OIDC_CLIENT_ID": PUBLIC_CLIENT,
            "VITE_OIDC_ALLOW_LOOPBACK": "true",
        }
    )
    npm = "npm.cmd" if os.name == "nt" else "npm"
    subprocess.run([npm, "run", "build"], cwd=web, env=env, check=True)
    target = ROOT / ".local" / "s5-runtime-browser"
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(web / "dist", target)
    bundle = next((target / "assets").glob("index-*.js"))
    text = bundle.read_text(encoding="utf-8")
    if origin not in text or "synthetic-oidc" not in text:
        pytest.fail("API-mode build did not keep the isolated origin")
    return target


def _mount_browser(app, origin: str, frontend: Path, tokens: dict[str, tuple[str, int]]) -> None:
    issuer = origin + "/synthetic-oidc"
    attempts: dict[str, tuple[dict[str, str], float]] = {}
    codes: dict[str, AuthorizationCode] = {}

    @app.get(OIDC_PREFIX + "/auth")
    def authorize(request: Request) -> HTMLResponse:
        fields = unique_fields(str(request.query_params))
        required = {
            "client_id": PUBLIC_CLIENT,
            "redirect_uri": origin + "/login",
            "response_type": "code",
            "scope": "openid",
            "response_mode": "query",
            "code_challenge_method": "S256",
        }
        if any(fields.get(key) != value for key, value in required.items()):
            raise HTTPException(400, "Invalid synthetic authorization request")
        attempt = secrets.token_urlsafe(32)
        attempts[attempt] = (fields, time.time() + 60)
        buttons = "".join(
            f'<button name="subject" value="{name}">Continue as synthetic {name}</button>'
            for name in PRINCIPALS
        )
        return HTMLResponse(
            "<!doctype html><title>Synthetic enterprise SSO</title>"
            "<h1>Synthetic enterprise SSO</h1>"
            f'<form method="post" action="{OIDC_PREFIX}/auth">'
            f'<input type="hidden" name="attempt" value="{attempt}">{buttons}</form>',
            headers={"Cache-Control": "no-store"},
        )

    @app.post(OIDC_PREFIX + "/auth")
    async def select_subject(request: Request) -> RedirectResponse:
        fields = unique_fields((await request.body()).decode("ascii"))
        attempt = attempts.pop(fields.get("attempt", ""), None)
        if fields.get("subject") not in PRINCIPALS or attempt is None or attempt[1] < time.time():
            raise HTTPException(400, "Invalid synthetic login attempt")
        code = secrets.token_urlsafe(32)
        codes[code] = AuthorizationCode(
            fields["subject"], attempt[0]["code_challenge"], time.time() + 60
        )
        return RedirectResponse(
            origin
            + "/login?"
            + urlencode({"code": code, "state": attempt[0]["state"], "iss": issuer}),
            status_code=303,
            headers={"Cache-Control": "no-store"},
        )

    @app.post(OIDC_PREFIX + "/token")
    async def token(request: Request) -> JSONResponse:
        fields = unique_fields((await request.body()).decode("ascii"))
        code = codes.pop(fields.get("code", ""), None)
        proof = fields.get("code_verifier", "")
        challenge = urlsafe_b64encode(sha256(proof.encode()).digest()).rstrip(b"=").decode()
        if (
            code is None
            or code.expires_at < time.time()
            or not secrets.compare_digest(challenge, code.challenge)
        ):
            raise HTTPException(400, "Invalid synthetic code exchange")
        if code.subject not in ISSUER_SUBJECTS:
            raise HTTPException(400, "Synthetic subject is not an ordinary participant")
        access_token = secrets.token_urlsafe(32)
        tokens[access_token] = (code.subject, int(time.time()) + 600)
        return JSONResponse(
            {"access_token": access_token, "token_type": "Bearer", "expires_in": 600},
            headers={"Cache-Control": "no-store"},
        )

    @app.get("/{asset_path:path}")
    def frontend_asset(asset_path: str) -> FileResponse:
        if (
            asset_path == "v1"
            or asset_path.startswith("v1/")
            or asset_path.startswith("synthetic-oidc")
        ):
            raise HTTPException(404)
        candidate = (frontend / asset_path).resolve()
        if not candidate.is_relative_to(frontend):
            raise HTTPException(404)
        return FileResponse(candidate if candidate.is_file() else frontend / "index.html")


def _pending_confirmations(dsn: str) -> tuple[UUID, ...]:
    with psycopg.connect(dsn) as connection:
        rows = connection.execute(
            """SELECT c.id FROM platform_agent.action_confirmations c
               WHERE NOT EXISTS (
                 SELECT 1 FROM platform_agent.action_executions e WHERE e.invocation_id = c.id
               )"""
        ).fetchall()
    return tuple(row[0] for row in rows)


def test_ordinary_runtime_browser_uses_real_flowable(
    installed_forwarding_gateway: Path,
    ordinary_runtime_database: str,
    tmp_path: Path,
) -> None:
    user = os.environ.get("S3_FLOWABLE_USER")
    password = os.environ.get("S3_FLOWABLE_PASSWORD")
    if os.environ.get("S3_FLOWABLE_URL") != FLOWABLE_URL or not user or not password:
        pytest.fail("S3_FLOWABLE_URL/USER/PASSWORD required: real Flowable must not be skipped")
    playwright = os.environ.get("PLAYWRIGHT_MODULE")
    if not playwright or not Path(playwright).exists():
        pytest.fail("PLAYWRIGHT_MODULE required: browser evidence must not be skipped")
    dsn = ordinary_runtime_database
    engine = WorkflowEngineAdapter(FLOWABLE_URL, user, password)
    assert engine.health(str(uuid4())).error is None
    port = _free_port()
    origin = f"http://127.0.0.1:{port}"
    frontend = _build_frontend(origin)
    source = publication_scenario(dsn, operations=("instances", "start", "task_action"))
    services = source.services
    starter, reviewer = source.other, source.subject
    human = services.testing.queries.human
    runtime = human.runtime
    query_candidate, start_candidate, task_candidate = source.candidate, *source.companions
    field_id = str(source.version.blueprint.fields[0].id)
    roles = PlatformRoleService(PostgresPlatformRoleRepository(dsn))
    publication_test = roles.create_role(
        code="ordinary-browser-test", name="Browser publication test"
    )
    roles.assign_user(publication_test.id, starter.id)
    source.access.replace_role_policies(
        PermissionDomain.PLATFORM,
        publication_test.id,
        (
            PermissionPolicy(
                uuid4(),
                publication_test.id,
                PermissionDomain.PLATFORM,
                "test",
                "business_publication",
                DecisionEffect.ALLOW,
                environment="TEST",
            ),
        ),
        expected_version=source.access.policy_snapshot().version,
        actor_id=reviewer.id,
    )
    deployed = RuntimeService(runtime, human.versions).deploy(
        source.version.business_id,
        source.version.id,
        actor_id=reviewer.id,
        key="ordinary-browser-deploy",
        trace_id=uuid4(),
    )
    publication_worker = RuntimeDispatcher(
        runtime, engine, human.authorization, admission=services.actions
    )
    assert publication_worker.dispatch(deployed.id).state == "succeeded"
    services.testing.query(query_candidate.id, subject=reviewer, trace_id=uuid4())
    query_publication = services.publications.publish(
        query_candidate.id, subject=reviewer, trace_id=uuid4()
    )
    publication_start = services.actions.enqueue_test(
        start_candidate.id,
        StartActionInput(
            deployment_id=deployed.target_id,
            confirmed=True,
            idempotency_key="ordinary-browser-publication-start",
            fields={field_id: "Publication start evidence"},
        ),
        subject=starter,
        trace_id=uuid4(),
    )
    assert publication_worker.dispatch(publication_start.command_id).state == "succeeded"
    services.action_testing.record(publication_start.id, subject=starter, trace_id=uuid4())
    start_publication = services.publications.publish(
        start_candidate.id, subject=reviewer, trace_id=uuid4()
    )
    publication_instance = runtime.instance(runtime.receipt(publication_start.command_id).target_id)
    (publication_task,) = TaskObserver(human, engine).synchronize(publication_instance.id)
    publication_task_command = services.actions.enqueue_test(
        task_candidate.id,
        TaskActionInput(
            task_id=publication_task.id,
            action="complete",
            expected_revision=publication_task.revision,
            idempotency_key="ordinary-browser-publication-complete",
            confirmed=True,
            comment="",
            fields={field_id: "Publication task evidence"},
        ),
        subject=reviewer,
        trace_id=uuid4(),
    )
    assert (
        TaskDispatcher(services.testing.queries.actions, engine, admission=services.actions)
        .dispatch(publication_task_command.command_id)
        .state
        == "succeeded"
    )
    services.action_testing.record(publication_task_command.id, subject=reviewer, trace_id=uuid4())
    task_publication = services.publications.publish(
        task_candidate.id, subject=reviewer, trace_id=uuid4()
    )
    grant_agent_authoring(dsn, source)
    assembly = assembly_service(dsn, source)
    policy = ResourceReference(resource_id=uuid4(), version="ordinary-browser-marker/1")
    agent = assembly.create(
        AgentConfiguration(
            name="Ordinary runtime agent",
            instruction="Offer the marked capability. The marker is not confirmation.",
            publication_ids=(query_publication.id, start_publication.id, task_publication.id),
            model_policy=policy,
        ),
        subject=reviewer,
        trace_id=uuid4(),
    )
    version = assembly.freeze(agent.id, agent.revision, subject=reviewer, trace_id=uuid4())
    entry_role = roles.create_role(code="ordinary-browser-entry", name="Ordinary browser entry")
    roles.assign_user(entry_role.id, reviewer.id)
    source.access.replace_role_policies(
        PermissionDomain.PLATFORM,
        entry_role.id,
        tuple(
            PermissionPolicy(
                uuid4(),
                entry_role.id,
                PermissionDomain.PLATFORM,
                action,
                "agent_test_runtime",
                DecisionEffect.ALLOW,
                environment="TEST",
            )
            for action in ("test", "deploy")
        ),
        expected_version=source.access.policy_snapshot().version,
        actor_id=reviewer.id,
    )
    administration = AgentRuntimeAdministration(
        PostgresAgentEntryRepository(dsn),
        assembly.repository,
        assembly.authority,
        PostgresBusinessRoleRepository(dsn),
    )
    configured = administration.configure(
        agent.id,
        version.id,
        0,
        AgentEntryPolicy(
            access=HumanEntrySelector(user_ids=(starter.id, reviewer.id)),
            test_audience_user_ids=(starter.id, reviewer.id),
            channels=("web", "h5"),
        ),
        subject=reviewer,
        trace_id=uuid4(),
    )
    availability = AgentRuntimeAvailability(
        PostgresAgentAvailabilityRepository(dsn),
        administration,
        PostgresAgentRuntimeEvidenceRepository(dsn),
        PostgresAgentInvocationRepository(dsn),
        services.publications,
        AgentTestModelPolicies(
            (AgentTestModelBinding(policy, "ordinary-marker-adapter", "1.0.0", MarkerIntent()),)
        ),
    )
    conversations = ConversationService(
        PostgresConversationRepository(dsn), AgentEntryService(administration, availability)
    )
    with pytest.raises(AccessDeniedError):
        conversations.create(
            ConversationRequest(
                configuration_id=configured.id,
                channel="web",
                title="Closed before explicit availability",
                idempotency_key="browser-before-availability",
            ),
            subject=starter,
            trace_id=uuid4(),
        )
    turns = ConversationTurns(PostgresTurnRepository(dsn), conversations)
    projection = BusinessActionProjection(
        services.publications, services.testing.queries, services.testing.authorization
    )
    queries = BusinessCapabilityQueries(
        services.publications, services.testing.queries, services.testing.authorization
    )
    model = availability.model_policies.resolve(
        policy, pool="agent_runtime", task="intent_classification", environment="TEST"
    )
    routing = ConversationRouting(
        PostgresRoutingRepository(dsn),
        turns,
        AgentRouter(conversations, queries, model, actions=projection),
        model_evidence="test_adapter",
    )
    testing = AgentRuntimeTesting(
        availability.evidence,
        conversations.entry,
        services.publications,
        availability.model_policies,
    )
    claim = testing.request(
        configured.id,
        AgentRuntimeTestRequest(
            expected_configuration_revision=configured.revision,
            channel="web",
            user_input="query-evidence",
            idempotency_key="ordinary-browser-query-evidence",
        ),
        subject=reviewer,
        trace_id=uuid4(),
    )
    invocations = AgentInvocationService(PostgresAgentInvocationRepository(dsn), routing, queries)
    IdentityService(PostgresIdentityRepository(dsn)).bind_identity(
        platform_user_id=starter.id, issuer="https://http.example.test", subject="admin"
    )
    tokens: dict[str, tuple[str, int]] = {}
    authority = services.publications.authority
    app = create_app(
        access_application=AccessApplication(
            authority.repository,
            authority.directory,
            BrowserTokenVerifier(tokens),
            authority.authorization,
        )
    )
    app.state.conversation_service = conversations
    confirmations = ConversationActions(
        PostgresActionConfirmationRepository(dsn), routing, projection
    )
    execution = ConversationActionExecution(PostgresActionExecutionRepository(dsn), confirmations)
    app.state.conversation_actions = confirmations
    app.state.conversation_action_execution = execution
    app.state.agent_invocations = invocations
    app.state.conversation_turns = turns
    app.state.conversation_interactions = ConversationInteractionService(
        PostgresRoutingRepository(dsn),
        turns,
        queries,
        availability.model_policies,
        actions=projection,
    )
    app.state.runtime_service = RuntimeService(runtime, human.versions)
    app.state.task_action_service = services.testing.queries.actions
    app.state.runtime_diagnostics = PostgresRuntimeDiagnostics(dsn)
    _mount_browser(app, origin, frontend, tokens)
    context_key, forward_key = secrets.token_bytes(32), secrets.token_bytes(32)
    app.state.gateway_forward_verifier = GatewayForwardVerifier(forward_key)
    capabilities = {item.publication_id: item for item in version.capabilities}
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(("127.0.0.1", port))
    listener.listen(128)
    server = uvicorn.Server(
        uvicorn.Config(
            app,
            loop="asyncio",
            http="h11",
            ws="none",
            lifespan="off",
            log_config=None,
            log_level="error",
            access_log=False,
        )
    )
    server_thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    server_thread.start()
    try:
        deadline = time.monotonic() + 20
        while True:
            with socket.socket() as probe:
                probe.settimeout(0.2)
                if probe.connect_ex(("127.0.0.1", port)) == 0:
                    break
            if time.monotonic() >= deadline:
                pytest.fail("isolated Runtime browser server did not start")
            time.sleep(0.05)
        with live_gateway_for_bindings(
            installed_forwarding_gateway,
            tmp_path,
            origin,
            context_key,
            forward_key,
            (
                (capabilities[query_publication.id], "query"),
                (capabilities[start_publication.id], "action"),
                (capabilities[task_publication.id], "action"),
            ),
        ) as gateway_endpoint:
            evidence = AgentRuntimeTestWorker(
                testing, invocations, gateway_endpoint, context_key
            ).run(claim.id)
            assert evidence.state == "passed" and evidence.coverage.kind == "selected_query"
            with pytest.raises(AccessDeniedError):
                conversations.create(
                    ConversationRequest(
                        configuration_id=configured.id,
                        channel="web",
                        title="Evidence is not availability",
                        idempotency_key="browser-evidence-is-not-entry",
                    ),
                    subject=starter,
                    trace_id=uuid4(),
                )
            availability.deploy(
                configured.id,
                AgentRuntimeDeployRequest(
                    expected_configuration_revision=configured.revision,
                    expected_availability_revision=0,
                    result_id=evidence.id,
                ),
                subject=reviewer,
                trace_id=uuid4(),
            )
            gateway = ConversationActionDispatcher(execution, gateway_endpoint, context_key)
            runtime_dispatcher = RuntimeDispatcher(
                runtime, engine, human.authorization, admission=execution
            )
            task_dispatcher = TaskDispatcher(
                services.testing.queries.actions, engine, admission=execution
            )
            router_worker = ConversationRuntimeWorker(
                PostgresRoutingRepository(dsn),
                turns,
                queries,
                availability.model_policies,
                actions=projection,
            )
            stop = threading.Event()
            worker_log = ROOT / ".local" / "s5-browser" / "runtime-api" / "worker.log"
            worker_log.unlink(missing_ok=True)

            def note(message: str) -> None:
                worker_log.parent.mkdir(parents=True, exist_ok=True)
                with worker_log.open("a", encoding="utf-8") as handle:
                    handle.write(message + "\n")

            def consume() -> None:
                while not stop.is_set():
                    try:
                        router_worker.run_once()
                    except Exception as error:
                        note(f"runtime-route {type(error).__name__}")
                    for invocation_id in _pending_confirmations(dsn):
                        try:
                            result = gateway.dispatch(invocation_id)
                            note(f"gateway {result.status}")
                        except Exception as error:
                            note(f"runtime-gateway {type(error).__name__}")
                    try:
                        receipts = runtime_dispatcher.run_once()
                        if receipts:
                            note(
                                "runtime "
                                + ",".join(f"{item.kind}:{item.state}" for item in receipts)
                            )
                    except Exception as error:
                        note(f"runtime-dispatch {type(error).__name__}")
                    for instance in runtime.active_instances():
                        try:
                            TaskObserver(human, engine).synchronize(instance.id)
                        except Exception as error:
                            print(f"runtime-observe {type(error).__name__}", flush=True)
                    try:
                        completed = task_dispatcher.run_once()
                        if completed:
                            note(
                                "task "
                                + ",".join(f"{item.kind}:{item.state}" for item in completed)
                            )
                    except Exception as error:
                        note(f"task-dispatch {type(error).__name__}")
                    stop.wait(0.2)

            threading.Thread(target=consume, name="ordinary-runtime-worker", daemon=True).start()
            head = subprocess.run(
                ["git", "rev-parse", "--short", "HEAD"],
                cwd=ROOT,
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()
            completed = subprocess.run(
                ["node", str(ROOT / "tools" / "frontend-s5-runtime-browser.cjs")],
                cwd=ROOT,
                env={
                    **os.environ,
                    "S5_RUNTIME_ORIGIN": origin,
                    "S5_RUNTIME_CONFIGURATION": str(configured.id),
                    "S5_HEAD": head,
                    "PLAYWRIGHT_MODULE": playwright,
                },
                check=False,
                capture_output=True,
                encoding="utf-8",
                errors="replace",
            )
            stop.set()
            if completed.returncode != 0:
                pytest.fail(completed.stdout[-4000:] + completed.stderr[-4000:])
    finally:
        server.should_exit = True
        server_thread.join(timeout=10)
