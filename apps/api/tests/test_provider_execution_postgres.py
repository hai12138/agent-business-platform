"""Durable accounting with actual PostgreSQL, synthetic workloads and no transport."""

import json
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from threading import Event
from typing import Any, Literal
from uuid import uuid4

import psycopg
import pytest
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_model_credentials_postgres import Integrated, provision
from test_model_credentials_postgres import integrated as integrated
from test_model_governance_http import scenario as scenario
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.capability.egress import EgressPolicy
from agent_platform_api.events.context import event_context
from agent_platform_api.model_credentials.domain import RequestConnectionTest
from agent_platform_api.model_governance.domain import ModelConfiguration, PolicyConfiguration
from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.persistence.egress_migrations import EgressMigrationRunner
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository
from agent_platform_api.persistence.provider_execution_migrations import (
    ProviderExecutionMigrationRunner,
)
from agent_platform_api.provider_boundary import ProviderOperatorConfiguration, RealProviderEvidence
from agent_platform_api.provider_execution.domain import (
    CONNECTION_PROBE,
    ExecutionError,
    ProviderAdmission,
    ProviderClaim,
    ProviderCompletion,
)
from agent_platform_api.provider_execution.repository import ProviderExecutionRepository
from agent_platform_api.provider_execution.service import ProviderExecutionService
from agent_platform_api.provider_http import ProviderUsageResult

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@dataclass
class Ledger:
    source: Integrated
    repository: ProviderExecutionRepository
    admission: ProviderAdmission
    egress: EgressPolicy


@pytest.fixture
def ledger(integrated: Integrated, request: pytest.FixtureRequest) -> Iterator[Ledger]:
    v = integrated
    deepseek = getattr(request, "param", None) == "deepseek"
    if deepseek:
        v.model = v.source.service.save(
            v.model.configuration.model_copy(
                update={
                    "endpoint": "https://api.deepseek.com/chat/completions",
                    "model_id": "deepseek-flash",
                }
            ),
            "Synthetic protocol configuration",
            v.subject,
            uuid4(),
            v.model.id,
            1,
        )
    runner = ProviderExecutionMigrationRunner(v.source.dsn)
    egress_runner = EgressMigrationRunner(v.source.dsn)
    egress_owned = not egress_runner.is_applied()
    if egress_owned:
        egress_runner.up()
    runner.up()
    try:
        state = v.service.provision(v.model.id, provision(v, v.model.revision), v.subject, uuid4())
        revision = state.registry_revision
        assert state.generation
        policy = v.source.service.save(
            PolicyConfiguration(
                name="Synthetic bounded policy",
                scope="platform",
                pool="platform_ai",
                environment="TEST",
                bindings={
                    "business_modeling": ResourceReference(
                        resource_id=v.model.id, version=str(revision)
                    )
                },
                data_location="cloud",
                cloud_fallback=False,
            ),
            "Synthetic admission",
            v.subject,
            uuid4(),
        )
        admission_id = uuid4()
        evidence = RealProviderEvidence(
            pool="platform_ai",
            task="business_modeling",
            provider=ResourceReference(resource_id=uuid4(), version="1"),
            model=ResourceReference(resource_id=v.model.id, version=str(revision)),
            policy=ResourceReference(resource_id=policy.id, version="1"),
            destination=ResourceReference(resource_id=uuid4(), version="1"),
            credential_reference=ResourceReference(resource_id=state.generation, version="1"),
            approval=ResourceReference(resource_id=admission_id, version="1"),
            egress_classification="Public",
        )
        assert isinstance(v.model.configuration, ModelConfiguration)
        config = ProviderOperatorConfiguration(
            evidence=evidence,
            protocol="s5-structured-json/1",
            endpoint=v.model.configuration.endpoint,
            budget_reference=ResourceReference(resource_id=uuid4(), version="1"),
            currency="USD",
            max_cost_minor_units=5,
            max_input_bytes=4096,
            max_output_bytes=8192,
            timeout_seconds=2,
            allowed_context="analyst-context/1",
        )
        if deepseek:
            from test_deepseek_protocol import configured

            config = ProviderOperatorConfiguration.model_validate(
                config.model_dump()
                | {"protocol": "deepseek-chat/1", "deepseek": configured().deepseek}
            )
        now = datetime.now(UTC)
        admission = ProviderAdmission(
            id=admission_id,
            owner_id=v.subject.id,
            registry_id=v.model.id,
            registry_revision=revision,
            credential_generation=state.generation,
            policy_id=policy.id,
            policy_revision=1,
            provider_name=v.model.configuration.provider,
            model_name=v.model.configuration.model_id,
            configuration=config,
            allowed_addresses=("1.1.1.1",),
            total_minor_units=10,
            attempt_limit=2,
            created_at=now,
            expires_at=now + timedelta(minutes=5),
            trace_id=uuid4(),
        )
        repo = ProviderExecutionRepository(v.source.dsn)
        egress = EgressPolicy(
            id=uuid4(),
            revision=1,
            scope="platform",
            environment="TEST",
            destinations=(evidence.destination.resource_id,),
            classifications=("Public",),
        )
        PostgresEgressRepository(v.source.dsn).save(
            egress, expected=None, actor_id=v.subject.id, trace_id=uuid4()
        )
        repo.admit(admission)
        yield Ledger(v, repo, admission, egress)
    finally:
        runner.down()
        if egress_owned:
            egress_runner.down()


