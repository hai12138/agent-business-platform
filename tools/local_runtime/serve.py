# ruff: noqa: E501, E402, E731, B007
# mypy: ignore-errors
"""Local core-chain API with the Agent runtime (TEST, fictional data): repository launcher.

Reproduces the reviewed private launcher (API process, loopback callback listener, pinned forwarding
Gateway, one worker process with the sequential worker loop) but reads every path and secret-file
location from the private runtime profile (`.local/runtime-profile.json`, see
infra/local-runtime/runtime-profile.example.json) and verifies the runtime directory against its
build manifest instead of hash pins. Emits only finite metadata; no credential, key, setting,
request/response body or message.

    serve.py {candidate|preflight|worker} [--profile PATH] [--resolve]

`--resolve` prints the effective configuration (paths, argument names, workers) without importing the
platform or touching anything.
"""

from __future__ import annotations

import argparse
import atexit
import hashlib
import json
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.local_runtime.profile import DEFAULT_PROFILE, RuntimeProfile  # noqa: E402
from tools.local_runtime.profile import load as load_profile

MODES = ("candidate", "preflight", "worker")
RUNTIME_HOLDER: dict = {}
START_ENVIRONMENT = dict(os.environ)
WORKER_ENTRY: Path | None = None  # the container entry points the supervisor at itself
PROFILE: RuntimeProfile
HERE: Path
EVENTS: Path
SESSION_MANIFEST: Path
NODE: Path
GATEWAY: Path
ENGINE_FILE: Path
CANDIDATE: Path
PROVIDER_STAGES: Path
AGENT_POLICY_REFS: tuple[tuple[str, str], ...]
# (kind, SQL-polled) pairs the worker loop serves, in loop order, then the polled extras.
WORKER_KINDS = (
    "test_claim",
    "query",
    "action",
    "routing_eval",
    "case_generation",
    "instruction_repair",
    "failure_diagnosis",
    "evaluation_chat",
    "agent_session",
)
WORKER_EXTRAS = (
    "publication_test",
    "publication_action_test",
    "enterprise_action",
    "node_notification",
)
API_FLAGS = ("--serve", "--local-state", "--model-key-reveal", "--model-usage-approvals")


def configure(profile: RuntimeProfile) -> None:
    global PROFILE, HERE, EVENTS, SESSION_MANIFEST, NODE, GATEWAY, ENGINE_FILE, CANDIDATE
    global PROVIDER_STAGES, AGENT_POLICY_REFS
    PROFILE = profile
    if profile.container_installation:
        from agent_platform_api.knowledge_engine import origins

        origins.configure_container(("platform", "ragflow"), ("ragflow", 9380))
    HERE = profile.state_dir
    EVENTS = HERE / "worker-events.jsonl"
    SESSION_MANIFEST = profile.file("agent_session_manifest")
    NODE = profile.file("node")
    GATEWAY = profile.file("gateway_dir")
    ENGINE_FILE = profile.file("workflow_engine_file")
    CANDIDATE = profile.candidate_root
    PROVIDER_STAGES = profile.file("provider_stages_file")
    AGENT_POLICY_REFS = tuple((a, b) for a, b in (profile.optional("agent.model_policies") or []))


