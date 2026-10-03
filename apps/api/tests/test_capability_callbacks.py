import hashlib
import hmac
import json
from collections.abc import Iterator
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import urlsplit
from urllib.request import urlopen
from uuid import uuid4

import pytest
from capability_fixtures import ControlledContractTest
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_capability_current_authority import authority_database as authority_database
from test_capability_invocation import action_command
from test_capability_runtime import capability_runtime_database as capability_runtime_database

from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import (
    DataScope,
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.capability.authorization import (
    CapabilityAuthorization,
    capability_resource_id,
)
from agent_platform_api.capability.callback_types import CallbackEvent, CallbackReceipt
from agent_platform_api.capability.callbacks import CallbackReceiptService
from agent_platform_api.capability.contracts import (
    CapabilityContract,
    CapabilityReference,
    EventContract,
    ProviderReference,
    ResultVerification,
    ValueSchema,
)
from agent_platform_api.capability.domain import CapabilityKind
from agent_platform_api.capability.egress import EgressPolicy
from agent_platform_api.capability.invocation import InvocationLedger
from agent_platform_api.capability.runtime import CapabilityRuntime
from agent_platform_api.capability.service import CapabilityRegistry
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.integrations.configuration import CallbackBinding, RestBinding
from agent_platform_api.integrations.credentials import EnvironmentCredentialResolver
from agent_platform_api.integrations.dispatcher import GovernedProviderFactory, NetworkPermit
from agent_platform_api.integrations.registry import IntegrationRegistry
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_machine import PostgresMachineDirectory
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.callback_migrations import CallbackMigrationRunner
from agent_platform_api.persistence.callback_repository import PostgresCallbackRepository
from agent_platform_api.persistence.capability_repository import PostgresCapabilityRepository
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.integration_repository import PostgresIntegrationRepository
from agent_platform_api.persistence.invocation_repository import PostgresInvocationRepository
from agent_platform_api.persistence.role_repository import PostgresBusinessRoleRepository
from agent_platform_api.role.service import BusinessRoleService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def callback_database(capability_runtime_database: str) -> Iterator[str]:  # noqa: F811
    runner = CallbackMigrationRunner(capability_runtime_database)
    runner.up()
    try:
        yield capability_runtime_database
    finally:
        runner.down()


@pytest.fixture
def asynchronous_source() -> Iterator[str]:
    effects: set[str] = set()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            pass

        def respond(self, status: int, payload: object) -> None:
            encoded = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def do_POST(self) -> None:
            if self.headers.get("Authorization") != "Bearer synthetic-callback-action-only":
                self.respond(401, {})
                return
            self.rfile.read(int(self.headers["Content-Length"]))
            effects.add(self.headers["Idempotency-Key"])
            self.respond(503 if self.path == "/unknown" else 202, {"complete": False})

        def do_GET(self) -> None:
            self.respond(200, {"effects": len(effects)})

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


@pytest.mark.parametrize(
    "scenario",
    [
        "accepted",
        "invalid_signature",
        "expired",
        "wrong_sender",
        "human",
        "revoked",
        "worker_revoked",
        "source_disabled",
        "disabled",
        "tightened",
        "unknown",
        "wrong_correlation",
        "conflict",
        "concurrent",
        "atomic",
        "rollback",
        "late",
        "action_await",
        "action_unknown",
        "action_inconclusive",
    ],
)
def test_callback_is_durably_correlated_and_duplicate_cannot_advance_twice(
    callback_database: str,
    monkeypatch: pytest.MonkeyPatch,
    scenario: str,
    asynchronous_source: str,
) -> None:
    dsn = callback_database
    identities = IdentityService(PostgresIdentityRepository(dsn))
    owner = identities.create_platform_user()
    issuer = "https://callback.example.test"
    identities.register_identity_provider(name="Fixture", issuer=issuer)
    identities.bind_identity(platform_user_id=owner.id, issuer=issuer, subject="owner")
    access = PostgresAccessRepository(dsn)
    access.bootstrap(owner.id, trusted_issuer=issuer)
    worker = identities.create_service_identity(name="Workflow worker")
    sender = identities.create_service_identity(name="External callback sender")
    roles = BusinessRoleService(PostgresBusinessRoleRepository(dsn))
    worker_role = roles.create_role(code="worker", name="Worker")
    sender_role = roles.create_role(code="sender", name="Sender")
    machines = PostgresMachineDirectory(dsn)
    machines.assign_role(worker.id, worker_role.id, owner.id)
    machines.assign_role(sender.id, sender_role.id, owner.id)
    sources = IntegrationRegistry(PostgresIntegrationRepository(dsn))
    source = sources.create_source(
        name="Controlled events", kind="event", actor_id=owner.id, trace_id=uuid4()
    )
    secret_ref = uuid4()
    binding = CallbackBinding(
        id=uuid4(),
        source_id=source.id,
        revision=1,
        environment="TEST",
        service_identity_id=sender.id,
        signing_credential_ref=secret_ref,
    )
    sources.bind(binding, actor_id=owner.id, trace_id=uuid4())
    provider = ProviderReference(source_id=source.id, binding_id=binding.id, revision=1)
    is_action = scenario.startswith("action_")
    execution_provider = provider
    permits: tuple[NetworkPermit, ...] = ()
    action_credential = uuid4()
    if is_action:
        http_source = sources.create_source(
            name="Controlled async effects", kind="rest", actor_id=owner.id, trace_id=uuid4()
        )
        http_binding = RestBinding(
            id=uuid4(),
            revision=1,
            source_id=http_source.id,
            environment="TEST",
            origin=asynchronous_source,
            path="/unknown" if scenario == "action_unknown" else "/apply",
            method="POST",
            approved_addresses=("127.0.0.1",),
            authentication="bearer",
            credential_ref=action_credential,
        )
        sources.bind(http_binding, actor_id=owner.id, trace_id=uuid4())
        execution_provider = ProviderReference(
            source_id=http_source.id, binding_id=http_binding.id, revision=1
        )
        permits = (
            NetworkPermit(
                http_source.id,
                "TEST",
                "127.0.0.1",
                urlsplit(asynchronous_source).port or 80,
                ("127.0.0.1",),
            ),
        )
    contract = CapabilityContract(
        kind="Action" if is_action else "Event",
        semantics="Observed completion from controlled source",
        side_effect="external_write" if is_action else "external_event",
        risk="low",
        classification="Internal",
        authorization_action="action" if is_action else "subscribe",
        provider=execution_provider,
        environment="TEST",
        input_schema=ValueSchema(type="object"),
        output_schema=ValueSchema(
            type="object",
            properties={"complete": ValueSchema(type="boolean")},
            required=("complete",),
        ),
        intent="async",
        timeout_seconds=5,
        event=EventContract(
            name="effect.completed", callback_provider=provider if is_action else None
        ),
        idempotency="provider_key" if is_action else "none",
        verification=ResultVerification(field_path=("complete",), expected=True)
        if is_action
        else None,
    )
    registry = CapabilityRegistry(PostgresCapabilityRepository(dsn), ControlledContractTest())
    candidate = registry.detect(
        name="Completion event",
        kind=CapabilityKind.ACTION if is_action else CapabilityKind.EVENT,
        source_id=execution_provider.source_id,
        actor_id=owner.id,
        trace_id=uuid4(),
    )
    registry.configure(candidate.id, 1, contract, actor_id=owner.id, trace_id=uuid4())
    registry.review(candidate.id, 1, actor_id=owner.id, trace_id=uuid4())
    registry.test(candidate.id, 1, actor_id=owner.id, trace_id=uuid4())
    registry.publish(candidate.id, 1, actor_id=owner.id, trace_id=uuid4())
    reference = CapabilityReference(capability_id=candidate.id, version=1)
    command = action_command().model_copy(
        update={
            "capability": reference,
            "contract": contract,
            "service_identity_id": worker.id,
            "initiated_by": owner.id,
            "input": {},
        }
    )
    grant = PermissionPolicy(
        uuid4(),
        worker_role.id,
        PermissionDomain.BUSINESS,
        "action" if is_action else "subscribe",
        "enterprise_capability",
        DecisionEffect.ALLOW,
        DataScope.EXPLICIT_RESOURCES,
        "TEST",
        (capability_resource_id(reference),),
        command.business_id,
        command.business_version_id,
    )
    access.replace_role_policies(
        PermissionDomain.BUSINESS,
        worker_role.id,
        (grant,),
        expected_version=access.policy_snapshot().version,
        actor_id=owner.id,
    )
    egress = PostgresEgressRepository(dsn)
    for scope in ("platform", "business", "deployment"):
        egress.save(
            EgressPolicy(
                id=uuid4(),
                revision=1,
                scope=scope,
                environment="TEST",
                business_id=command.business_id if scope != "platform" else None,
                deployment_id=command.deployment_id if scope == "deployment" else None,
                destinations=tuple({source.id, execution_provider.source_id}),
                classifications=("Internal",),
            ),
            expected=None,
            actor_id=owner.id,
            trace_id=uuid4(),
        )
    authority = CapabilityAuthorization(
        access,
        PostgresPrincipalDirectory(dsn),
        AuthorizationService(CasbinAuthorizationEngine()),
        egress,
    )
    secret = "disposable-callback-fixture-key-only"
    monkeypatch.setenv("S4_CALLBACK_FIXTURE_SECRET", secret)
    monkeypatch.setenv("S4_CALLBACK_ACTION_TOKEN", "synthetic-callback-action-only")
    factory = GovernedProviderFactory(
        sources,
        EnvironmentCredentialResolver(
            {
                (secret_ref, "TEST"): ("callback_secret", "S4_CALLBACK_FIXTURE_SECRET"),
                (action_credential, "TEST"): ("bearer", "S4_CALLBACK_ACTION_TOKEN"),
            }
        ),
        permits=permits,
        protected_databases=("s1_identity_test",),
    )
    ledger = InvocationLedger(PostgresInvocationRepository(dsn))
    runtime = CapabilityRuntime(ledger, registry, authority, factory)
    queued = runtime.enqueue(command)
    waiting = runtime.dispatch(queued.id)
    assert waiting.state == ("result_unknown" if scenario == "action_unknown" else "awaiting_event")
    if is_action:
        with urlopen(asynchronous_source + "/state", timeout=2) as response:
            assert json.load(response) == {"effects": 1}
    receive_grant = PermissionPolicy(
        uuid4(),
        sender_role.id,
        PermissionDomain.BUSINESS,
        "receive_event",
        "capability_invocation",
        DecisionEffect.ALLOW,
        DataScope.EXPLICIT_RESOURCES,
        "TEST",
        (waiting.id,),
        command.business_id,
        command.business_version_id,
    )
    access.replace_role_policies(
        PermissionDomain.BUSINESS,
        sender_role.id,
        (receive_grant,),
        expected_version=access.policy_snapshot().version,
        actor_id=owner.id,
    )
    event = CallbackEvent(
        event_id=uuid4(),
        invocation_id=waiting.id,
        capability=reference,
        provider=provider,
        environment="TEST",
        name="effect.completed",
        output={"complete": scenario != "action_inconclusive"},
    )
    if scenario == "wrong_correlation":
        event = event.model_copy(update={"invocation_id": uuid4()})
    body = event.model_dump_json().encode()
    now = int(datetime.now(UTC).timestamp())
    timestamp = str(now)
    signature = hmac.new(
        secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256
    ).hexdigest()
    repository = PostgresCallbackRepository(dsn)
    service = CallbackReceiptService(repository, ledger, registry, authority, factory)
    actor = Subject(sender.id, SubjectKind.SERVICE)
    if scenario == "invalid_signature":
        signature = "0" * 64
    if scenario == "expired":
        now += 301
    if scenario == "wrong_sender":
        actor = Subject(worker.id, SubjectKind.SERVICE)
    if scenario == "human":
        actor = Subject(owner.id, SubjectKind.HUMAN)
    if scenario in ("revoked", "worker_revoked"):
        access.replace_role_policies(
            PermissionDomain.BUSINESS,
            sender_role.id if scenario == "revoked" else worker_role.id,
            (),
            expected_version=access.policy_snapshot().version,
            actor_id=owner.id,
        )
    if scenario == "source_disabled":
        sources.disable_source(source.id, source.revision, actor_id=owner.id, trace_id=uuid4())
    if scenario == "disabled":
        registry.disable(candidate.id, 1, actor_id=owner.id, trace_id=uuid4())
    if scenario == "tightened":
        policy = next(item for item in egress.policies() if item.scope == "deployment")
        egress.save(
            policy.model_copy(update={"revision": 2, "classifications": ("Public",)}),
            expected=1,
            actor_id=owner.id,
            trace_id=uuid4(),
        )
    invocation_id = uuid4() if scenario == "unknown" else waiting.id
    if scenario == "atomic":
        with pytest.raises(RuntimeError, match="abort fixture transaction"):
            with repository.transaction():
                service.receive(
                    waiting.id,
                    body=body,
                    timestamp=timestamp,
                    signature=signature,
                    actor=actor,
                    trace_id=uuid4(),
                    now_epoch=now,
                )
                raise RuntimeError("abort fixture transaction")
        assert ledger.get(waiting.id) == waiting
        assert repository.receipts(waiting.id) == ()
    if scenario == "concurrent":
        from concurrent.futures import ThreadPoolExecutor

        def receive_once(_: int) -> CallbackReceipt:
            return service.receive(
                waiting.id,
                body=body,
                timestamp=timestamp,
                signature=signature,
                actor=actor,
                trace_id=uuid4(),
                now_epoch=now,
            )

        with ThreadPoolExecutor(max_workers=2) as workers:
            receipts = tuple(workers.map(receive_once, (1, 2)))
        assert receipts[0].id == receipts[1].id
    receipt = service.receive(
        invocation_id,
        body=body,
        timestamp=timestamp,
        signature=signature,
        actor=actor,
        trace_id=uuid4(),
        now_epoch=now,
    )
    if scenario in ("action_unknown", "action_inconclusive"):
        assert receipt.state == "quarantined"
        assert receipt.code == (
            "callback_out_of_order"
            if scenario == "action_unknown"
            else "callback_verification_inconclusive"
        )
        assert ledger.get(waiting.id) == waiting
        assert runtime.dispatch(waiting.id) == waiting
        retained = ledger.events(waiting.id)[-1]
        assert retained.callback_receipt_id == receipt.id
        assert retained.observation is not None
        assert retained.observation.output == {"complete": scenario != "action_inconclusive"}
        with urlopen(asynchronous_source + "/state", timeout=2) as response:
            assert json.load(response) == {"effects": 1}
        return
    if scenario in (
        "invalid_signature",
        "expired",
        "wrong_sender",
        "human",
        "revoked",
        "worker_revoked",
        "source_disabled",
        "disabled",
        "tightened",
        "unknown",
        "wrong_correlation",
    ):
        assert receipt.state == "quarantined"
        assert ledger.get(waiting.id) == waiting
        assert repository.events(receipt.id) == (receipt,)
        assert receipt.event_id is None  # Rejected input cannot reserve a source's event identity.
        assert secret not in receipt.model_dump_json()
        assert '"complete"' not in receipt.model_dump_json()
        return
    assert receipt.state == "accepted"
    verified = ledger.get(waiting.id)
    assert verified.state == "verified" and verified.output == {"complete": True}
    assert ledger.events(waiting.id)[-1].callback_receipt_id == receipt.id
    duplicate = service.receive(
        waiting.id,
        body=body,
        timestamp=timestamp,
        signature=signature,
        actor=Subject(sender.id, SubjectKind.SERVICE),
        trace_id=uuid4(),
        now_epoch=now,
    )
    assert duplicate.id == receipt.id
    assert ledger.get(waiting.id) == verified
    assert len(repository.receipts(waiting.id)) == 1
    assert PostgresCallbackRepository(dsn).get(receipt.id) == receipt
    if scenario == "accepted":
        from agent_platform_api.events.delivery import EventDispatcher
        from agent_platform_api.events.journal import EventJournalConsumer
        from agent_platform_api.persistence.delivery_migrations import DeliveryMigrationRunner
        from agent_platform_api.persistence.delivery_repository import PostgresDeliveryRepository
        from agent_platform_api.persistence.journal_migrations import JournalMigrationRunner
        from agent_platform_api.persistence.journal_repository import PostgresEventJournalRepository

        delivery_migration, journal_migration = (
            DeliveryMigrationRunner(dsn),
            JournalMigrationRunner(dsn),
        )
        delivery_migration.up()
        journal_migration.up()
        try:
            journal = PostgresEventJournalRepository(dsn)
            dispatcher = EventDispatcher(
                PostgresDeliveryRepository(dsn), (EventJournalConsumer(journal),)
            )
            subscription = dispatcher.register(
                consumer="platform-event-journal",
                version=1,
                stream="callbacks",
                actor_id=owner.id,
                trace_id=uuid4(),
                start_policy="replay_existing",
            )
            assert dispatcher.scan(subscription.id) == 1
            assert dispatcher.dispatch_one(subscription.id) is not None
            assert dispatcher.dispatch_one(subscription.id) is None
            assert len(journal.events()) == 1
            assert journal.events()[0].payload["id"] == str(receipt.id)
        finally:
            journal_migration.down()
            delivery_migration.down()
    if scenario in ("conflict", "late"):
        changed = event.model_copy(
            update={
                "output": {"complete": False},
                **({"event_id": uuid4()} if scenario == "late" else {}),
            }
        )
        changed_body = changed.model_dump_json().encode()
        changed_signature = hmac.new(
            secret.encode(), timestamp.encode() + b"." + changed_body, hashlib.sha256
        ).hexdigest()
        held = service.receive(
            waiting.id,
            body=changed_body,
            timestamp=timestamp,
            signature=changed_signature,
            actor=actor,
            trace_id=uuid4(),
            now_epoch=now,
        )
        assert held.state == "quarantined"
        assert held.code == (
            "callback_out_of_order" if scenario == "late" else "callback_idempotency_conflict"
        )
        assert ledger.get(waiting.id) == verified
        assert repository.get(receipt.id) == receipt
    if scenario == "rollback":
        import psycopg

        with psycopg.connect(dsn) as connection:
            connection.execute("""CREATE TABLE public.s4_callback_reference (
                receipt_id uuid REFERENCES platform_capability_callback.receipts(id))""")
            connection.execute(
                "INSERT INTO public.s4_callback_reference VALUES (%s)", (receipt.id,)
            )
        try:
            with pytest.raises(psycopg.errors.DependentObjectsStillExist):
                CallbackMigrationRunner(dsn).down()
            CallbackMigrationRunner(dsn).up()
            assert repository.get(receipt.id) == receipt
            assert repository.events(receipt.id) == (receipt,)
            assert ledger.get(waiting.id) == verified
        finally:
            with psycopg.connect(dsn) as connection:
                connection.execute("DROP TABLE public.s4_callback_reference")