def claim(v: Ledger) -> ProviderClaim:
    source = v.source
    accepted = source.service.accept_test(
        source.model.id,
        RequestConnectionTest(
            expected_revision=v.admission.registry_revision,
            credential_generation=v.admission.credential_generation,
            idempotency_key=uuid4(),
        ),
        source.subject,
        uuid4(),
    )
    record = source.service.repository.test(accepted.id)
    assert record
    with (
        event_context(actor_id=source.subject.id, actor_kind="human", trace_id=uuid4()),
        source.service.repository.transaction(),
    ):
        assert source.service.repository.save_test(
            replace(
                record, result=accepted.model_copy(update={"status": "unknown", "attempt_count": 1})
            ),
            "accepted",
        )
    return ProviderClaim(
        id=accepted.id,
        source_id=accepted.id,
        source="connection_test",
        admission_id=v.admission.id,
        owner_id=source.subject.id,
        context_hash=snapshot_hash(dict(CONNECTION_PROBE)),
        evidence_hash=snapshot_hash(v.admission.configuration.evidence.model_dump(mode="json")),
        reserved_minor_units=5,
        egress_revisions=((v.egress.id, 1),),
        created_at=datetime.now(UTC),
        trace_id=uuid4(),
    )


def test_claim_replay_unknown_and_attempt_accounting(ledger: Ledger) -> None:
    v = ledger
    first = claim(v)
    assert v.repository.reserve(first)
    assert not v.repository.reserve(first)
    assert v.repository.usage(v.admission.id) == (1, 5)
    completion = ProviderCompletion(
        claim_id=first.id,
        status="unknown",
        evidence_kind=None,
        cost_minor_units=None,
        input_tokens=None,
        output_tokens=None,
        output_hash=None,
        completed_at=datetime.now(UTC),
        trace_id=uuid4(),
    )
    v.repository.complete(completion)
    v.repository.complete(completion)
    second = claim(v)
    assert v.repository.reserve(second)
    assert v.repository.usage(v.admission.id) == (2, 10)
    with pytest.raises(psycopg.errors.CheckViolation, match="provider budget exhausted"):
        v.repository.reserve(claim(v))
    assert v.source.transport.calls == 0


def test_parallel_last_budget_claim_has_one_winner(ledger: Ledger) -> None:
    v = ledger
    assert v.repository.reserve(claim(v))
    options = (claim(v), claim(v))
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(v.repository.reserve, c) for c in options]
        outcomes = []
        for future in futures:
            try:
                outcomes.append(future.result(timeout=10))
            except psycopg.errors.CheckViolation as error:
                assert "provider budget exhausted" in str(error)
                outcomes.append(False)
    assert sorted(outcomes) == [False, True]
    assert v.repository.usage(v.admission.id) == (2, 10)


