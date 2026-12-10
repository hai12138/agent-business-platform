"""Synthetic authority/secret/transport only; not engine qualification or supplier spending."""

from __future__ import annotations

import copy
import json
import socket
import threading
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi import Request
from pydantic import SecretStr, ValidationError
from test_access_http import access_request

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.content.configuration import ExactConfigurationReference
from agent_platform_api.content_provider import codec
from agent_platform_api.content_provider.domain import (
    Admission,
    BrokerError,
    BudgetPolicy,
    Completion,
    Envelope,
    IssuedLease,
    Lease,
    Purpose,
    Reservation,
    SourceFile,
    WorkloadContext,
    canonical,
    sha,
)
from agent_platform_api.content_provider.http import create_broker_app
from agent_platform_api.content_provider.ports import Ledger, Phase
from agent_platform_api.content_provider.service import ContentProviderBroker


def reference() -> ExactConfigurationReference:
    return ExactConfigurationReference(id=uuid4(), revision=1, sha256="a" * 64)


def material(
    purpose: Purpose = "query_embedding", inputs: tuple[str, ...] = ("synthetic query",)
) -> Admission:
    now = datetime.now(UTC) - timedelta(seconds=1)
    context = WorkloadContext(
        actor_id=uuid4(),
        asset_id=uuid4(),
        source_revision=1,
        generation_id=uuid4(),
        source_digest="1" * 64,
        configuration_digest="2" * 64,
        purpose=purpose,
        command_id=uuid4() if purpose == "query_embedding" else None,
        target_id=uuid4() if purpose == "document_embedding" else None,
        state_revision=3 if purpose == "document_embedding" else None,
        attempt_id=uuid4() if purpose == "document_embedding" else None,
        fence=uuid4() if purpose == "document_embedding" else None,
    )
    policy = BudgetPolicy(
        id=uuid4(),
        revision=1,
        approval=reference(),
        owner_id=context.actor_id,
        asset_id=context.asset_id,
        generation_id=context.generation_id,
        purpose=purpose,
        max_requests=2,
        max_input_bytes=32768,
        max_tokens=64,
        max_cost_minor=64,
        request_max_tokens=32,
        rate_numerator=1,
        rate_denominator=1,
        currency="USD",
        issued_at=now,
        expires_at=now + timedelta(minutes=10),
    )
    return Admission(
        id=uuid4(),
        context=context,
        policy=policy,
        model=reference(),
        provider="synthetic",
        upstream_model="fixture-embedding",
        endpoint="https://provider.example.test/v1/embeddings",
        allowed_addresses=("8.8.8.8",),
        dimensions=2,
        credential=reference(),
        credential_generation=uuid4(),
        model_qualification=reference(),
        source_manifest=reference(),
        sources=(SourceFile(id=uuid4(), sha256="3" * 64),),
        classification="Internal",
        engine_egress=reference(),
        provider_egress=reference(),
        engine_artifact=reference(),
        network_proof=reference(),
        engine_binding=reference(),
        engine_instance=uuid4(),
        engine_model_handle="work-" + uuid4().hex,
        envelopes=(
            Envelope(
                digest=sha(canonical(list(inputs))),
                input_bytes=sum(len(v.encode()) for v in inputs),
                items=len(inputs),
                max_tokens=32,
            ),
        ),
        issued_at=now,
        expires_at=policy.expires_at,
        deadline_seconds=2,
    )


