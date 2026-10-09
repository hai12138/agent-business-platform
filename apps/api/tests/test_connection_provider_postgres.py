"""Actual PostgreSQL and injected synthetic Provider; no network or Human secrets."""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

import psycopg
import pytest
from pydantic import SecretStr
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_analyst_lifecycle import analyst_lifecycle_database as analyst_lifecycle_database
from test_analyst_provider_postgres import Case
from test_analyst_provider_postgres import provider_case as provider_case
from test_analyst_service import analyst_database as analyst_database
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_model_credentials_postgres import integrated as integrated
from test_model_credentials_postgres import provision
from test_model_governance_http import scenario as scenario
from test_provider_execution_postgres import Ledger, SyntheticExecution
from test_provider_execution_postgres import ledger as ledger
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.model_credentials.domain import (
    ConnectionTest,
    CredentialBinding,
    CredentialError,
    RequestConnectionTest,
)
from agent_platform_api.model_credentials.service import ModelCredentialService
from agent_platform_api.persistence.connection_provider_migrations import (
    ConnectionProviderMigrationRunner,
)
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository
from agent_platform_api.provider_execution.service import ProviderExecutionService
from agent_platform_api.provider_http import ProviderUsageResult

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_original_check_names(ledger: Ledger) -> None:
    with psycopg.connect(ledger.source.source.dsn) as connection:
        rows = connection.execute("""
            SELECT c.conrelid::regclass::text,c.conname,pg_get_constraintdef(c.oid)
            FROM pg_constraint c JOIN pg_attribute a
              ON a.attrelid=c.conrelid AND a.attname='evidence_kind'
            WHERE c.contype='c' AND c.conrelid IN
              ('platform_model_credentials.connection_test'::regclass,
               'platform_model_credentials.test_revision'::regclass)
              AND a.attnum=ANY(c.conkey) ORDER BY 1,2
        """).fetchall()
    assert {row[1] for row in rows} == {
        "connection_test_evidence_kind_check",
        "connection_test_check1",
        "test_revision_evidence_kind_check",
        "test_revision_check",
    }


class ConnectionSynthetic(SyntheticExecution):
    evidence_kind: Literal["real_provider", "synthetic_transport"] = "synthetic_transport"


@dataclass
class ConnectionCase:
    ledger: Ledger
    service: ModelCredentialService
    execution: ProviderExecutionService
    transport: ConnectionSynthetic

    def accept(self) -> ConnectionTest:
        return self.service.accept_test(
            self.ledger.source.model.id,
            RequestConnectionTest(
                expected_revision=self.ledger.admission.registry_revision,
                credential_generation=self.ledger.admission.credential_generation,
                idempotency_key=uuid4(),
            ),
            self.ledger.source.subject,
            uuid4(),
        )


@pytest.fixture
def connection_case(ledger: Ledger) -> Iterator[ConnectionCase]:
    dsn = ledger.source.source.dsn
    ConnectionProviderMigrationRunner(dsn).up()
    old = ledger.source.service
    service = ModelCredentialService(old.repository, old.authority, old.store)
    transport = ConnectionSynthetic()
    execution = ProviderExecutionService(
        ledger.repository,
        service,
        ledger.source.source.secured.access,
        ledger.source.source.service.repository,
        PostgresEgressRepository(dsn),
        admitted_ids=frozenset({ledger.admission.id}),
        transport=transport,
    )
    service.configure_provider(execution, {ledger.source.model.id: ledger.admission.id})
    try:
        yield ConnectionCase(ledger, service, execution, transport)
    finally:
        # Disposable fixture teardown only. Operational down must refuse retained history.
        with psycopg.connect(dsn) as connection:
            connection.execute(
                "DROP TRIGGER provider_test_atomic ON platform_model_credentials.connection_test"
            )
            connection.execute(
                "DROP FUNCTION platform_model_credentials.provider_test_atomic_guard()"
            )
            connection.execute(
                "DROP TRIGGER connection_test_binding_source ON platform_provider_execution.claim"
            )
            connection.execute(
                "DROP FUNCTION platform_provider_execution.connection_test_binding_guard()"
            )
            connection.execute(
                "ALTER TABLE platform_model_credentials.connection_test DROP COLUMN "
                "provider_admission_id, DROP COLUMN provider_completion_id"
            )
            connection.execute(
                "ALTER TABLE platform_model_credentials.test_revision DROP COLUMN "
                "provider_completion_id"
            )