def parse_arguments(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("mode", choices=MODES)
    parser.add_argument("--profile", type=Path, default=REPO_ROOT / DEFAULT_PROFILE)
    parser.add_argument("--resolve", action="store_true")
    return parser.parse_args(argv)


def api_launch_profile() -> Path:
    """The launch profile handed to the API: the build's, or a rehearsal profile with other ports."""
    rehearsal = PROFILE.rehearsal
    if rehearsal:
        return Path(rehearsal["api_profile"])
    return CANDIDATE / "infra/local-acceptance/profile.example.json"


def api_arguments() -> list[str]:
    """The arguments handed to tools.local_acceptance.api.main (paths from the profile)."""
    return [
        "--serve",
        "--profile",
        str(api_launch_profile()),
        "--local-state",
        "--operator-record",
        str(PROFILE.file("launch.operator_record")),
        "--certificate",
        str(PROFILE.file("launch.certificate")),
        "--private-key",
        str(PROFILE.file("launch.private_key")),
        "--credential-master-key-file",
        str(PROFILE.file("launch.credential_master_key_file")),
        "--model-key-reveal",
        "--model-usage-approvals",
        "--dsh-artifact-manifest",
        str(PROFILE.file("launch.dsh_artifact_manifest")),
    ]


def resolve(mode: str) -> dict:
    """Effective configuration for `mode`; locations only, never file contents or pinned digests."""

    def entry(dotted: str) -> dict:
        path = PROFILE.file(dotted)
        return {"path": str(path), "exists": path.exists()}

    return {
        "mode": mode,
        "candidate_root": str(CANDIDATE),
        "installation_root": str(PROFILE.installation_root),
        "state_dir": str(HERE),
        "workers_enabled": PROFILE.workers_enabled,
        "rehearsal": PROFILE.rehearsal,
        "sys_path": [
            str(CANDIDATE),
            str(CANDIDATE / "apps/api"),
            str(CANDIDATE / "services/workflow-adapter"),
        ],
        "api_arguments": api_arguments(),
        "api_flags": list(API_FLAGS),
        "environment_overrides": {
            "PLATFORM_ACCOUNT_LABEL_READER_FILE": str(PROFILE.file("account_label_reader_file")),
            "PLATFORM_IDENTITY_ADMIN_FILE": str(PROFILE.file("identity_admin_file")),
        },
        "agent_model_policies": [list(item) for item in AGENT_POLICY_REFS],
        "litellm_policy_resource": PROFILE.get("agent.litellm_policy_resource"),
        "workers": list(WORKER_KINDS) + list(WORKER_EXTRAS),
        "worker_process": [
            sys.executable,
            "-I",
            "-B",
            str(Path(__file__).resolve()),
            "worker",
            "--profile",
            str(PROFILE.path),
        ],
        "events_file": str(EVENTS),
        "provider_stages_file": str(PROVIDER_STAGES),
        "gateway": {
            "node": str(NODE),
            "entry": str(GATEWAY / "gateway.mjs"),
            "state_dir": str(HERE / "gateway"),
        },
        "agent_session_manifest": entry("agent_session_manifest"),
        "workflow_engine_file": entry("workflow_engine_file"),
        "content": {
            "facts_file": entry("content.facts_file"),
            "normal_facts_file": entry("content.normal_facts_file"),
            "ca_bundle": entry("content.ca_bundle"),
            "engine_token_file": entry("content.engine_token_file"),
            "engine_origin": PROFILE.get("content.engine_origin"),
            "broker_origin": PROFILE.get("content.broker_origin"),
        },
        "connector": {
            "dir": str(PROFILE.file("connector.dir")),
            "api_port": PROFILE.get("connector.api_port"),
            "postgres_port": PROFILE.get("connector.postgres_port"),
            "postgres_database": PROFILE.get("connector.postgres_database"),
        },
        "calendar": {
            key: str(PROFILE.file("calendar." + key))
            for key in ("opening_hours_wheel", "candidate_site", "pytz_wheel")
        },
        "launch": {
            key: str(PROFILE.file("launch." + key))
            for key in (
                "operator_record",
                "certificate",
                "private_key",
                "credential_master_key_file",
                "dsh_artifact_manifest",
            )
        },
        "pins": sorted(PROFILE.pins),
        "startup_record": str(HERE / f"startup-{mode}-<random>.json"),
    }


def write_new(path: Path, value: dict) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        stream.write(json.dumps(value) + "\n")


_events_lock = threading.Lock()


def event(kind: str, identity: object, outcome: str, **extra: object) -> None:
    record = {
        "t": datetime.now(UTC).isoformat(),
        "kind": kind,
        "id": str(identity),
        "outcome": outcome,
    } | {k: str(v) for k, v in extra.items()}
    with _events_lock:
        descriptor = os.open(EVENTS, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600)
        with os.fdopen(descriptor, "a", encoding="utf-8") as stream:
            stream.write(json.dumps(record) + "\n")


def finite(error: Exception) -> str:
    """Platform errors carry bounded codes; anything else is reported by class only."""
    from agent_platform_api.agent.errors import AgentError
    from agent_platform_api.model_credentials.domain import CredentialError
    from agent_platform_api.provider_execution.domain import ExecutionError

    if isinstance(error, (AgentError, ExecutionError, CredentialError)):
        code = getattr(error, "code", None) or (error.args[0] if error.args else "")
        if isinstance(code, str) and code.replace("_", "").isalnum() and len(code) <= 80:
            return f"{type(error).__name__}:{code}"
    return type(error).__name__


class WorkerSupervisor:
    """Runs the worker loop in its own OS process (own GIL); restarts it with backoff."""

    def __init__(self, endpoint: str, context_key: bytes) -> None:
        self.endpoint, self.context_key = endpoint, context_key
        self.process: subprocess.Popen | None = None
        self.stopping = False
        self.started = threading.Event()

    def pid(self) -> int | None:
        return (
            self.process.pid if self.process is not None and self.process.poll() is None else None
        )

    def run(self) -> None:
        backoff = 1.0
        while not self.stopping:
            began = time.monotonic()
            self.process = subprocess.Popen(
                [
                    sys.executable,
                    "-I",
                    "-B",
                    str(WORKER_ENTRY or Path(__file__).resolve()),
                    "worker",
                    "--profile",
                    str(PROFILE.path),
                ],
                cwd=HERE,
                env=START_ENVIRONMENT,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                text=True,
            )
            assert self.process.stdin is not None
            self.process.stdin.write(
                json.dumps({"endpoint": self.endpoint, "context_key": self.context_key.hex()})
                + "\n"
            )
            self.process.stdin.flush()
            (HERE / "worker.pid").write_text(
                json.dumps(
                    {
                        "pid": self.process.pid,
                        "api_pid": os.getpid(),
                        "started": datetime.now(UTC).isoformat(),
                    }
                )
                + "\n"
            )
            event("worker", self.process.pid, "started", api_pid=os.getpid())
            self.started.set()
            code = self.process.wait()
            if self.stopping:
                return
            event("worker", self.process.pid, "exited", code=code)
            backoff = 1.0 if time.monotonic() - began > 60 else min(backoff * 2, 60.0)
            time.sleep(backoff)

    def stop(self) -> None:
        self.stopping = True
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()


def loopback_listener(app) -> str:
    import uvicorn

    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(("127.0.0.1", 0))
    listener.listen(64)
    server = uvicorn.Server(
        uvicorn.Config(
            app,
            loop="asyncio",
            http="h11",
            ws="none",
            lifespan="off",
            log_config=None,
            log_level="critical",
            access_log=False,
        )
    )
    threading.Thread(
        target=server.run,
        kwargs={"sockets": [listener]},
        daemon=True,
        name="agent-gateway-callback",
    ).start()
    return f"http://127.0.0.1:{listener.getsockname()[1]}"


def start_gateway(
    callback: str, context_key: bytes, forward_key: bytes, bindings: list, port: int = 0
) -> tuple[str, subprocess.Popen]:
    state = HERE / "gateway"
    state.mkdir(mode=0o700, exist_ok=True)
    run = state / f"run-{uuid4().hex[:8]}"
    run.mkdir(mode=0o700)
    configuration = run / "gateway.json"
    write_new(
        configuration,
        {
            "bindings": bindings,
            "platform_callback_url": callback + "/internal/agent-invocations/execute",
            "callback_timeout_ms": 25000,
        },
    )
    process = subprocess.Popen(
        [
            str(NODE),
            str(GATEWAY / "gateway.mjs"),
            str(port),
            str(configuration),
            str(run / "state"),
        ],
        cwd=run,
        env={
            "DSH_GATEWAY_CONTEXT_KEY": context_key.hex(),
            "DSH_PLATFORM_FORWARD_KEY": forward_key.hex(),
        },
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    atexit.register(lambda: process.poll() is None and process.terminate())
    port = json.loads(process.stdout.readline())["port"]
    threading.Thread(target=lambda: [None for _ in process.stdout], daemon=True).start()
    return f"http://127.0.0.1:{port}", process


def watch_bindings(
    callback: str,
    context_key: bytes,
    forward_key: bytes,
    endpoint: str,
    holder: dict,
    current_bindings,
    quiet,
    interval: float = 30.0,
) -> None:
    """Local deployment: regenerate the Gateway bindings when the configured set changes.

    The restart reuses the startup path, the same keys, callback and port, and only happens when
    no Query/Action dispatch is in flight. Every check that changes something is recorded.
    """
    port = int(endpoint.rsplit(":", 1)[1])
    while True:
        time.sleep(interval)
        try:
            wanted = current_bindings()
            if wanted == holder["bindings"]:
                continue
            if not quiet():
                event("gateway", "bindings", "deferred", reason="dispatch_in_flight")
                continue
            old = holder["process"]
            old.terminate()
            old.wait(timeout=15)
            holder["endpoint"], holder["process"] = start_gateway(
                callback, context_key, forward_key, wanted, port
            )
            holder["bindings"] = wanted
            event("gateway", holder["process"].pid, "rebound", bindings=len(wanted))
        except Exception as error:  # noqa: BLE001 -- keep watching; the next tick retries
            event("gateway", "bindings", "error", error=type(error).__name__)


def load_observer_class():
    from tools.local_runtime.bounded_observer import BoundedObserver

    return BoundedObserver


def worker_loop(app, endpoint: str, context_key: bytes, dsn: str) -> None:
    import psycopg

    session_observer = load_observer_class()(PROVIDER_STAGES)

    from agent_platform_api.agent.action_dispatch import ConversationActionDispatcher
    from agent_platform_api.agent.failure_diagnosis_worker import AgentFailureDiagnosisWorker
    from agent_platform_api.agent.instruction_repair_worker import AgentInstructionRepairWorker
    from agent_platform_api.agent.invocation_dispatch import AgentInvocationDispatcher
    from agent_platform_api.agent.routing_case_worker import AgentRoutingCaseGenerationWorker
    from agent_platform_api.agent.routing_evaluation_worker import AgentRoutingEvaluationWorker
    from agent_platform_api.agent.runtime_evidence_worker import AgentRuntimeTestWorker
    from agent_platform_api.dsh.profile import DshGatewayProfile

    services = app.state.agent_runtime_services
    profile = DshGatewayProfile.PLATFORM_FORWARDING
    tests = AgentRuntimeTestWorker(
        services.testing, services.invocations, endpoint, context_key, profile=profile
    )
    evaluations = AgentRoutingEvaluationWorker(
        services.routing_evaluations, services.invocations.routing
    )
    case_generations = AgentRoutingCaseGenerationWorker(services.routing_case_generations)
    instruction_repairs = AgentInstructionRepairWorker(services.instruction_repairs)
    failure_diagnoses = AgentFailureDiagnosisWorker(services.failure_diagnoses)
    queries = AgentInvocationDispatcher(
        services.invocations, endpoint, context_key, profile=profile
    )
    from agent_platform_api.agent.publication_query_tests import PublicationQueryTestWorker
    from agent_platform_api.persistence.invocation_repository import PostgresInvocationRepository

    publication_tests = PublicationQueryTestWorker(
        app.state.publication_services.publications,
        services.invocations.queries,
        PostgresInvocationRepository(dsn),
    )
    from agent_platform_api.agent.enterprise_actions import EnterpriseActionWorker
    from agent_platform_api.agent.publication_action_tests import PublicationActionTestWorker

    capability_runtime = getattr(app.state, "capability_runtime", None)
    if capability_runtime is not None:
        services.invocations.queries.attach_capabilities(capability_runtime)
        services.execution.attach_enterprise(services.invocations.queries)
    publication_action_tests = PublicationActionTestWorker(
        app.state.publication_services.publications,
        services.invocations.queries,
        PostgresInvocationRepository(dsn),
    )
    enterprise_actions = EnterpriseActionWorker(
        services.execution, PostgresInvocationRepository(dsn)
    )
    from agent_platform_api.runtime.node_notifications import NodeNotificationWorker

    node_notifications = NodeNotificationWorker(dsn)
    from agent_platform_api.runtime.reminders import ReminderWorker

    reminders = ReminderWorker(dsn)
    from agent_platform_api.visitor.retention import VisitorRetentionWorker

    visitor_retention = VisitorRetentionWorker(dsn)
    from agent_platform_api.launcher_extras import start_worker_extras

    start_worker_extras(app, dsn, event, finite)
    actions = ConversationActionDispatcher(
        services.execution, endpoint, context_key, profile=profile
    )
    sql = {
        "test_claim": "SELECT c.id FROM platform_agent.runtime_test_claims c LEFT JOIN "
        "platform_agent.runtime_test_attempts a ON a.claim_id=c.id WHERE a.id IS NULL",
        "query": "SELECT i.id FROM platform_agent.invocations i LEFT JOIN platform_agent.query_receipts r "
        "ON r.invocation_id=i.id LEFT JOIN platform_agent.runtime_test_attempts a "
        "ON a.conversation_id=i.conversation_id WHERE r.invocation_id IS NULL AND a.id IS NULL "
        "AND i.source_kind IS DISTINCT FROM 'agent_session'",
        "action": "SELECT c.id FROM platform_agent.action_confirmations c LEFT JOIN "
        "platform_agent.action_executions e ON e.invocation_id=c.id LEFT JOIN "
        "platform_agent.enterprise_action_executions ee ON ee.invocation_id=c.id "
        "WHERE e.id IS NULL AND ee.id IS NULL",
        "routing_eval": "SELECT r.id FROM platform_agent.routing_evaluation_runs r WHERE "
        "(SELECT count(*) FROM platform_agent.routing_evaluation_results x WHERE x.run_id=r.id) "
        "< jsonb_array_length(r.payload->'cases')",
        "case_generation": "SELECT g.id FROM platform_agent.routing_case_generations g LEFT JOIN "
        "platform_agent.routing_case_results r ON r.generation_id=g.id "
        "WHERE r.id IS NULL",
        "instruction_repair": "SELECT g.id FROM platform_agent.instruction_repairs g LEFT JOIN "
        "platform_agent.instruction_repair_results r ON r.repair_id=g.id "
        "WHERE r.id IS NULL",
        "failure_diagnosis": "SELECT g.id FROM platform_agent.failure_diagnoses g LEFT JOIN "
        "platform_agent.failure_diagnosis_results r ON r.diagnosis_id=g.id "
        "WHERE r.id IS NULL",
        "evaluation_chat": "SELECT l.id FROM platform_agent.routing_evaluation_chat_turns l JOIN "
        "platform_conversation.turns t ON t.id=l.turn_id WHERE t.status='accepted'",
    }

    def pending(kind: str) -> list[UUID]:
        with psycopg.connect(dsn) as db:
            db.execute("SET TRANSACTION READ ONLY")
            return [row[0] for row in db.execute(sql[kind]).fetchall()]

    seen: dict[str, set] = {kind: set(pending(kind)) for kind in sql}
    # A routing evaluation that never started a case (no result, no case conversation) made no model
    # call, so it is safe to run after a restart; one left over would block the owner's next run.
    with psycopg.connect(dsn) as db:
        db.execute("SET TRANSACTION READ ONLY")
        never_started = {
            row[0]
            for row in db.execute(
                "SELECT r.id FROM platform_agent.routing_evaluation_runs r WHERE NOT EXISTS "
                "(SELECT 1 FROM platform_agent.routing_evaluation_results x WHERE x.run_id=r.id) "
                "AND NOT EXISTS (SELECT 1 FROM platform_agent.routing_evaluation_conversations c "
                "WHERE c.run_id=r.id)"
            ).fetchall()
        }
    seen["routing_eval"] -= never_started
    seen["turn"] = set()
    event("loop", "start", "ok", **{k: len(v) for k, v in seen.items()})
    agent_sessions = None
    if SESSION_MANIFEST.exists():
        from agent_platform_api.agent.agent_session_host import (
            AgentSessionArtifact,
            AgentSessionHost,
        )
        from agent_platform_api.agent.agent_session_worker import DshAgentSessionWorker
        from agent_platform_api.agent.session_egress import QueryResultEgress
        from agent_platform_api.persistence.agent_session_repository import (
            PostgresAgentSessionRepository,
        )
        from agent_platform_api.persistence.egress_repository import PostgresEgressRepository
        from agent_platform_api.provider_execution.agent_session import (
            ProviderStepExecutor,
            session_model,
        )
        from agent_platform_api.provider_execution.stream_preview import StreamPublisher

        stream_publisher = StreamPublisher(dsn)
        session_repository = PostgresAgentSessionRepository(dsn)
        runtime = RUNTIME_HOLDER["runtime"]
        governed = RUNTIME_HOLDER["governed"]

        def session_destination(reference):
            scope = governed._scope(runtime, reference)
            model = runtime.policy(scope.registry_id) if scope is not None else None
            return None if model is None else model.destination.resource_id

        from agent_platform_api.agent.agent_session_read import AgentSessionReader

        app.state.agent_session_reader = AgentSessionReader(services.turns, session_repository)

        from agent_platform_api.agent.routing import ConversationRouting

        base = services.invocations.routing
        evaluation_link = lambda conversation: (
            services.routing_evaluations.repository.conversation_link(conversation) is not None
        )
        session_args = dict(
            repository=session_repository,
            host=AgentSessionHost(AgentSessionArtifact.from_manifest(SESSION_MANIFEST)),
            steps=ProviderStepExecutor(
                runtime,
                lambda ref: governed._scope(runtime, ref),
                observer=session_observer,
                stream=stream_publisher,
            ),
            invocations=services.invocations,
            dispatcher=queries,
            model=lambda context: session_model(runtime, context.layers[1].model_policy),
            entry=session_repository.entry_configuration,
            egress=QueryResultEgress(
                lambda business, version: (
                    services.invocations.queries.queries.human.versions.version(
                        business, version
                    ).blueprint.fields
                ),
                PostgresEgressRepository(dsn).policies,
                session_destination,
            ),
            evaluation_link=evaluation_link,
            evidence_link=session_repository.is_runtime_test_conversation,
            attachments=getattr(app.state, "agent_attachments", None),
            knowledge=getattr(app.state, "agent_knowledge", None),
        )
        from agent_platform_api.launcher_extras import session_extras

        session_args.update(session_extras(app, session_args["egress"], dsn, event))
        evaluations.sessions = DshAgentSessionWorker(
            enabled=None,
            routing=ConversationRouting(
                base.repository,
                base.turns,
                base.router,
                model_evidence=base.model_evidence,
                read_latch="shared",
            ),
            offers=None,
            **session_args,
        )
        agent_sessions = DshAgentSessionWorker(
            enabled=None,
            routing=base,
            offers=services.confirmations,
            turn_end=stream_publisher.turn_end,
            **session_args,
        )
        tests.sessions = agent_sessions
        from agent_platform_api.persistence.agent_session_repository import PENDING_TURNS_CORE

        sql["agent_session"] = PENDING_TURNS_CORE
        # PENDING_TURNS_CORE already excludes turns with a claim or session run, so every turn it
        # returns has had no work started; UNIQUE(session_runs.turn_id) and UNIQUE(routing_claims.turn_id)
        # make a second start impossible.
        seen["agent_session"] = set()
    handlers = {
        "test_claim": tests.run,
        "query": queries.dispatch,
        "action": actions.dispatch,
        "routing_eval": evaluations.run,
        "case_generation": case_generations.run,
        "instruction_repair": instruction_repairs.run,
        "failure_diagnosis": failure_diagnoses.run,
        "evaluation_chat": evaluations.run_chat,
    }
    if agent_sessions is not None:
        handlers["agent_session"] = agent_sessions.run
    if agent_sessions is not None:
        from concurrent.futures import ThreadPoolExecutor

        session_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="agent-session")
        session_lock = threading.Lock()

        def run_session(identity) -> None:
            started = time.monotonic()
            try:
                result = agent_sessions.run(identity)
                event(
                    "agent_session",
                    identity,
                    "ok",
                    state=getattr(result, "state", None) or getattr(result, "status", None),
                    run_ms=int((time.monotonic() - started) * 1000),
                )
            except Exception as error:  # noqa: BLE001 -- finite record, never retried
                event("agent_session", identity, finite(error))

        def session_dispatch() -> None:
            connection = None
            while True:
                try:
                    if connection is None or connection.closed:
                        connection = psycopg.connect(dsn, autocommit=True)
                        connection.execute("SET default_transaction_read_only = on")
                    ids = [row[0] for row in connection.execute(sql["agent_session"]).fetchall()]
                    for identity in ids:
                        with session_lock:
                            if identity in seen["agent_session"]:
                                continue
                            seen["agent_session"].add(identity)
                        event("agent_session_pickup", identity, "ok")
                        session_pool.submit(run_session, identity)
                except Exception as error:  # noqa: BLE001
                    connection = None
                    event("agent_session_dispatch", "poll", finite(error))
                time.sleep(0.25)

        threading.Thread(
            target=session_dispatch, daemon=True, name="agent-session-dispatch"
        ).start()
    # Explicit operator recovery of already receipted Query tests; no new paid turn.
    recovery_request = HERE / "query-test-recovery-request.json"
    recovery_started = HERE / "query-test-recovery-started.json"
    while True:
        try:
            if recovery_request.exists() and not recovery_started.exists():
                value = json.loads(recovery_request.read_bytes())
                write_new(
                    recovery_started,
                    {"request_sha256": hashlib.sha256(recovery_request.read_bytes()).hexdigest()},
                )
                identifier = UUID(value["claim_id"])
                try:
                    with psycopg.connect(dsn) as db:
                        db.execute("SET TRANSACTION READ ONLY")
                        row = db.execute(
                            "SELECT t.status, i.mode, i.id, r.payload->>'result_ref' "
                            "FROM platform_agent.runtime_test_attempts a "
                            "JOIN platform_conversation.turns t ON t.id=a.turn_id "
                            "JOIN platform_agent.runtime_test_dispatches d ON d.claim_id=a.claim_id "
                            "JOIN platform_agent.invocations i ON i.id=d.invocation_id "
                            "JOIN platform_agent.query_receipts r ON r.invocation_id=i.id "
                            "WHERE a.claim_id=%s",
                            (identifier,),
                        ).fetchone()
                        assert row and row[0:2] == ("completed", "query")
                        assert (
                            str(row[2]) == value["invocation_id"] and row[3] == value["receipt_id"]
                        )
                    result = tests.run(identifier)
                    event("query_test_recovery", identifier, "ok", result_id=result.id)
                except Exception as error:
                    event("query_test_recovery", identifier, finite(error))
            for kind in (
                "test_claim",
                "query",
                "action",
                "routing_eval",
                "case_generation",
                "instruction_repair",
                "failure_diagnosis",
                "evaluation_chat",
            ):
                if kind not in handlers:
                    continue
                for identity in pending(kind):
                    if identity in seen[kind]:
                        continue
                    seen[kind].add(identity)
                    try:
                        result = handlers[kind](identity)
                        event(
                            kind,
                            identity,
                            "ok",
                            state=getattr(result, "state", None) or getattr(result, "status", None),
                        )
                    except Exception as error:  # noqa: BLE001 -- finite record, never retried
                        event(kind, identity, finite(error))
            for invocation_id in publication_tests.run_once(5):
                event("publication_test", invocation_id, "ok")
            for invocation_id in publication_action_tests.run_once(5):
                event("publication_action_test", invocation_id, "ok")
            for invocation_id in enterprise_actions.run_once(5):
                event("enterprise_action", invocation_id, "ok")
            for task_id, revision in node_notifications.run_once(20):
                event("node_notification", task_id, "ok")
            for task_id, reminder_kind in reminders.run_once(100):
                event("reminder", task_id, reminder_kind)
            try:
                purged = visitor_retention.run_once()
            except Exception as error:  # noqa: BLE001 -- finite record; the next day retries
                event("visitor_retention", "daily", finite(error))
            else:
                if purged is not None:
                    event("visitor_retention", "daily", "ok", **purged)
            for turn in (
                () if agent_sessions is not None else services.turns.repository.pending_runtime(100)
            ):
                if turn.id in seen["turn"]:
                    continue
                seen["turn"].add(turn.id)
                try:
                    response = services.worker.run(turn.id)
                    decision = getattr(response, "decision", None)
                    event(
                        "turn",
                        turn.id,
                        "ok",
                        outcome_kind=getattr(decision, "outcome", None),
                        evidence=getattr(response, "evidence_kind", None),
                    )
                except Exception as error:  # noqa: BLE001
                    event("turn", turn.id, finite(error))
        except Exception as error:  # noqa: BLE001
            event("loop", "tick", finite(error))
        time.sleep(1.0)


def gateway_probe_expected(probe: object, artifact_configured: bool) -> bool:
    """True when the approval scope and stage observer apply: the container composition (a launch
    artifact is configured). Every model call runs on the gateway transport; a configured
    composition with any other transport fails at startup."""
    from agent_platform_api.provider_execution.gateway_transport import GatewayTransport

    is_gateway = isinstance(getattr(probe, "transport", None), GatewayTransport)
    if artifact_configured:
        assert is_gateway
    return artifact_configured and is_gateway


class _NotConfigured(Exception):
    """No agent model policy is listed in the profile: the startup model gate is skipped."""


def install_composition(mode: str, build_info: dict) -> dict:
    """The platform composition shared by the local entry and the container entry: patches
    `build_agent_runtime_services` and `local_credential_server.configured_server` so the server the
    caller builds carries the real runtime wiring. Returns the mutable preflight state."""
    from agent_platform_api import local_credential_server
    from agent_platform_api import main as platform_main
    from agent_platform_api.agent.gateway_authentication import GatewayForwardVerifier
    from agent_platform_api.agent.model_policy import AgentTestModelPolicies
    from agent_platform_api.authorization.domain import Subject, SubjectKind
    from agent_platform_api.business.domain import ResourceReference
    from agent_platform_api.provider_boundary import AGENT_INTENT_EXECUTION_PROFILE
    from agent_platform_api.provider_execution.failure_diagnosis import (
        RealFailureDiagnosisProvider,
    )
    from agent_platform_api.provider_execution.governed_agent import GovernedAgentPolicyResolver
    from agent_platform_api.provider_execution.instruction_repair import (
        RealInstructionRepairProvider,
    )
    from agent_platform_api.provider_execution.governed_agent import (
        LITELLM_ADAPTER_ID,
        LITELLM_ADAPTER_VERSION,
    )
    from agent_platform_api.provider_execution.routing_cases import RealRoutingCaseProvider
    from agent_platform_api.runtime.local_runtime import WorkflowRuntimeConfiguration

    BoundedObserver = load_observer_class()
    from tools.local_acceptance import initialize, introspection
    from tools.local_runtime.approval_scope import install as install_approval_scope
    from tools.local_runtime.egress_approval import approval
    from workflow_adapter import WorkflowEngineAdapter

    initialize.ROOT = PROFILE.installation_root
    introspection.ROOT = PROFILE.installation_root
    engine = json.loads(ENGINE_FILE.read_text())
    if set(engine) != {"schema_version", "base_url", "username", "password"}:
        raise ValueError("workflow_engine_configuration")
    runtime_holder = RUNTIME_HOLDER
    litellm_resource = PROFILE.optional("agent.litellm_policy_resource")
    governed_resolver = GovernedAgentPolicyResolver(
        lambda: runtime_holder["runtime"],
        adapters={
            UUID(litellm_resource): (LITELLM_ADAPTER_ID, LITELLM_ADAPTER_VERSION),
        }
        if litellm_resource
        else {},
    )
    routing_case_provider = RealRoutingCaseProvider(lambda: runtime_holder["runtime"])
    instruction_repair_provider = RealInstructionRepairProvider(lambda: runtime_holder["runtime"])
    failure_diagnosis_provider = RealFailureDiagnosisProvider(lambda: runtime_holder["runtime"])
    runtime_holder["governed"] = governed_resolver
    original_build = platform_main.build_agent_runtime_services

    def build(dsn, publications, administration, _empty, **kwargs):
        return original_build(
            dsn,
            publications,
            administration,
            AgentTestModelPolicies((), resolver=governed_resolver),
            routing_case_models=routing_case_provider,
            routing_case_generator=routing_case_provider,
            instruction_repair_models=instruction_repair_provider,
            instruction_repair_generator=instruction_repair_provider,
            failure_diagnosis_models=failure_diagnosis_provider,
            failure_diagnosis_generator=failure_diagnosis_provider,
            **kwargs,
        )

    platform_main.build_agent_runtime_services = build
    original_factory = local_credential_server.configured_server
    state = {"preflight_valid": False}

    def factory(*args, **kwargs):
        adapter = WorkflowEngineAdapter(engine["base_url"], engine["username"], engine["password"])
        if PROFILE.workers_enabled:
            kwargs["workflow_runtime"] = WorkflowRuntimeConfiguration(
                os.environ["PLATFORM_DATABASE_URL"], adapter, adapter, adapter, adapter, adapter
            )
        if not PROFILE.workers_enabled:
            kwargs["notification_runtime_enabled"] = False  # it needs the workflow runtime
        kwargs["business_policy_management_enabled"] = True
        kwargs["business_policy_runtime_enabled"] = PROFILE.workers_enabled
        content_enabled = PROFILE.optional("content") is not None
        connector_enabled = PROFILE.optional("connector") is not None
        content_network = content_catalog = None
        if content_enabled:
            from tools.local_runtime import rc2_runtime as content_module
        if connector_enabled:
            from tools.local_runtime import connector_runtime as connector_module

        if content_enabled:
            content_configuration, content_network, content_catalog = content_module.configurations(
                PROFILE.file("content.facts_file"),
                PROFILE.pins["content.facts_file"],
                PROFILE.file("launch.certificate"),
                PROFILE.file("launch.private_key"),
                ca_bundle=PROFILE.file("content.ca_bundle"),
                engine_token_file=PROFILE.file("content.engine_token_file"),
                engine_origin=PROFILE.get("content.engine_origin"),
                broker_origin=PROFILE.get("content.broker_origin"),
                normal_facts_path=PROFILE.file("content.normal_facts_file"),
                normal_facts_sha256=PROFILE.pins["content.normal_facts_file"],
            )
            kwargs["content_live_runtime"] = content_configuration
        reader_key = "PLATFORM_ACCOUNT_LABEL_READER_FILE"
        previous_reader_path = os.environ.get(reader_key)
        os.environ[reader_key] = str(PROFILE.file("account_label_reader_file"))
        admin_key = "PLATFORM_IDENTITY_ADMIN_FILE"
        previous_admin_path = os.environ.get(admin_key)
        os.environ[admin_key] = str(PROFILE.file("identity_admin_file"))
        previous_integrations = platform_main.read_integration_settings
        from agent_platform_api.launcher_extras import operator_integration_settings

        if connector_enabled:
            settings = operator_integration_settings(
                connector_module.configuration(
                    PROFILE.file("launch.certificate"),
                    here=PROFILE.file("connector.dir"),
                    api_port=PROFILE.get("connector.api_port"),
                    postgres_port=PROFILE.get("connector.postgres_port"),
                    postgres_database=PROFILE.get("connector.postgres_database"),
                )
            )
            platform_main.read_integration_settings = lambda: settings
        try:
            server = original_factory(*args, **kwargs)
        finally:
            platform_main.read_integration_settings = previous_integrations
            if previous_reader_path is None:
                os.environ.pop(reader_key, None)
            else:
                os.environ[reader_key] = previous_reader_path
            if previous_admin_path is None:
                os.environ.pop(admin_key, None)
            else:
                os.environ[admin_key] = previous_admin_path
        app = server.config.app
        if PROFILE.workers_enabled and connector_enabled:
            connector_module.install(app, here=PROFILE.file("connector.dir"))
        if PROFILE.optional("calendar") is not None:
            from agent_platform_api.plugins.calendar_adapter import CalendarAdapter

            app.state.plugin_service.calendar = CalendarAdapter.from_artifacts(
                PROFILE.file("calendar.opening_hours_wheel"),
                PROFILE.file("calendar.candidate_site"),
                PROFILE.file("calendar.pytz_wheel"),
            )
        if PROFILE.workers_enabled:
            from agent_platform_api.automation.composition import install_sla

            install_sla(app)
            from agent_platform_api.automation.trigger_composition import install_triggers

            install_triggers(app)
        platform_main.install_release_center(app, os.environ["PLATFORM_DATABASE_URL"])
        from agent_platform_api.visitor.api import install_visitor_access

        install_visitor_access(app, os.environ["PLATFORM_DATABASE_URL"])
        from agent_platform_api.knowledge_setup.api import install_knowledge_setup

        install_knowledge_setup(
            app, os.environ["PLATFORM_DATABASE_URL"], container=PROFILE.container_installation
        )
        if content_catalog is not None:
            app.state.configured_generation_service.catalog = content_catalog
        probe = app.state.manual_connection_probe
        if gateway_probe_expected(probe, PROFILE.optional("launch.dsh_artifact_manifest") is not None):
            assert probe.thread is None
            install_approval_scope(probe, on_selected=approval(probe))
            original_execution = probe._execution
            observer = BoundedObserver(PROVIDER_STAGES)

            def observed_execution():
                credentials, service = original_execution()
                service._observer = observer
                return credentials, service

            probe._execution = observed_execution
        runtime_holder["runtime"] = probe
        app.state.governed_agent_policy_resolver = governed_resolver
        services = app.state.agent_runtime_services
        from agent_platform_api.agent.agent_session_read import AgentSessionReader
        from agent_platform_api.persistence.agent_session_repository import (
            PostgresAgentSessionRepository as _SessionRepository,
        )

        app.state.agent_session_reader = AgentSessionReader(
            services.turns, _SessionRepository(os.environ["PLATFORM_DATABASE_URL"])
        )
        from agent_platform_api.agent.turn_stream import TurnStreamHub

        app.state.turn_stream_hub = TurnStreamHub(os.environ["PLATFORM_DATABASE_URL"])
        from agent_platform_api.launcher_extras import attach_api_extras

        attach_api_extras(
            app, lambda: runtime_holder["runtime"], os.environ["PLATFORM_DATABASE_URL"]
        )
        references = tuple(
            ResourceReference(resource_id=UUID(resource_id), version=version)
            for resource_id, version in AGENT_POLICY_REFS
        )
        qualification = None
        active = None
        model_gate = "qualified"
        if not references:
            model_gate = "not_configured"
        try:
            for reference in references if references else ():
                assert (
                    services.worker.policies.resolve(
                        reference,
                        pool="agent_runtime",
                        task="intent_classification",
                        environment="TEST",
                    ).evidence.evidence_kind
                    == "real_provider"
                )
            if not references:
                raise _NotConfigured
            scope_binding = governed_resolver(references[0])
            assert scope_binding is not None
            scope = scope_binding.provider.scope()
            assert scope is not None
            active = probe.policy(scope.registry_id)
            qualification = probe.qualification(
                scope.registry_id, Subject(scope.approved_by, SubjectKind.HUMAN), uuid4()
            )
            assert qualification.test and qualification.test.status == "passed"
            assert active is not None and qualification.runtime_eligible
            assert qualification.analyst_execution_profile == "business-analyst-max/1"
            if mode == "preflight":
                from agent_platform_api.model_governance.execution import resolve_policy
                from agent_platform_api.provider_execution.domain import ExecutionError
                from agent_platform_api.provider_execution.policy_limits import (
                    PolicyUsageRepository,
                )

                # Frozen revision 1 carries the zero daily/monthly money ceilings the
                # budget-enforcement probe relies on; agent versions use revision 2.
                selected_reference = ResourceReference(
                    resource_id=UUID("cdf3fe11-c15c-4e8c-abbb-191ec4f6b0f9"), version="1"
                )
                selected_binding = governed_resolver(selected_reference)
                assert selected_binding is not None
                selected_scope = selected_binding.provider.scope()
                assert selected_scope is not None
                usage = PolicyUsageRepository(probe.dsn)
                _, candidate, _ = selected_binding.provider._candidate(selected_scope, uuid4())
                try:
                    with probe.repository.transaction():
                        probe.repository.admit(candidate)
                        usage.check(
                            resolve_policy(probe.metadata, selected_reference, "fast"), candidate
                        )
                        raise RuntimeError("zero_budget_did_not_reject")
                except ExecutionError as budget_error:
                    assert str(budget_error) == "policy_limit_daily_money"
                assert probe.repository.admission(candidate.id) is None
        except _NotConfigured:
            qualification, active = None, None
        except Exception as gate_error:  # noqa: BLE001 -- the model is verified after boot
            model_gate = "unqualified:" + type(gate_error).__name__
            qualification, active = None, None
        gateway = None
        supervisor = None
        if mode == "candidate" and PROFILE.workers_enabled:
            import psycopg

            dsn = os.environ["PLATFORM_DATABASE_URL"]
            from agent_platform_api.agent.gateway_bindings import binding_set, dispatch_in_flight

            def current_bindings() -> list:
                with psycopg.connect(dsn) as db:
                    return binding_set(db)

            def quiet() -> bool:
                with psycopg.connect(dsn) as db:
                    return not dispatch_in_flight(db)

            bindings = current_bindings()
            context_key, forward_key = secrets.token_bytes(32), secrets.token_bytes(32)
            app.state.gateway_forward_verifier = GatewayForwardVerifier(forward_key)
            callback = loopback_listener(app)
            gateway, gateway_process = start_gateway(callback, context_key, forward_key, bindings)
            binding_holder = {"bindings": bindings, "process": gateway_process, "endpoint": gateway}
            threading.Thread(
                target=watch_bindings,
                daemon=True,
                name="gateway-binding-watch",
                args=(
                    callback,
                    context_key,
                    forward_key,
                    gateway,
                    binding_holder,
                    current_bindings,
                    quiet,
                ),
            ).start()
            supervisor = WorkerSupervisor(gateway, context_key)
            atexit.register(supervisor.stop)
            threading.Thread(
                target=supervisor.run, daemon=True, name="agent-runtime-worker-supervisor"
            ).start()
            if not supervisor.started.wait(30):
                raise RuntimeError("worker_process_not_started")
        elif mode == "worker":
            import psycopg  # noqa: F401  -- fail early when the driver is missing

            dsn = os.environ["PLATFORM_DATABASE_URL"]
            handoff = json.loads(sys.stdin.readline())
            worker_endpoint, worker_key = handoff["endpoint"], bytes.fromhex(handoff["context_key"])

            def parent_gone() -> None:
                sys.stdin.read()
                os._exit(0)

            threading.Thread(target=parent_gone, daemon=True, name="worker-parent-watch").start()
        write_new(
            HERE / f"startup-{mode}-{uuid4().hex}.json",
            {
                "pid": os.getpid(),
                "implementation_commit": build_info["commit"],
                "runtime_eligible": bool(qualification and qualification.runtime_eligible),
                "model_gate": model_gate,
                "analyst_execution_profile": qualification.analyst_execution_profile
                if qualification
                else None,
                "agent_intent_profile": AGENT_INTENT_EXECUTION_PROFILE,
                "agent_model_policies": [
                    f"{resource_id}@{version}" for resource_id, version in AGENT_POLICY_REFS
                ],
                "policy_expires_at": active.expires_at.isoformat() if active else None,
                "workflow_runtime": True,
                "gateway_started": gateway is not None,
                "worker_pid": supervisor.pid() if supervisor is not None else None,
                "provider_calls_by_start": 0,
            },
        )
        if mode == "preflight":
            state["preflight_valid"] = True
            server.run = lambda: None
            return server
        if mode == "worker":
            server.run = lambda: worker_loop(app, worker_endpoint, worker_key, dsn)
            return server
        if not PROFILE.workers_enabled:
            return server  # API only: no content engine/broker listeners, Gateway or workers
        if content_network is None:
            return server
        from agent_platform_api.content.live_network_runner import content_network_runner

        return content_network_runner(server, content_network)

    local_credential_server.configured_server = factory
    return state


def main(argv: list[str] | None = None) -> int:
    arguments = parse_arguments(sys.argv[1:] if argv is None else argv)
    mode = arguments.mode
    configure(load_profile(arguments.profile))
    if arguments.resolve:
        print(json.dumps(resolve(mode), ensure_ascii=False, indent=2, sort_keys=True))
        return 0
    if not sys.flags.isolated or not sys.flags.dont_write_bytecode:
        raise ValueError("isolated_entry_required")
    from tools.local_runtime.build import verify_build

    build_info = verify_build(CANDIDATE)
    PROFILE.verify_pins()
    sys.path[:0] = [
        str(CANDIDATE),
        str(CANDIDATE / "apps/api"),
        str(CANDIDATE / "services/workflow-adapter"),
    ]
    state = install_composition(mode, build_info)
    from tools.local_acceptance import api, launch
    if PROFILE.rehearsal:
        launch.override_ports(
            api=PROFILE.rehearsal["api_port"],
            platform_database=PROFILE.rehearsal["platform_database_port"],
        )
    result = api.main(api_arguments())
    if mode == "preflight":
        return 0 if state["preflight_valid"] and result == 2 else 1
    return result


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:  # noqa: BLE001 -- finite diagnostic only
        print(json.dumps({"status": "FAIL", "error_class": type(error).__name__}))
        raise SystemExit(2) from None