@dataclass
class MemoryLedger:
    clock: datetime = field(default_factory=lambda: datetime.now(UTC))
    policies: dict[UUID, BudgetPolicy] = field(default_factory=dict)
    admissions: dict[UUID, Admission] = field(default_factory=dict)
    leases: dict[UUID, Lease] = field(default_factory=dict)
    revoked_leases: set[UUID] = field(default_factory=set)
    requests: dict[UUID, Reservation] = field(default_factory=dict)
    claims: set[UUID] = field(default_factory=set)
    results: dict[UUID, Completion] = field(default_factory=dict)
    reconciled: dict[UUID, Completion] = field(default_factory=dict)
    lock: threading.RLock = field(default_factory=threading.RLock)
    depth: int = 0
    commits: int = 0
    fail_commit: int | None = None
    ambiguous: bool = False

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with self.lock:
            outer = self.depth == 0
            names = (
                "policies",
                "admissions",
                "leases",
                "revoked_leases",
                "requests",
                "claims",
                "results",
                "reconciled",
            )
            snapshot = {n: copy.deepcopy(getattr(self, n)) for n in names} if outer else {}
            self.depth += 1
            committed = False
            try:
                yield
                if outer:
                    self.commits += 1
                    if self.commits == self.fail_commit:
                        committed = self.ambiguous
                        raise OSError("synthetic commit acknowledgement lost")
            except Exception:
                if outer and not committed:
                    for name, value in snapshot.items():
                        setattr(self, name, value)
                raise
            finally:
                self.depth -= 1

    def now(self) -> datetime:
        return self.clock

    def save_policy(self, policy: BudgetPolicy, trace_id: UUID) -> None:
        if policy.id in self.policies and self.policies[policy.id] != policy:
            raise BrokerError("content_provider_conflict")
        self.policies[policy.id] = policy

    def save_admission(self, admission: Admission, trace_id: UUID) -> None:
        if admission.id in self.admissions and self.admissions[admission.id] != admission:
            raise BrokerError("content_provider_conflict")
        self.admissions[admission.id] = admission

    def admission(self, identity: UUID) -> Admission:
        return self.admissions[identity]

    def current_admission(self, context: WorkloadContext) -> Admission:
        values = [a for a in self.admissions.values() if a.context == context]
        if len(values) != 1:
            raise BrokerError()
        return values[0]

    def save_lease(self, lease: Lease, trace_id: UUID) -> None:
        if any(v.admission_id == lease.admission_id for v in self.leases.values()):
            raise BrokerError("content_provider_conflict")
        self.leases[lease.id] = lease

    def lease(self, token_digest: str) -> Lease:
        matches = [v for v in self.leases.values() if v.token_digest == token_digest]
        if not matches:
            raise BrokerError("content_provider_denied")
        return matches[0]

    def revoked(self, lease_id: UUID) -> bool:
        return lease_id in self.revoked_leases

    def revoke(self, lease_id: UUID, trace_id: UUID) -> None:
        self.revoked_leases.add(lease_id)

    def reservation(self, lease_id: UUID, request_digest: str) -> Reservation | None:
        return next(
            (
                r
                for r in self.requests.values()
                if (r.lease_id, r.request_digest) == (lease_id, request_digest)
            ),
            None,
        )

    def reservations(self, admission_id: UUID) -> tuple[Reservation, ...]:
        return tuple(r for r in self.requests.values() if r.admission_id == admission_id)

    def save_reservation(self, reservation: Reservation) -> None:
        self.requests[reservation.id] = reservation

    def claim(self, reservation_id: UUID, trace_id: UUID) -> bool:
        if reservation_id in self.claims:
            return False
        self.claims.add(reservation_id)
        return True

    def claimed(self, reservation_id: UUID) -> bool:
        return reservation_id in self.claims

    def completion(self, reservation_id: UUID) -> Completion | None:
        return self.results.get(reservation_id)

    def complete(self, completion: Completion) -> None:
        assert completion.reservation_id not in self.results
        self.results[completion.reservation_id] = completion

    def reconcile(self, completion: Completion) -> None:
        assert self.results[completion.reservation_id].disposition == "unknown"
        assert completion.response is None and completion.usage is not None
        self.reconciled[completion.reservation_id] = completion


@dataclass
class SyntheticAuthority:
    expected: Admission
    allowed: bool = True
    calls: list[Phase] = field(default_factory=list)

    def require(
        self, admission: Admission, subject: Subject, trace_id: UUID, *, phase: Phase
    ) -> None:
        self.calls.append(phase)
        if (
            not self.allowed
            or admission != self.expected
            or subject.id != admission.context.actor_id
        ):
            raise BrokerError("content_provider_denied")


@dataclass
class SyntheticSecrets:
    calls: int = 0

    def resolve(self, admission: Admission, subject: Subject, trace_id: UUID) -> SecretStr:
        self.calls += 1
        return SecretStr("synthetic-provider-key")


def provider_response(admission: Admission, *, tokens: int = 4, items: int = 1) -> bytes:
    return canonical(
        {
            "object": "list",
            "model": admission.upstream_model,
            "data": [
                {"object": "embedding", "index": i, "embedding": [0.25, -0.5]} for i in range(items)
            ],
            "usage": {"prompt_tokens": tokens, "total_tokens": tokens},
            "id": "synthetic-request",
        }
    )