@pytest.mark.parametrize("ledger", ["deepseek"], indirect=True)
@pytest.mark.parametrize("evidence", ["synthetic_transport", "real_provider"])
def test_connection_provider_success_is_receipt_bound(
    connection_case: ConnectionCase, evidence: Literal["synthetic_transport", "real_provider"]
) -> None:
    v = connection_case
    # The real discriminator tests ledger/wire preservation with an injected fake only.
    v.transport.evidence_kind = evidence
    accepted = v.accept()
    result = v.service.run_once(accepted.id, uuid4())
    assert result.status == "passed" and result.evidence_kind == evidence
    assert result.provider_completion_id == accepted.id
    receipt = v.ledger.repository.completion(accepted.id)
    assert receipt is not None and receipt.status == "passed" and receipt.evidence_kind == evidence
    assert v.ledger.repository.usage(v.ledger.admission.id) == (1, 1)
    assert v.service.run_once(accepted.id, uuid4()) == result and v.transport.sent == 1
    assert v.service.store is v.ledger.source.service.store
    with pytest.raises(psycopg.errors.CheckViolation, match="retained provider connection history"):
        ConnectionProviderMigrationRunner(v.ledger.source.source.dsn).down()


@pytest.mark.parametrize("operation", ["remove", "replace", "revoke", "rotate"])
def test_pre_secret_selection_loss_blocks_send_and_keeps_reservation(
    connection_case: ConnectionCase, operation: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from datetime import UTC, datetime

    from agent_platform_api.business.domain import ResourceReference
    from agent_platform_api.provider_execution.domain import ProviderAdmission

    v = connection_case
    accepted = v.accept()
    v.transport.release.clear()
    resolutions = []
    original = v.service.store.resolve

    def resolve(binding: CredentialBinding) -> SecretStr:
        resolutions.append(binding.generation)
        assert v.ledger.repository.usage(v.ledger.admission.id) == (1, 5)
        return original(binding)

    monkeypatch.setattr(v.service.store, "resolve", resolve)
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(v.service.run_once, accepted.id, uuid4())
        try:
            assert v.transport.entered.wait(5)
            if operation == "remove":
                v.service.configure_provider(v.execution, {})
            elif operation == "replace":
                identity = uuid4()
                old = v.ledger.admission
                config = old.configuration.model_copy(
                    update={
                        "evidence": old.configuration.evidence.model_copy(
                            update={
                                "approval": ResourceReference(resource_id=identity, version="1")
                            }
                        ),
                        "budget_reference": ResourceReference(resource_id=uuid4(), version="1"),
                    }
                )
                alternate = ProviderAdmission.model_validate(
                    old.model_dump() | {"id": identity, "configuration": config}
                )
                v.ledger.repository.admit(alternate)
                v.execution.admitted_ids = frozenset({old.id, identity})
                v.service.configure_provider(v.execution, {old.registry_id: identity})
            elif operation == "revoke":
                v.ledger.repository.revoke(v.ledger.admission, uuid4(), datetime.now(UTC))
            else:
                v.service.provision(
                    v.ledger.source.model.id,
                    provision(v.ledger.source, v.ledger.admission.registry_revision),
                    v.ledger.source.subject,
                    uuid4(),
                )
        finally:
            v.transport.release.set()
        result = pending.result(timeout=5)
    assert result.status == "blocked" and result.evidence_kind is None
    assert resolutions == [] and v.transport.sent == 0
    assert v.ledger.repository.usage(v.ledger.admission.id) == (1, 5)
    receipt = v.ledger.repository.completion(accepted.id)
    assert receipt is not None and receipt.status == "blocked"
    assert v.service.run_once(accepted.id, uuid4()) == result


def test_provider_timeout_is_unknown_without_retry(connection_case: ConnectionCase) -> None:
    v = connection_case
    accepted = v.accept()
    v.transport.fail = True
    result = v.service.run_once(accepted.id, uuid4())
    assert result.status == "unknown" and result.provider_completion_id is None
    assert v.ledger.repository.usage(v.ledger.admission.id) == (1, 5)
    assert v.service.run_once(accepted.id, uuid4()) == result and v.transport.sent == 1


def test_concurrent_connection_workers_send_once(connection_case: ConnectionCase) -> None:
    v = connection_case
    accepted = v.accept()
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: v.service.run_once(accepted.id, uuid4()), range(2)))
    assert {r.status for r in results} <= {"passed", "unknown"}
    assert any(r.status == "passed" for r in results) and v.transport.sent == 1
    assert v.ledger.repository.usage(v.ledger.admission.id) == (1, 5)


