"""Actual PostgreSQL/middleware integration, synthetic secret and transport only."""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from threading import Event
from typing import Literal
from uuid import UUID, uuid4

import psycopg
import pytest
from pydantic import SecretStr
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_model_credential_ingress import assert_private, request
from test_model_governance_domain import model
from test_model_governance_http import Scenario
from test_model_governance_http import scenario as scenario
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.authorization.catalog import ADMIN_ACTIONS
from agent_platform_api.authorization.domain import (
    DataScope,
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.model_credentials.authority import PlatformCredentialAuthority
from agent_platform_api.model_credentials.domain import (
    CredentialError,
    ProvisionCredential,
    RequestConnectionTest,
    RevokeCredential,
    SyntheticProbe,
    SyntheticResult,
)
from agent_platform_api.model_credentials.repository import PostgresCredentialRepository
from agent_platform_api.model_credentials.service import ModelCredentialService
from agent_platform_api.model_credentials.store import MemoryCredentialStore
from agent_platform_api.model_governance.domain import MetadataRecord
from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.persistence.model_credential_migrations import (
    ModelCredentialMigrationRunner,
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]
_SECRET = "synthetic-test-material-ONLY"


class Transport:
    evidence_kind: Literal["synthetic_transport"] = "synthetic_transport"

    def __init__(self) -> None:
        self.calls = 0

    def run(self, probe: SyntheticProbe, secret: SecretStr) -> SyntheticResult:
        assert secret.get_secret_value() == _SECRET
        assert probe.content == "platform synthetic connection probe"
        self.calls += 1
        return SyntheticResult(True)


@dataclass
class Integrated:
    source: Scenario
    service: ModelCredentialService
    model: MetadataRecord
    transport: Transport
    rules: tuple[PermissionPolicy, ...]

    @property
    def subject(self) -> Subject:
        return Subject(self.source.secured.reader_id, SubjectKind.HUMAN)


@pytest.fixture
def integrated(scenario: Scenario) -> Iterator[Integrated]:
    runner = ModelCredentialMigrationRunner(scenario.dsn)
    runner.up()
    extra = tuple(
        PermissionPolicy(
            uuid4(),
            scenario.role,
            PermissionDomain.PLATFORM,
            action,
            kind,
            DecisionEffect.ALLOW,
            environment="TEST",
        )
        for kind, actions in (
            ("model_credential", ("read", "provision", "use", "revoke")),
            ("model_registry", ("test_connection",)),
        )
        for action in actions
    )
    rules = scenario.rules + extra
    scenario.grant(rules)
    subject = Subject(scenario.secured.reader_id, SubjectKind.HUMAN)
    record = scenario.service.save(model(), "Synthetic model", subject, uuid4())
    transport = Transport()
    service = ModelCredentialService(
        PostgresCredentialRepository(scenario.dsn),
        PlatformCredentialAuthority(scenario.secured.access),
        MemoryCredentialStore(),
        transport,
    )
    scenario.secured.app.state.model_credentials = service
    try:
        yield Integrated(scenario, service, record, transport, rules)
    finally:
        runner.down()


def provision(value: Integrated, revision: int = 1) -> ProvisionCredential:
    return ProvisionCredential(
        expected_revision=revision,
        secret=SecretStr(_SECRET),
        reason="Synthetic input",
        idempotency_key=uuid4(),
    )


def test_real_pg_provision_commit_activation_test_once_and_revoke(integrated: Integrated) -> None:
    v = integrated
    body = {
        "expected_revision": 1,
        "secret": _SECRET,
        "reason": "Synthetic input",
        "idempotency_key": str(uuid4()),
    }
    import json

    path = f"/v1/model-registry/{v.model.id}/credential"
    status, staged, headers, _ = request(
        v.source.secured.app, path=path, chunks=(json.dumps(body).encode(),)
    )
    assert status == 201, staged
    assert staged["status"] == "unavailable"  # outer HTTP commit has not completed in the handler
    assert_private(headers)
    status, active, headers, _ = request(
        v.source.secured.app, path=path, method="GET", chunks=(b"",)
    )
    assert status == 200 and active["status"] == "available", active
    assert_private(headers)
    generation = UUID(str(active["generation"]))
    accepted = v.service.accept_test(
        v.model.id,
        RequestConnectionTest(
            expected_revision=2, credential_generation=generation, idempotency_key=uuid4()
        ),
        v.subject,
        uuid4(),
    )
    assert v.transport.calls == 0
    result = v.service.run_once(accepted.id, uuid4())
    assert result.status == "passed" and result.attempt_count == 1
    assert v.service.run_once(accepted.id, uuid4()) == result and v.transport.calls == 1
    revoked = v.service.revoke(
        v.model.id,
        RevokeCredential(
            expected_revision=2,
            generation=generation,
            reason="Synthetic revoke",
            idempotency_key=uuid4(),
        ),
        v.subject,
        uuid4(),
    )
    assert revoked.status == "revoked" and revoked.registry_revision == 3
    with psycopg.connect(v.source.dsn) as connection:
        assert connection.execute(
            "SELECT count(*) FROM platform_model_credentials.outbox"
        ).fetchone() == (5,)
        assert connection.execute(
            "SELECT count(*) FROM platform_model_credentials.test_revision"
        ).fetchone() == (3,)
        for table in (
            "owner",
            "generation",
            "binding_revision",
            "connection_test",
            "test_revision",
            "command_receipt",
            "outbox",
        ):
            rows = connection.execute(
                "SELECT to_jsonb(t)::text FROM platform_model_credentials." + table + " t"
            ).fetchall()
            assert _SECRET not in str(rows)


def test_authoritative_advisory_parent_owner_and_current_denials(integrated: Integrated) -> None:
    v, access = integrated, integrated.source.secured.access
    assert not any(
        a.resource_type == "model_credential" or a.action == "test_connection"
        for a in ADMIN_ACTIONS
    )
    with access.authenticated("reader-token"):
        assert access.decide("provision", "model_credential", v.model.id).allowed
        assert not access.decide("use", "model_credential", v.model.id).allowed
        assert not access.decide("read", "model_credential").allowed
        assert not access.decide("test_connection", "model_registry", v.model.id).allowed
    v.service.provision(v.model.id, provision(v), v.subject, uuid4())
    parent = access.directory.resource("model_registry", v.model.id)
    child = access.directory.resource("model_credential", v.model.id)
    assert parent.owner is None and parent.environment == "TEST"
    assert child.owner == v.subject
    with access.authenticated("reader-token"):
        assert access.decide("use", "model_credential", v.model.id).allowed
        assert access.decide("test_connection", "model_registry", v.model.id).allowed
    self_parent = tuple(
        replace(p, scope=DataScope.SELF_OWNED)
        if p.resource_type == "model_registry" and p.action == "update"
        else p
        for p in v.rules
    )
    v.source.grant(self_parent)
    with access.authenticated("reader-token"):
        assert not access.decide("provision", "model_credential", v.model.id).allowed
    with pytest.raises(AccessDeniedError):
        v.service.provision(v.model.id, provision(v, 2), v.subject, uuid4())
    v.source.grant(v.rules)
    v.source.service.disable(v.model.id, 2, "Disable", v.subject, uuid4())
    with access.authenticated("reader-token"):
        assert access.decide("read", "model_credential", v.model.id).allowed
        assert access.decide("revoke", "model_credential", v.model.id).allowed
        assert access.decide("test_connection", "model_registry", v.model.id).allowed
        for kind, action in (
            ("model_credential", "provision"),
            ("model_credential", "use"),
        ):
            assert not access.decide(action, kind, v.model.id).allowed


@pytest.mark.parametrize("table", ["outbox", "owner"])
def test_pg_truncate_is_rejected_and_history_survives(integrated: Integrated, table: str) -> None:
    v = integrated
    v.service.provision(v.model.id, provision(v), v.subject, uuid4())
    with psycopg.connect(v.source.dsn) as connection:
        with pytest.raises(psycopg.errors.CheckViolation, match="credential history is immutable"):
            with connection.transaction():
                connection.execute("TRUNCATE platform_model_credentials." + table + " CASCADE")
        assert connection.execute(
            "SELECT count(*) FROM platform_model_credentials.owner"
        ).fetchone() == (1,)
        assert connection.execute(
            "SELECT count(*) FROM platform_model_credentials.outbox"
        ).fetchone() == (1,)


@pytest.mark.parametrize("missing", ["save_command", "_event"])
def test_missing_receipt_or_outbox_rolls_back_registry_and_memory(
    integrated: Integrated, missing: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    v = integrated
    monkeypatch.setattr(v.service.repository, missing, lambda *args, **kwargs: None)
    with pytest.raises(psycopg.errors.CheckViolation, match="credential atomic journal incomplete"):
        v.service.provision(v.model.id, provision(v), v.subject, uuid4())
    assert v.source.service.repository.get("registry", v.model.id) == v.model
    assert v.service.state(v.model.id, v.subject, uuid4()).status == "missing"
    assert isinstance(v.service.store, MemoryCredentialStore)
    assert v.service.store._entries == {}


def test_outer_rollback_never_activates_and_restart_requires_reentry(
    integrated: Integrated,
) -> None:
    v = integrated
    body = provision(v)
    with pytest.raises(RuntimeError, match="synthetic outer rollback"):
        with platform_connection(v.source.dsn):
            staged = v.service.provision(v.model.id, body, v.subject, uuid4())
            assert staged.status == "unavailable" and staged.generation
            assert v.service.repository.committed_binding(staged.generation) is None
            raise RuntimeError("synthetic outer rollback")
    assert v.source.service.repository.get("registry", v.model.id) == v.model
    assert v.service.state(v.model.id, v.subject, uuid4()).status == "missing"
    assert isinstance(v.service.store, MemoryCredentialStore)
    assert all(not entry.active for entry in v.service.store._entries.values())
    committed = v.service.provision(v.model.id, provision(v), v.subject, uuid4())
    assert committed.generation
    assert v.service.state(v.model.id, v.subject, uuid4()).status == "available"
    restarted = ModelCredentialService(
        v.service.repository, v.service.authority, MemoryCredentialStore(), v.transport
    )
    assert restarted.state(v.model.id, v.subject, uuid4()).status == "unavailable"
    replacement = restarted.provision(v.model.id, provision(v, 2), v.subject, uuid4())
    assert replacement.generation != committed.generation
    assert restarted.state(v.model.id, v.subject, uuid4()).status == "available"


def test_parallel_replay_and_test_claim_have_one_durable_effect(integrated: Integrated) -> None:
    v = integrated
    body = provision(v)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(v.service.provision, v.model.id, body, v.subject, uuid4()) for _ in range(2)
        ]
        results = [f.result(timeout=10) for f in futures]
    assert results[0].generation == results[1].generation
    assert results[0].generation
    command = RequestConnectionTest(
        expected_revision=2, credential_generation=results[0].generation, idempotency_key=uuid4()
    )
    first = v.service.accept_test(v.model.id, command, v.subject, uuid4())
    assert v.service.accept_test(v.model.id, command, v.subject, uuid4()) == first
    with ThreadPoolExecutor(max_workers=2) as pool:
        attempts = [pool.submit(v.service.run_once, first.id, uuid4()) for _ in range(2)]
        outcomes = [f.result(timeout=10) for f in attempts]
    assert all(r.status in ("passed", "unknown") and r.attempt_count == 1 for r in outcomes)
    assert v.transport.calls == 1
    assert v.service.get_test(v.model.id, first.id, v.subject, uuid4()).status == "passed"
    with psycopg.connect(v.source.dsn) as connection:
        assert connection.execute(
            "SELECT count(*) FROM platform_model_credentials.generation"
        ).fetchone() == (1,)
        assert connection.execute(
            "SELECT count(*) FROM platform_model_credentials.command_receipt"
        ).fetchone() == (2,)


def test_ref_drift_revoke_retains_new_configuration_and_disabled_lifecycle(
    integrated: Integrated,
) -> None:
    v = integrated
    state = v.service.provision(v.model.id, provision(v), v.subject, uuid4())
    assert state.generation
    changed = model().model_copy(
        update={
            "name": "Changed metadata",
            "credential_reference": "credential://synthetic-replacement",
        }
    )
    v.source.service.save(changed, "Edit reference", v.subject, uuid4(), v.model.id, 2)
    assert v.service.state(v.model.id, v.subject, uuid4()).status == "unavailable"
    revoked = v.service.revoke(
        v.model.id,
        RevokeCredential(
            expected_revision=3,
            generation=state.generation,
            reason="Revoke old",
            idempotency_key=uuid4(),
        ),
        v.subject,
        uuid4(),
    )
    assert revoked.status == "revoked"
    assert v.source.service.repository.get("registry", v.model.id).configuration == changed
    replacement = v.service.provision(v.model.id, provision(v, 4), v.subject, uuid4())
    assert replacement.generation and replacement.generation != state.generation
    v.source.service.disable(v.model.id, 5, "Disable", v.subject, uuid4())
    with pytest.raises(CredentialError):
        v.service.provision(v.model.id, provision(v, 6), v.subject, uuid4())
    current = v.source.service.repository.get("registry", v.model.id)
    v.service.revoke(
        v.model.id,
        RevokeCredential(
            expected_revision=6,
            generation=replacement.generation,
            reason="Revoke disabled",
            idempotency_key=uuid4(),
        ),
        v.subject,
        uuid4(),
    )
    assert (
        v.source.service.repository.get("registry", v.model.id).configuration
        == current.configuration
    )
    assert v.source.service.repository.get("registry", v.model.id).disabled


def test_source_forgery_is_rejected_before_uniqueness(integrated: Integrated) -> None:
    from psycopg import sql
    from psycopg.rows import dict_row
    from psycopg.types.json import Jsonb

    v = integrated
    v.service.provision(v.model.id, provision(v), v.subject, uuid4())
    with psycopg.connect(v.source.dsn, row_factory=dict_row) as connection:
        original = connection.execute("SELECT * FROM platform_model_credentials.outbox").fetchone()
        assert original
        for field, value in (
            ("trace_id", uuid4()),
            ("actor_id", v.source.secured.admin_id),
            ("generation", uuid4()),
            ("source_revision", 999),
        ):
            forged = {k: val for k, val in original.items() if k != "sequence"}
            forged.update(id=uuid4(), **{field: value})
            payload = {
                **forged["payload"],
                "id": str(forged["id"]),
                field: value if isinstance(value, int) else str(value),
            }
            forged["payload"] = Jsonb(payload)
            with pytest.raises(
                psycopg.errors.CheckViolation, match="credential event source mismatch"
            ):
                with connection.transaction():
                    connection.execute(
                        sql.SQL(
                            "INSERT INTO platform_model_credentials.outbox ({}) VALUES ({})"
                        ).format(
                            sql.SQL(",").join(map(sql.Identifier, forged)),
                            sql.SQL(",").join(sql.Placeholder() for _ in forged),
                        ),
                        list(forged.values()),
                    )
        assert connection.execute(
            "SELECT count(*) AS n FROM platform_model_credentials.outbox"
        ).fetchone() == {"n": 1}


@pytest.mark.parametrize("first", ["command", "revocation"])
def test_security_latch_orders_revocation_and_provision(
    integrated: Integrated, first: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    v = integrated
    held, release, competing = Event(), Event(), Event()
    original = v.service.repository.save_command

    def command() -> object:
        if first == "revocation":
            competing.set()
        return v.service.provision(v.model.id, provision(v), v.subject, uuid4())

    def save_command(receipt: object) -> None:
        held.set()
        assert release.wait(5)
        original(receipt)  # type: ignore[arg-type]

    def revoke() -> None:
        if first == "command":
            competing.set()
            v.source.grant(())
        else:
            with platform_connection(v.source.dsn):
                v.source.grant(())
                held.set()
                assert release.wait(5)

    if first == "command":
        monkeypatch.setattr(v.service.repository, "save_command", save_command)
    with ThreadPoolExecutor(max_workers=2) as pool:
        lead = pool.submit(command if first == "command" else revoke)
        try:
            assert held.wait(5)
            follower = pool.submit(revoke if first == "command" else command)
            assert competing.wait(5)
            assert not follower.done()
        finally:
            release.set()
        lead.result(timeout=10)
        if first == "revocation":
            with pytest.raises(AccessDeniedError):
                follower.result(timeout=10)
        else:
            follower.result(timeout=10)
    with psycopg.connect(v.source.dsn) as connection:
        assert connection.execute(
            "SELECT count(*) FROM platform_model_credentials.owner"
        ).fetchone() == ((1,) if first == "command" else (0,))
    with pytest.raises(AccessDeniedError):
        v.service.state(v.model.id, v.subject, uuid4())


@pytest.mark.parametrize(
    "case",
    [
        "duplicate",
        "query",
        "compression",
        "http",
        "invalid_id",
        "get_body",
        "unknown",
        "boolean_revision",
        "missing_auth",
        "oversized",
    ],
)
def test_actual_credential_http_inputs_remain_closed_and_redacted(
    integrated: Integrated, case: str
) -> None:
    import json

    v = integrated
    path = f"/v1/model-registry/{v.model.id}/credential"
    body: dict[str, object] = {
        "expected_revision": 1,
        "secret": _SECRET,
        "reason": "Synthetic",
        "idempotency_key": str(uuid4()),
    }
    if case == "unknown":
        body["arbitrary"] = _SECRET
    if case == "boolean_revision":
        body["expected_revision"] = True
    raw = json.dumps(body).encode()
    if case == "duplicate":
        raw = raw[:-1] + b',"secret":"duplicate-synthetic"}'
    if case == "oversized":
        raw += b" " * 16384
    if case == "invalid_id":
        path = "/v1/model-registry/invalid/credential"
    status, response, headers, _ = request(
        v.source.secured.app,
        path=path,
        method="GET" if case == "get_body" else "POST",
        chunks=(raw,),
        token=None if case == "missing_auth" else "reader-token",
        scheme="http" if case == "http" else "https",
        query=b"secret=synthetic" if case == "query" else b"",
        extra_headers=((b"content-encoding", b"gzip"),) if case == "compression" else (),
    )
    assert status == {"compression": 415, "http": 400, "missing_auth": 401, "oversized": 413}.get(
        case, 422
    ), response
    assert set(response) == {"code"} and _SECRET not in json.dumps(response)
    assert_private(headers)
    assert v.source.service.repository.get("registry", v.model.id).revision == 1
    assert isinstance(v.service.store, MemoryCredentialStore)
    assert v.service.store._entries == {}


def test_first_provision_self_use_is_denied_by_api_and_advisory(integrated: Integrated) -> None:
    v = integrated
    rules = tuple(
        replace(p, scope=DataScope.SELF_OWNED)
        if p.resource_type == "model_credential" and p.action == "use"
        else p
        for p in v.rules
    )
    v.source.grant(rules)
    with v.source.secured.access.authenticated("reader-token"):
        assert not v.source.secured.access.decide(
            "provision", "model_credential", v.model.id
        ).allowed
    with pytest.raises(AccessDeniedError):
        v.service.provision(v.model.id, provision(v), v.subject, uuid4())
    assert v.service.state(v.model.id, v.subject, uuid4()).status == "missing"
    assert v.source.service.repository.get("registry", v.model.id).revision == 1
    assert isinstance(v.service.store, MemoryCredentialStore)
    assert v.service.store._entries == {}


def test_disabled_registry_preserves_history_read_permission(integrated: Integrated) -> None:
    v = integrated
    staged = v.service.provision(v.model.id, provision(v), v.subject, uuid4())
    assert staged.generation
    accepted = v.service.accept_test(
        v.model.id,
        RequestConnectionTest(
            expected_revision=2, credential_generation=staged.generation, idempotency_key=uuid4()
        ),
        v.subject,
        uuid4(),
    )
    result = v.service.run_once(accepted.id, uuid4())
    v.source.service.disable(v.model.id, 2, "Disable", v.subject, uuid4())
    with v.source.secured.access.authenticated("reader-token"):
        assert v.source.secured.access.decide(
            "test_connection", "model_registry", v.model.id
        ).allowed
        assert not v.source.secured.access.decide("use", "model_credential", v.model.id).allowed
    assert v.service.get_test(v.model.id, accepted.id, v.subject, uuid4()) == result
    with pytest.raises(CredentialError):
        v.service.accept_test(
            v.model.id,
            RequestConnectionTest(
                expected_revision=3,
                credential_generation=staged.generation,
                idempotency_key=uuid4(),
            ),
            v.subject,
            uuid4(),
        )


def test_authorized_non_custodian_shares_lifecycle_and_disabled_custodian(
    integrated: Integrated,
) -> None:
    """A9: the custodian is immutable storage metadata; authorized Humans act on grants.

    FK-bound revision/receipt rows stay custodian-keyed by schema contract; the acting
    requester is durably recorded in decision_audit and connection_test.requested_by.
    """
    v = integrated
    secured = v.source.secured
    staged = v.service.provision(v.model.id, provision(v), v.subject, uuid4())
    assert staged.generation
    custodian = v.subject.id
    other_user = secured.identities.create_platform_user()
    secured.roles.assign_user(v.source.role, other_user.id)
    other = Subject(other_user.id, SubjectKind.HUMAN)
    state = v.service.state(v.model.id, other, uuid4())
    assert state.status == "available" and state.owner_id == custodian
    replacement_trace = uuid4()
    replaced = v.service.provision(v.model.id, provision(v, 2), other, replacement_trace)
    assert replaced.status == "unavailable" and replaced.owner_id == custodian
    generation = replaced.generation
    assert generation is not None and generation != staged.generation
    with psycopg.connect(v.source.dsn) as connection:
        assert connection.execute(
            "SELECT owner_id FROM platform_model_credentials.owner WHERE registry_id=%s",
            (v.model.id,),
        ).fetchone() == (custodian,)
        assert connection.execute(
            "SELECT owner_id FROM platform_model_credentials.generation WHERE generation=%s",
            (generation,),
        ).fetchone() == (custodian,)
        # binding_revision.actor_id is composite-FK bound to the custodian; the replacer
        # is recorded durably in requested_by and the authorization audit under one trace.
        revisions = connection.execute(
            "SELECT actor_id,requested_by FROM platform_model_credentials.binding_revision "
            "WHERE registry_id=%s ORDER BY registry_revision",
            (v.model.id,),
        ).fetchall()
        assert [row[0] for row in revisions] == [custodian] * len(revisions)
        assert revisions[-1][1] == other.id
        assert connection.execute(
            "SELECT count(*) FROM platform_access.decision_audit "
            "WHERE subject_id=%s AND trace_id=%s AND action='provision' "
            "AND resource_type='model_credential'",
            (other.id, str(replacement_trace)),
        ).fetchone() == (1,)
    secured.identities.set_platform_user_status(
        custodian, LifecycleStatus.DISABLED
    )
    # A disabled custodian does not block an authorized non-custodian Human.
    assert v.service.state(v.model.id, other, uuid4()).status == "available"
    accepted = v.service.accept_test(
        v.model.id,
        RequestConnectionTest(
            expected_revision=3, credential_generation=generation, idempotency_key=uuid4()
        ),
        other,
        uuid4(),
    )
    with psycopg.connect(v.source.dsn) as connection:
        assert connection.execute(
            "SELECT owner_id,requested_by FROM platform_model_credentials.connection_test "
            "WHERE id=%s",
            (accepted.id,),
        ).fetchone() == (custodian, other.id)
    result = v.service.run_once(accepted.id, uuid4())
    assert result.status == "passed" and result.attempt_count == 1
    assert v.service.get_test(v.model.id, accepted.id, other, uuid4()).status == "passed"
    binding = v.service.use_binding(v.model.id, 3, generation, other, uuid4())
    assert binding.owner_id == custodian
    secret = v.service.resolve_for_use(v.model.id, 3, generation, other, uuid4())
    assert secret.get_secret_value() == _SECRET
    revoked = v.service.revoke(
        v.model.id,
        RevokeCredential(
            expected_revision=3,
            generation=generation,
            reason="Synthetic revoke",
            idempotency_key=uuid4(),
        ),
        other,
        uuid4(),
    )
    assert revoked.status == "revoked" and revoked.owner_id == custodian
    with psycopg.connect(v.source.dsn) as connection:
        assert connection.execute(
            "SELECT actor_id,requested_by FROM platform_model_credentials.binding_revision "
            "WHERE registry_id=%s ORDER BY registry_revision DESC LIMIT 1",
            (v.model.id,),
        ).fetchone() == (custodian, other.id)
    with pytest.raises(AccessDeniedError):
        v.service.state(v.model.id, Subject(secured.admin_id, SubjectKind.HUMAN), uuid4())
    with pytest.raises(CredentialError, match="credential_denied"):
        v.service.state(v.model.id, Subject(uuid4(), SubjectKind.SERVICE), uuid4())


@pytest.mark.parametrize("missing", ["save_command", "_event"])
def test_accept_test_requires_receipt_and_outbox(
    integrated: Integrated, missing: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    v = integrated
    staged = v.service.provision(v.model.id, provision(v), v.subject, uuid4())
    assert staged.generation
    monkeypatch.setattr(v.service.repository, missing, lambda *args, **kwargs: None)
    with pytest.raises(psycopg.errors.CheckViolation, match="credential atomic journal incomplete"):
        v.service.accept_test(
            v.model.id,
            RequestConnectionTest(
                expected_revision=2,
                credential_generation=staged.generation,
                idempotency_key=uuid4(),
            ),
            v.subject,
            uuid4(),
        )
    with psycopg.connect(v.source.dsn) as connection:
        for table in ("connection_test", "test_revision"):
            assert connection.execute(
                "SELECT count(*) FROM platform_model_credentials." + table
            ).fetchone() == (0,)
        assert connection.execute(
            "SELECT count(*) FROM platform_model_credentials.command_receipt"
        ).fetchone() == (1,)
    assert v.transport.calls == 0


def test_late_restrictive_down_failure_rolls_back_every_table_and_guard(
    integrated: Integrated,
) -> None:
    v = integrated
    v.service.provision(v.model.id, provision(v), v.subject, uuid4())
    with psycopg.connect(v.source.dsn) as connection:
        connection.execute(
            "CREATE VIEW public.synthetic_model_owner_dependency AS SELECT registry_id FROM "
            "platform_model_credentials.owner"
        )

    def snapshot() -> object:
        with psycopg.connect(v.source.dsn) as connection:
            return (
                connection.execute(
                    "SELECT tablename FROM pg_tables WHERE "
                    "schemaname='platform_model_credentials' ORDER BY tablename"
                ).fetchall(),
                connection.execute(
                    "SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint WHERE "
                    "connamespace='platform_model_credentials'::regnamespace ORDER BY conname"
                ).fetchall(),
                connection.execute(
                    "SELECT tgname, pg_get_triggerdef(t.oid) FROM pg_trigger t JOIN "
                    "pg_class c ON c.oid=t.tgrelid WHERE "
                    "c.relnamespace='platform_model_credentials'::regnamespace ORDER BY "
                    "tgname,t.tgrelid"
                ).fetchall(),
                connection.execute(
                    "SELECT registry_id,owner_id,current_revision FROM "
                    "platform_model_credentials.owner"
                ).fetchall(),
            )

    try:
        expected = snapshot()
        with pytest.raises(psycopg.errors.DependentObjectsStillExist):
            ModelCredentialMigrationRunner(v.source.dsn).down()
        assert snapshot() == expected
        assert v.service.state(v.model.id, v.subject, uuid4()).status == "available"
    finally:
        with psycopg.connect(v.source.dsn) as connection:
            connection.execute("DROP VIEW public.synthetic_model_owner_dependency")


@pytest.mark.parametrize(
    "invalid", ["blocked_null_code", "passed_null_evidence", "unknown_no_revision"]
)
def test_test_transition_null_and_revision_guards(integrated: Integrated, invalid: str) -> None:
    v = integrated
    staged = v.service.provision(v.model.id, provision(v), v.subject, uuid4())
    assert staged.generation
    accepted = v.service.accept_test(
        v.model.id,
        RequestConnectionTest(
            expected_revision=2, credential_generation=staged.generation, idempotency_key=uuid4()
        ),
        v.subject,
        uuid4(),
    )
    with psycopg.connect(v.source.dsn) as connection:
        expected_error = (
            psycopg.errors.ForeignKeyViolation
            if invalid == "unknown_no_revision"
            else psycopg.errors.CheckViolation
        )
        with pytest.raises(expected_error) as failure:
            with connection.transaction():
                if invalid == "blocked_null_code":
                    connection.execute(
                        "UPDATE platform_model_credentials.connection_test SET "
                        "status='blocked',code=NULL,completed_at=created_at,revision=2 WHERE id=%s",
                        (accepted.id,),
                    )
                else:
                    connection.execute(
                        "UPDATE platform_model_credentials.connection_test SET "
                        "status='unknown',attempt_count=1,revision=2 WHERE id=%s",
                        (accepted.id,),
                    )
                    if invalid == "passed_null_evidence":
                        connection.execute(
                            "UPDATE platform_model_credentials.connection_test SET "
                            "status='passed',evidence_kind=NULL,completed_at=created_at,"
                            "revision=3 WHERE id=%s",
                            (accepted.id,),
                        )
                    else:
                        connection.execute("SET CONSTRAINTS ALL IMMEDIATE")
        if invalid != "unknown_no_revision":
            assert failure.value.diag.constraint_name is not None
        assert connection.execute(
            "SELECT status,attempt_count,revision FROM "
            "platform_model_credentials.connection_test WHERE id=%s",
            (accepted.id,),
        ).fetchone() == ("accepted", 0, 1)