@dataclass
class SyntheticTransport:
    calls: int = 0
    fail: bool = False
    reply: bytes | None = None
    before_response: Callable[[], None] | None = None

    def send(
        self,
        admission: Admission,
        body: bytes,
        secret: SecretStr,
        *,
        before_send: Callable[[], float],
    ) -> bytes:
        assert before_send() > 0
        self.calls += 1
        assert secret.get_secret_value() == "synthetic-provider-key"
        assert json.loads(body)["model"] == admission.upstream_model
        if self.before_response:
            self.before_response()
        if self.fail:
            raise TimeoutError("synthetic lost response with no replay")
        return self.reply if self.reply is not None else provider_response(admission)


@dataclass
class Fixture:
    admission: Admission
    repository: Ledger
    authority: SyntheticAuthority
    credentials: SyntheticSecrets
    transport: SyntheticTransport
    service: ContentProviderBroker
    lease: IssuedLease

    @property
    def actor(self) -> Subject:
        return Subject(self.admission.context.actor_id, SubjectKind.HUMAN)

    @property
    def body(self) -> bytes:
        return canonical(
            {"model": self.admission.engine_model_handle, "input": ["synthetic query"]}
        )

    def execute(self, body: bytes | None = None) -> bytes:
        return self.service.execute(
            self.lease.credential,
            self.admission.engine_instance,
            self.body if body is None else body,
            uuid4(),
        )


def build(admission: Admission | None = None, repository: Ledger | None = None) -> Fixture:
    a, r = admission or material(), repository or MemoryLedger()
    authority, credentials, transport = (
        SyntheticAuthority(a),
        SyntheticSecrets(),
        SyntheticTransport(),
    )
    service = ContentProviderBroker(
        r, authority=authority, credentials=credentials, transport=transport
    )
    actor = Subject(a.context.actor_id, SubjectKind.HUMAN)
    service.admit(a, actor, uuid4())
    lease = service.issue_lease(a.id, actor, uuid4())
    return Fixture(a, r, authority, credentials, transport, service, lease)


@pytest.fixture
def broker(monkeypatch: pytest.MonkeyPatch) -> Fixture:
    def reject(*args: object, **kwargs: object) -> None:
        pytest.fail("synthetic broker test attempted a real socket")

    monkeypatch.setattr(socket, "create_connection", reject)
    return build()


def test_success_replay_and_restart_do_not_resolve_key_or_send_again(broker: Fixture) -> None:
    first = broker.execute()
    broker.service = ContentProviderBroker(
        broker.repository,
        authority=broker.authority,
        credentials=broker.credentials,
        transport=broker.transport,
    )
    assert broker.execute() == first
    results = broker.service.completed(
        broker.admission.context, subject=broker.actor, trace_id=uuid4()
    )
    assert len(results) == 1 and results[0].usage is not None
    assert results[0].usage.total_tokens == results[0].usage.cost_minor == 4
    assert broker.transport.calls == broker.credentials.calls == 1
    assert broker.authority.calls.count("read") >= 2
    assert broker.lease.credential.get_secret_value() not in repr(broker.lease)
    assert "credential" not in broker.lease.model_dump()