def test_provider_restart_closes_old_memory_binding(connection_case: ConnectionCase) -> None:
    from agent_platform_api.model_credentials.store import MemoryCredentialStore

    v = connection_case
    accepted = v.accept()
    v.service.store = MemoryCredentialStore()
    result = v.service.run_once(accepted.id, uuid4())
    assert result.status == "blocked" and result.attempt_count == 0
    assert v.transport.sent == 0 and v.ledger.repository.usage(v.ledger.admission.id) == (0, 0)


def test_empty_provider_mapping_denies_acceptance(connection_case: ConnectionCase) -> None:
    v = connection_case
    v.service.configure_provider(v.execution, {})
    with pytest.raises(CredentialError, match="connection_test_unconfigured"):
        v.accept()
    assert v.transport.sent == 0


def test_provider_http_serialization_keeps_old_request_and_adds_receipt(
    connection_case: ConnectionCase,
) -> None:
    import json

    from test_model_credential_ingress import request

    v = connection_case
    app = v.ledger.source.source.secured.app
    app.state.model_credentials = v.service
    registry = v.ledger.source.model.id
    body = RequestConnectionTest(
        expected_revision=v.ledger.admission.registry_revision,
        credential_generation=v.ledger.admission.credential_generation,
        idempotency_key=uuid4(),
    )
    status, accepted, _, _ = request(
        app,
        path=f"/v1/model-registry/{registry}/connection-tests",
        chunks=(body.model_dump_json().encode(),),
    )
    assert status == 202 and "provider_completion_id" not in accepted
    from uuid import UUID

    result = v.service.run_once(UUID(str(accepted["id"])), uuid4())
    status, completed, _, _ = request(
        app,
        method="GET",
        path=f"/v1/model-registry/{registry}/connection-tests/{result.id}",
        chunks=(b"",),
    )
    assert status == 200 and completed["provider_completion_id"] == str(result.id)
    assert len(accepted) == 10 and len(completed) == 11
    assert "provider_admission_id" not in json.dumps(completed)
    assert v.transport.sent == 1


@pytest.mark.parametrize("fault", ["receipt", "kind", "admission"])
def test_sql_provider_evidence_cannot_be_forged(
    connection_case: ConnectionCase, fault: str
) -> None:
    v = connection_case
    accepted = v.accept()
    dsn = v.ledger.source.source.dsn
    with pytest.raises(psycopg.errors.CheckViolation):
        with psycopg.connect(dsn) as con:
            con.execute(
                "UPDATE platform_model_credentials.connection_test SET "
                "status='unknown',attempt_count=1,revision=2 WHERE id=%s",
                (accepted.id,),
            )
            if fault == "admission":
                con.execute(
                    "UPDATE platform_model_credentials.connection_test SET "
                    "provider_admission_id=NULL,revision=3,status='blocked',completed_at=clock_timestamp(),code='connection_test_denied'"
                    " WHERE id=%s",
                    (accepted.id,),
                )
            else:
                con.execute(
                    "UPDATE platform_model_credentials.connection_test SET "
                    "status='passed',evidence_kind=%s,provider_completion_id=%s,revision=3,completed_at=clock_timestamp()"
                    " WHERE id=%s",
                    (
                        "real_provider" if fault == "kind" else "synthetic_transport",
                        None if fault == "receipt" else accepted.id,
                        accepted.id,
                    ),
                )
    stored = v.service.repository.test(accepted.id)
    assert stored is not None and stored.result == accepted