def test_completion_survives_revocation_but_cannot_release_unverified_cost(ledger: Ledger) -> None:
    v = ledger
    first = claim(v)
    assert v.repository.reserve(first)
    v.repository.revoke(v.admission, uuid4(), datetime.now(UTC))
    passed = ProviderCompletion(
        claim_id=first.id,
        status="passed",
        evidence_kind="synthetic_transport",
        cost_minor_units=0,
        input_tokens=0,
        output_tokens=0,
        output_hash="b" * 64,
        completed_at=datetime.now(UTC),
        trace_id=uuid4(),
    )
    with pytest.raises(psycopg.errors.CheckViolation, match="provider receipt tariff mismatch"):
        v.repository.complete(passed)
    v.repository.complete(passed.model_copy(update={"cost_minor_units": 5}))
    assert v.repository.usage(v.admission.id) == (1, 5)
    with pytest.raises(psycopg.errors.CheckViolation, match="provider admission unavailable"):
        v.repository.reserve(claim(v))


@pytest.mark.parametrize("operation", ["admit", "reserve", "complete", "revoke"])
def test_missing_outbox_rolls_back_every_operation(
    ledger: Ledger, operation: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    v = ledger
    first = claim(v)
    if operation == "complete":
        assert v.repository.reserve(first)
    monkeypatch.setattr(v.repository, "_event", lambda *args: None)
    with pytest.raises(psycopg.errors.CheckViolation, match="provider atomic journal incomplete"):
        if operation == "reserve":
            v.repository.reserve(first)
        elif operation == "complete":
            v.repository.complete(
                ProviderCompletion(
                    claim_id=first.id,
                    status="unknown",
                    evidence_kind=None,
                    cost_minor_units=None,
                    input_tokens=None,
                    output_tokens=None,
                    output_hash=None,
                    completed_at=datetime.now(UTC),
                    trace_id=uuid4(),
                )
            )
        elif operation == "revoke":
            v.repository.revoke(v.admission, uuid4(), datetime.now(UTC))
        else:
            new_id = uuid4()
            evidence = v.admission.configuration.evidence.model_copy(
                update={"approval": ResourceReference(resource_id=new_id, version="1")}
            )
            config = v.admission.configuration.model_copy(
                update={
                    "evidence": evidence,
                    "budget_reference": ResourceReference(resource_id=uuid4(), version="1"),
                }
            )
            v.repository.admit(
                v.admission.model_copy(update={"id": new_id, "configuration": config})
            )
    assert not v.repository.revoked(v.admission.id)
    assert v.repository.completion(first.id) is None
    assert v.repository.usage(v.admission.id) == ((1, 5) if operation == "complete" else (0, 0))


@pytest.mark.parametrize("fault", ["source", "context", "evidence", "egress", "revision"])
def test_forged_claim_source_cannot_reserve(ledger: Ledger, fault: str) -> None:
    value = claim(ledger)
    variants: dict[str, dict[str, Any]] = {
        "source": {"id": uuid4(), "source_id": uuid4()},
        "context": {"context_hash": "a" * 64},
        "evidence": {"evidence_hash": "b" * 64},
        "egress": {"egress_revisions": ((uuid4(), 1),)},
        "revision": {"egress_revisions": ((ledger.egress.id, 2),)},
    }
    changes = variants[fault]
    if fault == "source":
        changes["id"] = changes["source_id"]
    # reserve reserializes a valid DTO, with matching canonical/hash; SQL must reject its source.
    with pytest.raises(psycopg.errors.CheckViolation):
        ledger.repository.reserve(value.model_copy(update=changes))
    assert ledger.repository.usage(ledger.admission.id) == (0, 0)


def raw_admission(v: Ledger, payload: dict[str, Any]) -> None:
    from psycopg.types.json import Jsonb

    with psycopg.connect(v.source.source.dsn) as db:
        row = db.execute(
            "SELECT * FROM platform_provider_execution.admission WHERE id=%s", (v.admission.id,)
        ).fetchone()
        assert row is not None
        columns = [
            item.name
            for item in db.execute(
                "SELECT * FROM platform_provider_execution.admission LIMIT 0"
            ).description
            or ()
        ]
        values = dict(zip(columns, row, strict=True))
        identity = uuid4()
        payload["id"] = str(identity)
        payload["configuration"]["evidence"]["approval"]["resource_id"] = str(identity)
        budget = uuid4()
        payload["configuration"]["budget_reference"]["resource_id"] = str(budget)
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        evidence = json.dumps(
            payload["configuration"]["evidence"],
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        values.update(
            id=identity,
            budget_id=budget,
            payload=Jsonb(payload),
            canonical=canonical,
            digest=sha256(canonical.encode()).hexdigest(),
            evidence_canonical=evidence,
            evidence_digest=sha256(evidence.encode()).hexdigest(),
        )
        db.execute(
            "INSERT INTO platform_provider_execution.admission ("
            + ",".join(columns)
            + ") VALUES ("
            + ",".join(["%s"] * len(columns))
            + ")",
            tuple(values.values()),
        )


@pytest.mark.parametrize("ledger", ["deepseek"], indirect=True)
@pytest.mark.parametrize(
    "fault", ["missing", "null", "boolean", "string", "huge", "model", "extra"]
)
def test_direct_sql_tariff_cannot_omit_token_ceiling(ledger: Ledger, fault: str) -> None:
    payload = ledger.admission.model_dump(mode="json")
    options = payload["configuration"]["deepseek"]
    if fault == "missing":
        del options["max_tokens"]
    elif fault == "model":
        options["model"] = "different-model"
    elif fault == "extra":
        options["unexpected"] = True
    else:
        options["max_tokens"] = {"null": None, "boolean": True, "string": "10", "huge": 393217}[
            fault
        ]
    with pytest.raises(psycopg.Error):
        raw_admission(ledger, payload)
    assert ledger.repository.usage(ledger.admission.id) == (0, 0)


@pytest.mark.parametrize("field", ["provider_name", "model_name"])
def test_direct_sql_model_identity_must_match_registry(ledger: Ledger, field: str) -> None:
    payload = ledger.admission.model_dump(mode="json")
    payload[field] = "different"
    with pytest.raises(psycopg.errors.CheckViolation, match="provider admission source mismatch"):
        raw_admission(ledger, payload)


class SyntheticExecution:
    evidence_kind: Literal["real_provider", "synthetic_transport"] = "synthetic_transport"

    def __init__(self) -> None:
        self.entered = Event()
        self.release = Event()
        self.release.set()
        self.sent = 0
        self.fail = False
        self.after_send = False
        self.before_send = False

    def run(
        self, admission: Any, context: Any, resolve: Any, cancelled: Any
    ) -> ProviderUsageResult:
        if not self.after_send and not self.before_send:
            self.entered.set()
            assert self.release.wait(5)
        resolve()
        if cancelled():
            raise ExecutionError("provider_cancelled")
        if self.before_send:
            self.entered.set()
            assert self.release.wait(5)
        self.sent += 1
        if self.after_send:
            self.entered.set()
            assert self.release.wait(5)
        if self.fail:
            raise TimeoutError("synthetic error must remain private")
        return ProviderUsageResult(
            {"kind": "questions", "questions": ["Synthetic question?"]}, 1, 2, 3
        )


def executor(v: Ledger, transport: SyntheticExecution) -> ProviderExecutionService:
    return ProviderExecutionService(
        v.repository,
        v.source.service,
        v.source.source.secured.access,
        v.source.source.service.repository,
        PostgresEgressRepository(v.source.source.dsn),
        admitted_ids=frozenset({v.admission.id}),
        transport=transport,
    )


def execute(v: Ledger, transport: SyntheticExecution, value: ProviderClaim) -> Any:
    return executor(v, transport).execute(
        v.admission.id,
        "connection_test",
        value.id,
        dict(CONNECTION_PROBE),
        subject=v.source.subject,
        trace=uuid4(),
    )


def test_execution_claims_before_secret_and_retains_synthetic_receipt(ledger: Ledger) -> None:
    value, transport = claim(ledger), SyntheticExecution()
    result = execute(ledger, transport, value)
    assert transport.sent == 1 and result.receipt.evidence_kind == "synthetic_transport"
    assert result.receipt.cost_minor_units == 5
    assert ledger.repository.usage(ledger.admission.id) == (1, 5)
    with pytest.raises(ExecutionError, match="provider_already_claimed"):
        execute(ledger, transport, value)
    assert transport.sent == 1


@pytest.mark.parametrize("after_send", [False, True])
@pytest.mark.parametrize("revoke", ["admission", "authority"])
def test_revoke_before_secret_or_after_send_prevents_result_application(
    ledger: Ledger, after_send: bool, revoke: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    value, transport = claim(ledger), SyntheticExecution()
    transport.after_send = after_send
    transport.release.clear()
    reads: list[bool] = []
    original = ledger.source.service.store.resolve

    def resolve(*args: Any, **kwargs: Any) -> Any:
        reads.append(True)
        return original(*args, **kwargs)

    monkeypatch.setattr(ledger.source.service.store, "resolve", resolve)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(execute, ledger, transport, value)
        try:
            assert transport.entered.wait(5)
            assert ledger.repository.usage(ledger.admission.id) == (1, 5)
            if revoke == "admission":
                ledger.repository.revoke(ledger.admission, uuid4(), datetime.now(UTC))
            else:
                ledger.source.source.grant(())
        finally:
            transport.release.set()
        with pytest.raises((ExecutionError, AccessDeniedError)):
            future.result(timeout=10)
    assert transport.sent == int(after_send)
    assert len(reads) == int(after_send)
    receipt = ledger.repository.completion(value.id)
    assert receipt is not None and receipt.status == ("passed" if after_send else "blocked")
    assert ledger.repository.usage(ledger.admission.id) == (1, 5)


@pytest.mark.parametrize("revoke", ["admission", "authority"])
def test_revoke_after_final_check_can_race_send_but_late_result_is_not_applied(
    ledger: Ledger, revoke: str
) -> None:
    value, transport = claim(ledger), SyntheticExecution()
    transport.before_send = True
    transport.release.clear()
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(execute, ledger, transport, value)
        try:
            assert transport.entered.wait(5)
            assert transport.sent == 0
            if revoke == "admission":
                ledger.repository.revoke(ledger.admission, uuid4(), datetime.now(UTC))
            else:
                ledger.source.source.grant(())
        finally:
            transport.release.set()
        with pytest.raises((ExecutionError, AccessDeniedError)):
            future.result(timeout=10)
    # A DB authorization read and network write cannot be one atomic operation.
    assert transport.sent == 1
    receipt = ledger.repository.completion(value.id)
    assert receipt is not None and receipt.status == "passed"
    assert ledger.repository.usage(ledger.admission.id) == (1, 5)
    with pytest.raises((ExecutionError, AccessDeniedError)):
        execute(ledger, transport, value)
    assert transport.sent == 1


def test_unknown_transport_never_releases_or_repeats(ledger: Ledger) -> None:
    value, transport = claim(ledger), SyntheticExecution()
    transport.fail = True
    with pytest.raises(ExecutionError, match="provider_call_unknown"):
        execute(ledger, transport, value)
    receipt = ledger.repository.completion(value.id)
    assert receipt and receipt.status == "unknown"
    with pytest.raises(ExecutionError):
        execute(ledger, transport, value)
    assert transport.sent == 1 and ledger.repository.usage(ledger.admission.id) == (1, 5)


def test_restrict_down_rolls_back_earlier_drops(ledger: Ledger) -> None:
    with psycopg.connect(ledger.source.source.dsn) as db:
        db.execute(
            "CREATE VIEW public.provider_dependency AS SELECT id "
            "FROM platform_provider_execution.admission"
        )
    try:
        with pytest.raises(psycopg.errors.DependentObjectsStillExist):
            ProviderExecutionMigrationRunner(ledger.source.source.dsn).down()
        assert ledger.repository.admission(ledger.admission.id) == ledger.admission
        assert ledger.repository.reserve(claim(ledger))
        assert ledger.repository.usage(ledger.admission.id) == (1, 5)
    finally:
        with psycopg.connect(ledger.source.source.dsn) as db:
            db.execute("DROP VIEW public.provider_dependency")


def test_revocation_security_latch_wins_before_claim(ledger: Ledger) -> None:
    value, transport = claim(ledger), SyntheticExecution()
    held, release, following = Event(), Event(), Event()

    def revoke() -> None:
        with platform_connection(ledger.source.source.dsn):
            ledger.source.source.grant(())
            held.set()
            assert release.wait(5)

    def dispatch() -> Any:
        following.set()
        return execute(ledger, transport, value)

    with ThreadPoolExecutor(max_workers=2) as pool:
        lead = pool.submit(revoke)
        try:
            assert held.wait(5)
            follower = pool.submit(dispatch)
            assert following.wait(5) and not follower.done()
        finally:
            release.set()
        lead.result(timeout=10)
        with pytest.raises(AccessDeniedError):
            follower.result(timeout=10)
    assert not transport.entered.is_set() and transport.sent == 0
    assert ledger.repository.usage(ledger.admission.id) == (0, 0)


@pytest.mark.parametrize("table", ["admission", "revocation", "claim", "completion", "outbox"])
@pytest.mark.parametrize("operation", ["UPDATE", "DELETE", "TRUNCATE"])
def test_accounting_history_cannot_be_rewritten(ledger: Ledger, table: str, operation: str) -> None:
    value = claim(ledger)
    ledger.repository.reserve(value)
    ledger.repository.complete(
        ProviderCompletion(
            claim_id=value.id,
            status="unknown",
            evidence_kind=None,
            cost_minor_units=None,
            input_tokens=None,
            output_tokens=None,
            output_hash=None,
            completed_at=datetime.now(UTC),
            trace_id=uuid4(),
        )
    )
    ledger.repository.revoke(ledger.admission, uuid4(), datetime.now(UTC))
    command = {
        "UPDATE": "UPDATE {} SET trace_id=trace_id",
        "DELETE": "DELETE FROM {}",
        "TRUNCATE": "TRUNCATE {}",
    }[operation].format("platform_provider_execution." + table)
    with pytest.raises(psycopg.Error):
        with psycopg.connect(ledger.source.source.dsn) as db:
            db.execute(command)
    assert ledger.repository.usage(ledger.admission.id) == (1, 5)


@pytest.mark.parametrize("ledger", ["deepseek"], indirect=True)
def test_deepseek_receipt_verifies_usage_cost_and_token_ceiling(ledger: Ledger) -> None:
    value = claim(ledger)
    ledger.repository.reserve(value)
    receipt = ProviderCompletion(
        claim_id=value.id,
        status="passed",
        evidence_kind="synthetic_transport",
        cost_minor_units=1,
        input_tokens=20,
        output_tokens=10,
        output_hash="c" * 64,
        completed_at=datetime.now(UTC),
        trace_id=uuid4(),
    )
    with pytest.raises(psycopg.errors.CheckViolation, match="provider receipt tariff mismatch"):
        ledger.repository.complete(receipt.model_copy(update={"output_tokens": 1025}))
    with pytest.raises(psycopg.errors.CheckViolation, match="provider receipt tariff mismatch"):
        ledger.repository.complete(receipt.model_copy(update={"cost_minor_units": 0}))
    ledger.repository.complete(receipt)
    assert ledger.repository.usage(ledger.admission.id) == (1, 1)