@pytest.mark.parametrize("provider", ["阿里云百炼", "OpenAI Compatible", "e\u0301", "é"])
def test_governed_provider_name_survives_admission_accounting_and_replay(
    provider: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def reject(*args: object, **kwargs: object) -> None:
        pytest.fail("provider-name regression attempted a real socket")

    monkeypatch.setattr(socket, "create_connection", reject)
    payload = material().model_dump()
    admission = Admission.model_validate(
        payload | {"provider": provider, "provider_egress": payload["engine_egress"]}
    )
    current = build(admission)
    first = current.execute()
    assert current.execute() == first
    assert current.repository.admission(admission.id).provider == provider
    assert Admission.model_validate_json(admission.model_dump_json()).provider == provider
    completions = current.service.completed(
        admission.context, subject=current.actor, trace_id=uuid4()
    )
    assert len(completions) == 1 and completions[0].usage is not None
    assert completions[0].usage.total_tokens == 4
    assert current.credentials.calls == current.transport.calls == 1


@pytest.mark.parametrize("provider", ["", "供" * 101, 7, None])
def test_provider_metadata_still_requires_a_bounded_string(provider: object) -> None:
    with pytest.raises(ValidationError):
        Admission.model_validate(material().model_dump() | {"provider": provider})


@pytest.mark.parametrize("collision", ["egress_revision", "egress_digest", "credential", "model"])
def test_shared_egress_does_not_allow_distinct_revisions_or_other_proof_collisions(
    collision: str,
) -> None:
    payload = material().model_dump()
    payload["provider_egress"] = dict(payload["engine_egress"])
    if collision == "egress_revision":
        payload["provider_egress"]["revision"] += 1
    elif collision == "egress_digest":
        payload["provider_egress"]["sha256"] = "b" * 64
    elif collision == "credential":
        payload["credential"] = dict(payload["engine_egress"])
    else:
        payload["model_qualification"] = dict(payload["network_proof"])
    with pytest.raises(ValidationError, match="independent_proofs_required"):
        Admission.model_validate(payload)


@pytest.mark.parametrize("missing", ["authority", "credentials", "transport"])
def test_default_missing_ports_never_reserve_or_send(broker: Fixture, missing: str) -> None:
    setattr(broker.service, missing, None)
    with pytest.raises(BrokerError, match="unavailable"):
        broker.execute()
    assert broker.repository.reservations(broker.admission.id) == ()
    assert broker.transport.calls == broker.credentials.calls == 0


@pytest.mark.parametrize("kind", [SubjectKind.HUMAN, SubjectKind.SERVICE])
def test_foreign_or_service_identity_cannot_issue(broker: Fixture, kind: SubjectKind) -> None:
    with pytest.raises(BrokerError, match="denied"):
        broker.service.admit(broker.admission, Subject(uuid4(), kind), uuid4())
    assert broker.transport.calls == broker.credentials.calls == 0


def test_authority_revoked_before_reserve_and_on_cached_read(broker: Fixture) -> None:
    broker.authority.allowed = False
    with pytest.raises(BrokerError, match="denied"):
        broker.execute()
    assert not broker.repository.reservations(broker.admission.id)
    broker.authority.allowed = True
    broker.execute()
    broker.authority.allowed = False
    with pytest.raises(BrokerError, match="denied"):
        broker.execute()
    with pytest.raises(BrokerError, match="denied"):
        broker.service.completed(broker.admission.context, subject=broker.actor, trace_id=uuid4())
    assert broker.transport.calls == broker.credentials.calls == 1


@pytest.mark.parametrize(
    "field",
    [
        "source_manifest",
        "engine_binding",
        "network_proof",
        "provider_egress",
        "model_qualification",
        "credential",
    ],
)
def test_forged_exact_reference_is_not_authority(broker: Fixture, field: str) -> None:
    changed = broker.admission.model_copy(update={field: reference()})
    with pytest.raises(BrokerError, match="denied"):
        broker.service.admit(changed, broker.actor, uuid4())
    assert broker.credentials.calls == broker.transport.calls == 0


def test_unknown_holds_budget_and_replay_is_read_only(broker: Fixture) -> None:
    broker.transport.fail = True
    for _ in range(3):
        with pytest.raises(BrokerError, match="unknown"):
            broker.execute()
    (r,) = broker.repository.reservations(broker.admission.id)
    c = broker.repository.completion(r.id)
    assert c and c.disposition == "unknown" and c.usage is None and c.response is None
    assert r.max_tokens == r.max_cost_minor == 32
    assert broker.transport.calls == broker.credentials.calls == 1


def test_concurrent_identical_requests_send_exactly_once(broker: Fixture) -> None:
    barrier = threading.Event()

    def wait_response() -> None:
        barrier.wait(timeout=3)

    broker.transport.before_response = wait_response
    with ThreadPoolExecutor(max_workers=4) as pool:
        first = pool.submit(broker.execute)
        while broker.transport.calls == 0:
            threading.Event().wait(0.001)
        followers = [pool.submit(broker.execute) for _ in range(3)]
        for result in followers:
            with pytest.raises(BrokerError, match="unknown"):
                result.result(timeout=5)
        barrier.set()
        assert first.result(timeout=5)
    assert broker.transport.calls == broker.credentials.calls == 1
    assert len(broker.repository.reservations(broker.admission.id)) == 1


@pytest.mark.parametrize("ambiguous", [False, True])
def test_claim_commit_failure_never_sends(broker: Fixture, ambiguous: bool) -> None:
    r = broker.repository
    assert isinstance(r, MemoryLedger)
    r.fail_commit, r.ambiguous = r.commits + 2, ambiguous
    with pytest.raises(OSError):
        broker.execute()
    assert broker.transport.calls == broker.credentials.calls == 0
    r.fail_commit = None
    if ambiguous:
        with pytest.raises(BrokerError, match="unknown"):
            broker.execute()
        assert broker.transport.calls == 0
    else:
        assert broker.execute()
        assert broker.transport.calls == 1


def test_cancel_before_claim_is_proven_no_send(broker: Fixture) -> None:
    r = broker.service.reserve(
        broker.lease.credential, broker.admission.engine_instance, broker.body, uuid4()
    )
    broker.service.cancel(broker.lease.credential, broker.admission.engine_instance, uuid4())
    c = broker.repository.completion(r.id)
    assert c and c.disposition == "cancelled" and not broker.repository.claimed(r.id)
    with pytest.raises(BrokerError, match="denied"):
        broker.execute()
    assert broker.credentials.calls == broker.transport.calls == 0


def test_cancel_after_claim_retains_late_accounting_without_vectors(broker: Fixture) -> None:
    broker.transport.before_response = lambda: broker.service.cancel(
        broker.lease.credential, broker.admission.engine_instance, uuid4()
    )
    with pytest.raises(BrokerError, match="denied"):
        broker.execute()
    r = broker.repository
    assert isinstance(r, MemoryLedger)
    assert len(r.results) == len(r.reconciled) == 1
    assert next(iter(r.results.values())).disposition == "unknown"
    late = next(iter(r.reconciled.values()))
    assert late.usage and late.usage.cost_minor == 4 and late.response is None
    assert broker.transport.calls == 1


def test_revocation_after_response_retains_measured_rejected_usage(broker: Fixture) -> None:
    broker.transport.before_response = lambda: setattr(broker.authority, "allowed", False)
    with pytest.raises(BrokerError, match="denied"):
        broker.execute()
    (r,) = broker.repository.reservations(broker.admission.id)
    c = broker.repository.completion(r.id)
    assert c and c.disposition == "rejected" and c.usage and c.usage.cost_minor == 4
    assert c.response is None and broker.transport.calls == 1


@pytest.mark.parametrize(
    "mutation",
    [
        {"model": "foreign"},
        {"input": ["foreign content"]},
        {"input": "synthetic query"},
        {"dimensions": True},
        {"dimensions": 3},
        {"input": ["x" * 501]},
        {"input": ["synthetic query", "synthetic query"]},
        {"encoding_format": "base64"},
        {"endpoint": "http://localhost"},
        {"api_key": "synthetic"},
    ],
)
def test_unapproved_payload_rejected_before_reservation(
    broker: Fixture, mutation: dict[str, object]
) -> None:
    value = {
        "model": broker.admission.engine_model_handle,
        "input": ["synthetic query"],
        **mutation,
    }
    with pytest.raises(BrokerError):
        broker.execute(canonical(value))
    assert not broker.repository.reservations(broker.admission.id)
    assert broker.transport.calls == broker.credentials.calls == 0


@pytest.mark.parametrize(
    "body", [b'{"model":"a","model":"b","input":[]}', b"[]", b'{"x":NaN}', b"\xff", b" " * 65537]
)
def test_invalid_json_and_size_reject_without_effect(broker: Fixture, body: bytes) -> None:
    with pytest.raises(BrokerError):
        broker.execute(body)
    assert broker.credentials.calls == broker.transport.calls == 0


@pytest.mark.parametrize(
    "problem",
    [
        "missing_usage",
        "wrong_dimension",
        "wrong_count",
        "wrong_index",
        "boolean_vector",
        "nonfinite",
        "extra_key",
        "wrong_model",
        "contradictory_usage",
        "oversize",
    ],
)
def test_malformed_response_is_unknown_not_zero_usage(broker: Fixture, problem: str) -> None:
    value = json.loads(provider_response(broker.admission))
    if problem == "missing_usage":
        del value["usage"]
    elif problem == "wrong_dimension":
        value["data"][0]["embedding"] = [1.0]
    elif problem == "wrong_count":
        value["data"] = []
    elif problem == "wrong_index":
        value["data"][0]["index"] = 1
    elif problem == "boolean_vector":
        value["data"][0]["embedding"] = [True, False]
    elif problem == "extra_key":
        value["secret"] = "untrusted"
    elif problem == "wrong_model":
        value["model"] = "foreign"
    elif problem == "contradictory_usage":
        value["usage"]["total_tokens"] = 5
    broker.transport.reply = canonical(value)
    if problem == "nonfinite":
        broker.transport.reply = broker.transport.reply.replace(b"0.25", b"NaN")
    if problem == "oversize":
        broker.transport.reply = b" " * 4194305
    with pytest.raises(BrokerError, match="unknown"):
        broker.execute()
    (r,) = broker.repository.reservations(broker.admission.id)
    c = broker.repository.completion(r.id)
    assert c and c.disposition == "unknown" and c.usage is None
    with pytest.raises(BrokerError, match="unknown"):
        broker.execute()
    assert broker.transport.calls == 1


def test_valid_usage_above_bound_is_retained_but_never_success(broker: Fixture) -> None:
    broker.transport.reply = provider_response(broker.admission, tokens=40)
    with pytest.raises(BrokerError, match="denied"):
        broker.execute()
    (r,) = broker.repository.reservations(broker.admission.id)
    c = broker.repository.completion(r.id)
    assert c and c.disposition == "rejected" and c.usage and c.usage.cost_minor == 40
    assert c.response is None


def test_exact_bytes_order_and_duplicate_text_are_not_normalized() -> None:
    a = material("document_embedding", (" a ", "a", "a"))
    parsed = codec.request(
        canonical({"model": a.engine_model_handle, "input": [" a ", "a", "a"]}), a
    )
    assert parsed.envelope.items == 3
    with pytest.raises(BrokerError):
        codec.request(canonical({"model": a.engine_model_handle, "input": ["a", " a ", "a"]}), a)
    with pytest.raises(BrokerError):
        codec.request(canonical({"model": a.engine_model_handle, "input": ["a"]}), a)


@pytest.mark.parametrize(
    "changed",
    [
        {"deadline_seconds": 31},
        {"dimensions": True},
        {"endpoint": "http://169.254.169.254/embeddings"},
        {"allowed_addresses": ("169.254.169.254",)},
        {"allowed_addresses": ("fe80::1",)},
        {"allowed_addresses": ("0.0.0.0",)},  # noqa: S104
        {"allowed_addresses": ("93.184.216.34", "10.0.0.1")},
    ],
)
def test_domain_does_not_allow_scope_or_destination_widening(changed: dict[str, object]) -> None:
    a = material()
    with pytest.raises(ValidationError):
        Admission.model_validate({**a.model_dump(), **changed})


def test_lease_expiry_wrong_engine_and_second_lease_fail_closed(broker: Fixture) -> None:
    with pytest.raises(BrokerError):
        broker.service.execute(broker.lease.credential, uuid4(), broker.body, uuid4())
    with pytest.raises(BrokerError):
        broker.service.issue_lease(broker.admission.id, broker.actor, uuid4())
    r = broker.repository
    assert isinstance(r, MemoryLedger)
    r.clock += timedelta(seconds=301)
    with pytest.raises(BrokerError):
        broker.execute()
    assert broker.transport.calls == broker.credentials.calls == 0


class SyntheticEngineIdentity:
    def __init__(self, identity: UUID) -> None:
        self.identity = identity

    async def require(self, request: Request) -> UUID:
        return self.identity


def test_internal_http_defaults_denied_and_has_no_other_routes(broker: Fixture) -> None:
    app = create_broker_app(broker.service)
    assert access_request(app, "POST", "/v1/embeddings", json.loads(broker.body))[0] == 503
    assert access_request(app, "GET", "/v1/models")[0] == 404
    assert access_request(app, "POST", "/v1/chat/completions", {})[0] == 404
    assert access_request(app, "GET", "/openapi.json")[0] == 404
    assert broker.transport.calls == 0


def test_authenticated_internal_http_exactly_one_effect_and_replay(broker: Fixture) -> None:
    app = create_broker_app(
        broker.service, SyntheticEngineIdentity(broker.admission.engine_instance)
    )
    headers = [
        (b"authorization", ("Bearer " + broker.lease.credential.get_secret_value()).encode())
    ]
    status, first = access_request(app, "POST", "/v1/embeddings", json.loads(broker.body), headers)
    assert (
        status == 200
        and isinstance(first, dict)
        and first["model"] == broker.admission.engine_model_handle
    )
    assert access_request(app, "POST", "/v1/embeddings", json.loads(broker.body), headers) == (
        200,
        first,
    )
    assert (
        access_request(app, "POST", "/v1/embeddings", json.loads(broker.body), headers * 2)[0]
        == 403
    )
    assert broker.transport.calls == broker.credentials.calls == 1


def test_document_completion_requires_every_admitted_batch_once() -> None:
    first = material("document_embedding")
    second = Envelope(
        digest=sha(canonical(["second batch"])), input_bytes=12, items=1, max_tokens=32
    )
    a = Admission.model_validate({**first.model_dump(), "envelopes": (*first.envelopes, second)})
    fixture = build(a)
    fixture.execute()
    with pytest.raises(BrokerError, match="unknown"):
        fixture.service.completed(a.context, subject=fixture.actor, trace_id=uuid4())
    fixture.execute(canonical({"model": a.engine_model_handle, "input": ["second batch"]}))
    assert len(fixture.service.completed(a.context, subject=fixture.actor, trace_id=uuid4())) == 2
    r = fixture.repository
    assert isinstance(r, MemoryLedger)
    first_reservation = next(iter(r.requests.values()))
    duplicate = first_reservation.model_copy(update={"id": uuid4(), "ordinal": 3})
    r.requests[duplicate.id] = duplicate
    original_completion = r.results[first_reservation.id]
    r.results[duplicate.id] = original_completion.model_copy(
        update={"reservation_id": duplicate.id}
    )
    with pytest.raises(BrokerError, match="unknown"):
        fixture.service.completed(a.context, subject=fixture.actor, trace_id=uuid4())


def test_distinct_batches_cannot_exceed_budget_and_unknown_stays_held() -> None:
    first = material("document_embedding")
    policy = first.policy.model_copy(update={"max_tokens": 32, "max_cost_minor": 32})
    second = Envelope(
        digest=sha(canonical(["second batch"])), input_bytes=12, items=1, max_tokens=32
    )
    a = Admission.model_validate(
        {**first.model_dump(), "policy": policy, "envelopes": (*first.envelopes, second)}
    )
    f = build(a)
    f.transport.fail = True
    with pytest.raises(BrokerError, match="unknown"):
        f.execute()
    with pytest.raises(BrokerError, match="budget_exhausted"):
        f.execute(canonical({"model": a.engine_model_handle, "input": ["second batch"]}))
    assert f.transport.calls == f.credentials.calls == 1


def test_measured_overrun_blocks_next_distinct_batch() -> None:
    first = material("document_embedding")
    second = Envelope(
        digest=sha(canonical(["second batch"])), input_bytes=12, items=1, max_tokens=32
    )
    a = Admission.model_validate({**first.model_dump(), "envelopes": (*first.envelopes, second)})
    f = build(a)
    f.transport.reply = provider_response(a, tokens=40)
    with pytest.raises(BrokerError, match="denied"):
        f.execute()
    with pytest.raises(BrokerError, match="budget_exhausted"):
        f.execute(canonical({"model": a.engine_model_handle, "input": ["second batch"]}))
    assert f.transport.calls == 1


@pytest.mark.parametrize("escaped", [False, True])
def test_provider_secret_echo_is_not_retained_or_returned(broker: Fixture, escaped: bool) -> None:
    value = json.loads(provider_response(broker.admission))
    value["id"] = "synthetic-provider-key"
    raw = canonical(value)
    if escaped:
        raw = raw.replace(b"synthetic-provider-key", b"\\u0073ynthetic-provider-key")
    broker.transport.reply = raw
    with pytest.raises(BrokerError, match="unknown") as error:
        broker.execute()
    assert "synthetic-provider-key" not in str(error.value)
    (row,) = broker.repository.reservations(broker.admission.id)
    result = broker.repository.completion(row.id)
    assert (
        result
        and result.disposition == "unknown"
        and result.usage is None
        and result.response is None
    )
    assert "synthetic-provider-key" not in result.model_dump_json()
    with pytest.raises(BrokerError, match="unknown"):
        broker.execute()
    assert broker.transport.calls == broker.credentials.calls == 1


@pytest.mark.parametrize("total_only", [False, True])
def test_official_embedding_usage_shapes_share_exact_accounting_and_cached_reply(
    broker: Fixture, total_only: bool
) -> None:
    value = json.loads(provider_response(broker.admission))
    if total_only:
        del value["usage"]["prompt_tokens"]
    broker.transport.reply = canonical(value)
    first = broker.execute()
    assert json.loads(first)["usage"] == {"prompt_tokens": 4, "total_tokens": 4}
    (reservation,) = broker.repository.reservations(broker.admission.id)
    completion = broker.repository.completion(reservation.id)
    assert completion and completion.disposition == "succeeded" and completion.usage
    assert completion.usage.input_tokens == completion.usage.total_tokens == 4
    assert completion.usage.cost_minor == 4
    assert broker.execute() == first
    assert broker.transport.calls == broker.credentials.calls == 1


@pytest.mark.parametrize(
    "usage",
    [
        {},
        {"prompt_tokens": 4},
        {"total_tokens": 0},
        {"total_tokens": -1},
        {"total_tokens": True},
        {"total_tokens": 1.5},
        {"total_tokens": "4"},
        {"total_tokens": 10**12 + 1},
        {"prompt_tokens": 0, "total_tokens": 0},
        {"prompt_tokens": True, "total_tokens": 1},
        {"prompt_tokens": 3, "total_tokens": 4},
        {"total_tokens": 4, "completion_tokens": 0},
    ],
)
def test_unsupported_or_nonpositive_usage_is_unknown_and_never_replayed(
    broker: Fixture, usage: dict[str, object]
) -> None:
    value = json.loads(provider_response(broker.admission))
    value["usage"] = usage
    broker.transport.reply = canonical(value)
    for _ in range(2):
        with pytest.raises(BrokerError, match="unknown"):
            broker.execute()
    (reservation,) = broker.repository.reservations(broker.admission.id)
    completion = broker.repository.completion(reservation.id)
    assert completion and completion.disposition == "unknown" and completion.usage is None
    assert broker.transport.calls == 1


def test_total_only_usage_does_not_relax_exact_vector_dimensions(broker: Fixture) -> None:
    value = json.loads(provider_response(broker.admission))
    value["usage"] = {"total_tokens": 4}
    value["data"][0]["embedding"] = [0.25]
    broker.transport.reply = canonical(value)
    with pytest.raises(BrokerError, match="unknown"):
        broker.execute()
    (reservation,) = broker.repository.reservations(broker.admission.id)
    completion = broker.repository.completion(reservation.id)
    assert completion and completion.disposition == "unknown" and completion.usage is None
    assert broker.transport.calls == 1


def test_total_only_over_budget_usage_is_retained_and_success_withheld(broker: Fixture) -> None:
    value = json.loads(provider_response(broker.admission, tokens=40))
    value["usage"] = {"total_tokens": 40}
    broker.transport.reply = canonical(value)
    with pytest.raises(BrokerError, match="denied"):
        broker.execute()
    (reservation,) = broker.repository.reservations(broker.admission.id)
    completion = broker.repository.completion(reservation.id)
    assert completion and completion.disposition == "rejected" and completion.usage
    assert completion.usage.input_tokens == completion.usage.total_tokens == 40
    assert completion.usage.cost_minor == 40 and completion.response is None
    assert broker.transport.calls == 1


def test_duplicate_total_only_usage_is_unknown_without_resend(broker: Fixture) -> None:
    value = json.loads(provider_response(broker.admission))
    value["usage"] = {"total_tokens": 4}
    broker.transport.reply = canonical(value).replace(
        b'"total_tokens":4', b'"total_tokens":4,"total_tokens":5'
    )
    for _ in range(2):
        with pytest.raises(BrokerError, match="unknown"):
            broker.execute()
    (reservation,) = broker.repository.reservations(broker.admission.id)
    completion = broker.repository.completion(reservation.id)
    assert completion and completion.disposition == "unknown" and completion.usage is None
    assert broker.transport.calls == 1