@pytest.mark.parametrize("missing", ["revision", "outbox"])
def test_each_provider_transition_requires_its_own_atomic_history(
    connection_case: ConnectionCase, missing: str
) -> None:
    from dataclasses import replace

    from agent_platform_api.events.context import event_context
    from agent_platform_api.persistence.connection import platform_connection

    v = connection_case
    accepted = v.accept()
    retained = v.service.repository.test(accepted.id)
    assert retained is not None
    fence = replace(
        retained, result=accepted.model_copy(update={"status": "unknown", "attempt_count": 1})
    )
    with pytest.raises(psycopg.errors.CheckViolation, match="atomic journal incomplete"):
        with (
            event_context(actor_id=retained.owner_id, actor_kind="human", trace_id=uuid4()),
            v.service.repository.transaction(),
        ):
            with platform_connection(v.ledger.source.source.dsn) as con:
                con.execute(
                    "UPDATE platform_model_credentials.connection_test SET "
                    "status='unknown',attempt_count=1,revision=2 WHERE id=%s",
                    (accepted.id,),
                )
                if missing == "outbox":
                    con.execute(
                        "INSERT INTO platform_model_credentials.test_revision "
                        "(test_id,revision,status,evidence_kind,code,attempt_count,completed_at,trace_id,changed_at)"
                        " VALUES (%s,2,'unknown',NULL,NULL,1,NULL,%s,clock_timestamp())",
                        (accepted.id, uuid4()),
                    )
            v.service._finish(fence, status="blocked", code="connection_test_denied", attempted=1)
    stored = v.service.repository.test(accepted.id)
    assert stored is not None and stored.result == accepted


def test_empty_0064_down_up_is_restrictive_and_preserves_old_test(ledger: Ledger) -> None:
    accepted = ledger.source.service.accept_test(
        ledger.source.model.id,
        RequestConnectionTest(
            expected_revision=ledger.admission.registry_revision,
            credential_generation=ledger.admission.credential_generation,
            idempotency_key=uuid4(),
        ),
        ledger.source.subject,
        uuid4(),
    )
    original = accepted.model_dump(mode="json")
    runner = ConnectionProviderMigrationRunner(ledger.source.source.dsn)
    runner.up()
    runner.down()
    assert (
        ledger.source.service.get_test(
            accepted.registry_id, accepted.id, ledger.source.subject, uuid4()
        ).model_dump(mode="json")
        == original
    )
    runner.up()
    runner.down()


def test_same_process_lifespan_is_serial_and_keeps_http_responsive(
    connection_case: ConnectionCase,
    provider_case: Case,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import asyncio
    from threading import get_ident

    from test_access_http import _access_request
    from test_provider_dispatch_snapshot import write_selection

    from agent_platform_api.main import create_app
    from agent_platform_api.provider_execution.runtime import ProviderRuntimeConfiguration
    from agent_platform_api.provider_execution.snapshot import OperatorSnapshotReader

    v, analyst = connection_case, provider_case
    accepted = v.accept()
    path = tmp_path.resolve() / "dispatch.json"
    write_selection(
        path,
        {v.ledger.admission.registry_id: v.ledger.admission.id},
        {analyst.turn: analyst.admission.id},
    )
    app = v.ledger.source.source.secured.app
    app.state.model_credentials = v.service
    app.state.analyst_application = analyst.app
    config = ProviderRuntimeConfiguration(
        v.ledger.source.source.dsn,
        OperatorSnapshotReader(path, "synthetic_local"),
        v.transport,
        poll_seconds=0.1,
    )
    v.ledger.source.source.secured.access.environment = "TEST"
    monkeypatch.setenv("PLATFORM_DATABASE_URL", v.ledger.source.source.dsn)
    app = create_app(
        access_application=v.ledger.source.source.secured.access,
        model_credentials=v.service,
        provider_runtime=config,
    )
    runtime = app.state.provider_runtime
    session = v.service.store.session_id
    original = v.transport.run
    threads = []
    v.transport.release.clear()

    async def scenario() -> None:
        started, finished = asyncio.Event(), asyncio.Event()
        loop = asyncio.get_running_loop()

        def run(*args: Any, **kwargs: Any) -> ProviderUsageResult:
            threads.append(get_ident())
            if len(threads) == 1:
                loop.call_soon_threadsafe(started.set)
            return original(*args, **kwargs)

        original_tick = runtime.tick

        def tick() -> None:
            original_tick()
            if len(threads) == 2:
                loop.call_soon_threadsafe(finished.set)

        monkeypatch.setattr(v.transport, "run", run)
        monkeypatch.setattr(runtime, "tick", tick)
        try:
            async with app.router.lifespan_context(app):
                await asyncio.wait_for(started.wait(), 5)
                assert len(threads) == 1
                status, result = await asyncio.wait_for(
                    _access_request(app, "GET", "/health", None, None), 1
                )
                assert status == 200 and result == {"status": "ok", "phase": "S0"}
                assert runtime.provider.credentials is app.state.model_credentials
                v.transport.release.set()
                await asyncio.wait_for(finished.wait(), 10)
                assert v.service.store.session_id == session and len(set(threads)) == 1
                assert threads[0] != get_ident()
        finally:
            v.transport.release.set()
        assert not runtime.active and runtime.stopping.is_set()
        assert not runtime.provider.admitted_ids

    asyncio.run(scenario())
    stored = v.service.repository.test(accepted.id)
    assert stored is not None and stored.result.status == "passed"
    assert analyst.service.repository.turn(analyst.conversation, analyst.turn).status == "questions"
    assert v.transport.sent == 2
    type(runtime).tick(runtime)
    assert v.transport.sent == 2


@pytest.mark.parametrize("mode", ["remove", "shutdown"])
def test_live_snapshot_loss_and_inflight_shutdown_close_before_secret(
    connection_case: ConnectionCase,
    provider_case: Case,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
) -> None:
    import asyncio

    from test_provider_dispatch_snapshot import write_selection

    from agent_platform_api.provider_execution.runtime import (
        ProviderRuntime,
        ProviderRuntimeConfiguration,
    )
    from agent_platform_api.provider_execution.snapshot import OperatorSnapshotReader

    v = connection_case
    accepted = v.accept()
    path = tmp_path.resolve() / "dispatch.json"
    write_selection(path, {v.ledger.admission.registry_id: v.ledger.admission.id}, {})
    access = v.ledger.source.source.secured.access
    access.environment = "TEST"
    runtime = ProviderRuntime(
        ProviderRuntimeConfiguration(
            v.ledger.source.source.dsn,
            OperatorSnapshotReader(path, "synthetic_local"),
            v.transport,
            poll_seconds=0.1,
        ),
        v.service,
        provider_case.app,
        access,
    )
    original = v.transport.run
    resolutions: list[object] = []

    def resolve(*args: object) -> SecretStr:
        resolutions.append(args)
        raise AssertionError("closed dispatch must not resolve a secret")

    monkeypatch.setattr(v.service.store, "resolve", resolve)
    v.transport.release.clear()

    async def scenario() -> None:
        started, release_shutdown, completed = asyncio.Event(), asyncio.Event(), asyncio.Event()
        loop = asyncio.get_running_loop()
        original_tick = runtime.tick

        def tick() -> None:
            original_tick()
            loop.call_soon_threadsafe(completed.set)

        monkeypatch.setattr(runtime, "tick", tick)

        def run(*args: Any, **kwargs: Any) -> ProviderUsageResult:
            loop.call_soon_threadsafe(started.set)
            return original(*args, **kwargs)

        monkeypatch.setattr(v.transport, "run", run)

        async def lifecycle() -> None:
            async with runtime.lifespan(v.ledger.source.source.secured.app):
                await release_shutdown.wait()

        task = asyncio.create_task(lifecycle())
        try:
            await asyncio.wait_for(started.wait(), 5)
            if mode == "remove":
                path.unlink()
                v.transport.release.set()
                await asyncio.wait_for(completed.wait(), 10)
                assert runtime.active and not runtime.stopping.is_set()
                release_shutdown.set()
            else:
                release_shutdown.set()
                # Allow __aexit__ to signal stopping while the transport is still blocked.
                await asyncio.sleep(0)
                assert not task.done()
                v.transport.release.set()
            await asyncio.wait_for(task, 10)
        finally:
            release_shutdown.set()
            v.transport.release.set()
            await task

    asyncio.run(scenario())
    stored = v.service.repository.test(accepted.id)
    assert stored is not None and stored.result.status == "blocked"
    assert resolutions == [] and v.transport.sent == 0
    assert v.ledger.repository.usage(v.ledger.admission.id) == (1, 5)
    assert not runtime.active and not runtime.provider.admitted_ids


def test_rejected_first_analyst_does_not_starve_selected_valid_turn(
    connection_case: ConnectionCase,
    provider_case: Case,
    tmp_path: Path,
) -> None:
    from test_provider_dispatch_snapshot import write_selection

    from agent_platform_api.analyst.domain import AnalystMessageRequest, AnalystStart
    from agent_platform_api.business.domain import ResourceReference
    from agent_platform_api.business.version import snapshot_hash
    from agent_platform_api.capability.egress import EgressPolicy
    from agent_platform_api.provider_execution.domain import ProviderAdmission
    from agent_platform_api.provider_execution.runtime import (
        ProviderRuntime,
        ProviderRuntimeConfiguration,
    )
    from agent_platform_api.provider_execution.snapshot import OperatorSnapshotReader

    v, old = connection_case, provider_case
    access = v.ledger.source.source.secured.access
    with access.authenticated("reader-token"):
        conversation = old.app.start(
            AnalystStart(
                name="Synthetic second",
                goal="Synthetic facts",
                channel="web",
                idempotency_key="second-runtime-start",
            )
        )
        turn = old.app.send(
            conversation.id,
            AnalystMessageRequest(
                expected_conversation_revision=1,
                expected_business_revision=1,
                idempotency_key="second-runtime-message",
                text="Which synthetic fact?",
            ),
        )
    identity = uuid4()
    config = old.admission.configuration.model_copy(
        update={
            "evidence": old.admission.configuration.evidence.model_copy(
                update={"approval": ResourceReference(resource_id=identity, version="1")}
            ),
            "budget_reference": ResourceReference(resource_id=uuid4(), version="1"),
        }
    )
    admission = ProviderAdmission.model_validate(
        old.admission.model_dump()
        | {
            "id": identity,
            "configuration": config,
            "business_id": conversation.business_id,
            "approved_context_hash": snapshot_hash(
                old.service.context(conversation, turn.id).model_dump(mode="json")
            ),
        }
    )
    v.ledger.repository.admit(admission)
    PostgresEgressRepository(v.ledger.source.source.dsn).save(
        EgressPolicy(
            id=uuid4(),
            revision=1,
            scope="business",
            business_id=conversation.business_id,
            environment="TEST",
            destinations=v.ledger.egress.destinations,
            classifications=("Public",),
        ),
        expected=None,
        actor_id=v.ledger.source.subject.id,
        trace_id=uuid4(),
    )
    path = tmp_path.resolve() / "dispatch.json"
    # Earliest selected turn points at a mismatched Business admission and must stay accepted.
    write_selection(path, {}, {old.turn: v.ledger.admission.id, turn.id: identity})
    access.environment = "TEST"
    runtime = ProviderRuntime(
        ProviderRuntimeConfiguration(
            v.ledger.source.source.dsn, OperatorSnapshotReader(path, "synthetic_local"), v.transport
        ),
        v.service,
        old.app,
        access,
    )
    runtime.active = True
    runtime.tick()
    assert old.service.repository.turn(old.conversation, old.turn).status == "accepted"
    assert old.service.repository.turn(conversation.id, turn.id).status == "questions"
    assert old.turn in runtime.failed_turns and v.transport.sent == 1
    assert v.ledger.repository.usage(v.ledger.admission.id) == (0, 0)
    runtime.tick()
    assert v.transport.sent == 1 and runtime.failed_turns == {old.turn}
    runtime.active = False


def test_legacy_unknown_cannot_be_adopted_as_provider_source(
    connection_case: ConnectionCase,
) -> None:
    from test_provider_execution_postgres import claim

    v = connection_case
    forged = claim(v.ledger)
    with pytest.raises(
        psycopg.errors.CheckViolation, match="provider connection claim binding mismatch"
    ):
        v.ledger.repository.reserve(forged)
    assert v.ledger.repository.usage(v.ledger.admission.id) == (0, 0)
    assert v.transport.sent == 0


def test_connection_reserves_before_first_secret_resolution(
    connection_case: ConnectionCase, monkeypatch: pytest.MonkeyPatch
) -> None:
    v = connection_case
    accepted = v.accept()
    original = v.service.store.resolve
    observed: list[tuple[int, int]] = []

    def resolve(binding: CredentialBinding) -> SecretStr:
        usage = v.ledger.repository.usage(v.ledger.admission.id)
        observed.append(usage)
        assert usage == (1, 5)
        retained = v.service.repository.test(accepted.id)
        assert (
            retained is not None
            and retained.result.status == "unknown"
            and retained.result.attempt_count == 1
        )
        return original(binding)

    monkeypatch.setattr(v.service.store, "resolve", resolve)
    assert v.service.run_once(accepted.id, uuid4()).status == "passed"
    assert observed == [(1, 5)] and v.transport.sent == 1


@pytest.mark.parametrize("fault", ["workers", "reload", "database", "environment", "real"])
def test_runtime_rejects_unsafe_composition_before_snapshot_read(
    connection_case: ConnectionCase,
    provider_case: Case,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    from dataclasses import replace

    from agent_platform_api.provider_execution.runtime import (
        ProviderRuntime,
        ProviderRuntimeConfiguration,
    )
    from agent_platform_api.provider_execution.snapshot import OperatorSnapshotReader

    v = connection_case
    access = v.ledger.source.source.secured.access
    access.environment = "TEST"
    reader = OperatorSnapshotReader(tmp_path.resolve() / "dispatch.json", "synthetic_local")

    def denied() -> None:
        raise AssertionError("invalid composition must not read or dispatch")

    monkeypatch.setattr(reader, "read", denied)
    config = ProviderRuntimeConfiguration(v.ledger.source.source.dsn, reader, v.transport)
    if fault == "workers":
        config = replace(config, worker_processes=2)
    elif fault == "reload":
        config = replace(config, reload_enabled=True)
    elif fault == "database":
        config = replace(config, dsn="synthetic-other-database")
    elif fault == "environment":
        access.environment = "PROD"
    else:
        v.transport.evidence_kind = "real_provider"
    with pytest.raises(ValueError, match="provider_runtime_configuration"):
        ProviderRuntime(config, v.service, provider_case.app, access)
    assert v.transport.sent == 0
