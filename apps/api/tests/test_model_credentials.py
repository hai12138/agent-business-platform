"""Synthetic ports only. No database, sockets, secrets or services are configured."""

import socket
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from threading import Event, RLock
from typing import Literal
from unittest.mock import patch
from uuid import UUID, uuid4

import pytest
from pydantic import SecretStr, ValidationError

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.model_credentials.domain import (
    CommandReceipt,
    ConnectionTestRecord,
    CredentialBinding,
    CredentialError,
    ProvisionCredential,
    RequestConnectionTest,
    RevokeCredential,
    SyntheticProbe,
    SyntheticResult,
    TestStatus,
)
from agent_platform_api.model_credentials.service import ModelCredentialService
from agent_platform_api.model_credentials.store import MemoryCredentialStore
from agent_platform_api.model_governance.domain import MetadataRecord, ModelConfiguration

NOW = datetime(2026, 10, 8, tzinfo=UTC)
MATERIAL = "synthetic-only-not-a-real-key"


class Clock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now


class Repository:
    """Transaction fake includes separately observable committed state and unknown commit."""

    def __init__(self, actor: UUID) -> None:
        self.record = MetadataRecord(
            id=uuid4(),
            revision=1,
            selected_revision=1,
            configuration=ModelConfiguration(
                name="Synthetic model",
                provider="synthetic",
                model_id="synthetic-1",
                endpoint="https://synthetic.invalid/v1",
                type="Chat",
                location="cloud",
                environment="TEST",
            ),
            actor_id=actor,
            trace_id=uuid4(),
            reason="fixture",
            created_at=NOW,
            updated_at=NOW,
        )
        self.binding: CredentialBinding | None = None
        self.committed: CredentialBinding | None = None
        self.commands: dict[tuple[UUID, UUID], CommandReceipt] = {}
        self.tests: dict[UUID, ConnectionTestRecord] = {}
        self.depth = 0
        self.lock = RLock()
        self.fail_commit = False
        self.fail_save = False
        self.fail_command = False
        self.fail_claim_commit = False
        self.after_commit: Callable[[], None] = lambda: None
        self.persisted: list[object] = []

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with self.lock:
            outer = self.depth == 0
            snapshot = (self.record, self.binding, dict(self.commands), dict(self.tests))
            persisted_count = len(self.persisted)
            committed_this_exit = False
            self.depth += 1
            try:
                yield
                if outer:
                    self.committed = self.binding
                    committed_this_exit = True
                    if self.fail_commit:
                        self.fail_commit = False
                        raise RuntimeError("synthetic commit outcome unknown")
                    self.after_commit()
            except BaseException:
                if not committed_this_exit:
                    self.record, self.binding, self.commands, self.tests = snapshot
                    del self.persisted[persisted_count:]
                raise
            finally:
                self.depth -= 1

    def registry(self, registry_id: UUID) -> MetadataRecord:
        if registry_id != self.record.id:
            raise CredentialError("credential_not_found")
        return self.record

    def credential(self, registry_id: UUID) -> CredentialBinding | None:
        assert registry_id == self.record.id
        return self.binding

    def committed_binding(self, generation: UUID) -> CredentialBinding | None:
        return (
            self.committed if self.committed and self.committed.generation == generation else None
        )

    def command(self, actor_id: UUID, idempotency_key: UUID) -> CommandReceipt | None:
        return self.commands.get((actor_id, idempotency_key))

    def provision(
        self,
        binding: CredentialBinding,
        expected_revision: int,
        reason: str,
        trace: UUID,
        requested_by: UUID,
    ) -> MetadataRecord:
        assert self.depth > 0
        if self.fail_save:
            raise RuntimeError("synthetic persistence failure")
        assert self.record.revision == expected_revision
        config = self.record.configuration.model_copy(
            update={"credential_reference": binding.reference}
        )
        self.record = self.record.model_copy(
            update={
                "revision": expected_revision + 1,
                "selected_revision": expected_revision + 1,
                "configuration": config,
            }
        )
        self.binding = binding
        self.persisted.extend([binding, reason, trace, config, requested_by])
        return self.record

    def revoke(
        self,
        binding: CredentialBinding,
        expected_revision: int,
        reason: str,
        trace: UUID,
        requested_by: UUID,
    ) -> MetadataRecord:
        assert self.depth > 0
        if self.fail_save:
            raise RuntimeError("synthetic persistence failure")
        assert self.record.revision == expected_revision
        self.record = self.record.model_copy(
            update={
                "revision": expected_revision + 1,
                "selected_revision": expected_revision + 1,
            }
        )
        self.binding = binding
        self.persisted.extend([binding, reason, trace, self.record.configuration, requested_by])
        return self.record

    def save_command(self, receipt: CommandReceipt) -> None:
        assert (receipt.actor_id, receipt.idempotency_key) not in self.commands
        self.commands[receipt.actor_id, receipt.idempotency_key] = receipt
        self.persisted.append(receipt)
        if self.fail_command:
            raise RuntimeError("synthetic receipt failure")

    def test(self, test_id: UUID) -> ConnectionTestRecord | None:
        return self.tests.get(test_id)

    def save_test(
        self,
        record: ConnectionTestRecord,
        expected_status: TestStatus | None,
    ) -> bool:
        assert self.depth > 0
        previous = self.tests.get(record.result.id)
        if (previous.result.status if previous else None) != expected_status:
            return False
        if previous:
            assert record.result.attempt_count >= previous.result.attempt_count
        self.tests[record.result.id] = record
        self.persisted.append(record)
        if self.fail_claim_commit and record.result.status == "unknown":
            self.fail_commit = True
        return True


class Authority:
    def __init__(self) -> None:
        self.denied: set[tuple[str, str]] = set()
        self.denied_subjects: set[UUID] = set()
        self.calls: list[tuple[str, str]] = []

    def require(
        self,
        subject: Subject,
        resource: Literal["model_registry", "model_credential"],
        action: str,
        registry_id: UUID,
        owner_id: UUID | None,
        trace: UUID,
        *,
        initial_provision: bool = False,
    ) -> None:
        self.calls.append((resource, action))
        if subject.id in self.denied_subjects or (resource, action) in self.denied:
            raise AccessDeniedError()


class Transport:
    evidence_kind: Literal["synthetic_transport"] = "synthetic_transport"

    def __init__(self, repository: Repository) -> None:
        self.repository = repository
        self.calls = 0
        self.callback: Callable[[], None] = lambda: None
        self.passed = True

    def run(self, probe: SyntheticProbe, secret: SecretStr) -> SyntheticResult:
        assert self.repository.depth == 0
        assert secret.get_secret_value() == MATERIAL
        assert probe.content == "platform synthetic connection probe"
        assert not hasattr(probe, "endpoint")
        self.calls += 1
        self.callback()
        return SyntheticResult(self.passed)


class Fixture:
    def __init__(self, *, synthetic: bool = True) -> None:
        self.actor = Subject(uuid4(), SubjectKind.HUMAN)
        self.clock, self.authority = Clock(), Authority()
        self.repository = Repository(self.actor.id)
        self.store = MemoryCredentialStore(clock=self.clock)
        self.transport = Transport(self.repository)
        self.service = ModelCredentialService(
            self.repository,
            self.authority,
            self.store,
            self.transport if synthetic else None,
        )
        self.request = ProvisionCredential(
            expected_revision=1,
            secret=SecretStr(MATERIAL),
            reason="synthetic test setup",
            idempotency_key=uuid4(),
        )

    @property
    def registry_id(self) -> UUID:
        return self.repository.record.id

    def provision(self) -> CredentialBinding:
        result = self.service.provision(self.registry_id, self.request, self.actor, uuid4())
        assert result.status == "unavailable"
        assert self.service.state(self.registry_id, self.actor, uuid4()).status == "available"
        assert self.repository.binding
        return self.repository.binding

    def accept(self) -> UUID:
        assert self.repository.binding
        result = self.service.accept_test(
            self.registry_id,
            RequestConnectionTest(
                expected_revision=self.repository.record.revision,
                credential_generation=self.repository.binding.generation,
                idempotency_key=uuid4(),
            ),
            self.actor,
            uuid4(),
        )
        assert result.status == "accepted" and result.attempt_count == 0
        return result.id


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def denied(*args: object, **kwargs: object) -> None:
        pytest.fail("network must not be used by credential tests")

    monkeypatch.setattr(socket, "socket", denied)
    monkeypatch.setattr(socket, "getaddrinfo", denied)


def test_provision_stages_until_commit_and_get_never_dispatches() -> None:
    fixture = Fixture()
    with fixture.repository.transaction():
        state = fixture.service.provision(
            fixture.registry_id,
            fixture.request,
            fixture.actor,
            uuid4(),
        )
        assert state.status == "unavailable"
        assert (
            fixture.service.state(fixture.registry_id, fixture.actor, uuid4()).status
            == "unavailable"
        )
    assert fixture.service.state(fixture.registry_id, fixture.actor, uuid4()).status == "available"
    assert fixture.transport.calls == 0
    assert MATERIAL not in repr(fixture.repository.persisted)
    assert MATERIAL not in state.model_dump_json()
    assert MATERIAL not in repr(fixture.request)
    assert MATERIAL not in fixture.request.model_dump_json()
    assert MATERIAL not in repr(fixture.store)


@pytest.mark.parametrize("unknown", [False, True])
def test_failed_or_unknown_commit_never_resolves_secret(unknown: bool) -> None:
    fixture = Fixture()
    fixture.repository.fail_commit = unknown
    fixture.repository.fail_save = not unknown
    with pytest.raises(RuntimeError):
        fixture.service.provision(fixture.registry_id, fixture.request, fixture.actor, uuid4())
    state = fixture.service.state(fixture.registry_id, fixture.actor, uuid4())
    assert state.status in ("missing", "unavailable")
    assert fixture.transport.calls == 0


def test_expiry_and_restart_require_new_material() -> None:
    fixture = Fixture()
    fixture.provision()
    restarted = ModelCredentialService(
        fixture.repository,
        fixture.authority,
        MemoryCredentialStore(clock=fixture.clock),
        fixture.transport,
    )
    assert restarted.state(fixture.registry_id, fixture.actor, uuid4()).status == "unavailable"
    with pytest.raises(CredentialError, match="credential_reentry_required"):
        restarted.provision(fixture.registry_id, fixture.request, fixture.actor, uuid4())
    fixture.clock.now += timedelta(minutes=30)
    assert fixture.service.state(fixture.registry_id, fixture.actor, uuid4()).status == "expired"


def test_idempotency_does_not_store_secret_fingerprint_and_checks_current_grants() -> None:
    fixture = Fixture()
    binding = fixture.provision()
    assert (
        fixture.service.provision(
            fixture.registry_id,
            fixture.request,
            fixture.actor,
            uuid4(),
        ).generation
        == binding.generation
    )
    changed = fixture.request.model_copy(update={"secret": SecretStr("different-synthetic-key")})
    with pytest.raises(CredentialError, match="credential_idempotency_conflict"):
        fixture.service.provision(fixture.registry_id, changed, fixture.actor, uuid4())
    fixture.authority.denied.add(("model_credential", "provision"))
    with pytest.raises(AccessDeniedError):
        fixture.service.provision(fixture.registry_id, fixture.request, fixture.actor, uuid4())
    assert "fingerprint" not in repr(fixture.repository.persisted)
    assert fixture.repository.record.revision == 2


def test_service_subject_denied() -> None:
    fixture = Fixture()
    fixture.provision()
    with pytest.raises(CredentialError, match="credential_denied"):
        fixture.service.state(
            fixture.registry_id, Subject(uuid4(), SubjectKind.SERVICE), uuid4()
        )


def test_authorized_non_custodian_human_reads_state() -> None:
    fixture = Fixture()
    binding = fixture.provision()
    other = Subject(uuid4(), SubjectKind.HUMAN)
    state = fixture.service.state(fixture.registry_id, other, uuid4())
    assert state.status == "available" and state.owner_id == binding.owner_id


def test_authorized_non_custodian_uses_resolves_and_replaces_keeping_custodian() -> None:
    """A9: the custodian is a storage fact; authorized Humans act on role grants."""
    fixture = Fixture()
    first = fixture.provision()
    other = Subject(uuid4(), SubjectKind.HUMAN)
    record = fixture.repository.record
    binding = fixture.service.use_binding(
        fixture.registry_id, record.revision, first.generation, other, uuid4()
    )
    assert binding.owner_id == first.owner_id == fixture.actor.id
    secret = fixture.service.resolve_for_use(
        fixture.registry_id, record.revision, first.generation, other, uuid4()
    )
    assert secret.get_secret_value() == MATERIAL
    replacement = ProvisionCredential(
        expected_revision=record.revision,
        secret=SecretStr("replacement-synthetic-key"),
        reason="shared replacement",
        idempotency_key=uuid4(),
    )
    result = fixture.service.provision(fixture.registry_id, replacement, other, uuid4())
    assert result.status == "unavailable"
    assert fixture.repository.binding is not None
    assert fixture.repository.binding.owner_id == fixture.actor.id
    assert fixture.repository.binding.generation != first.generation
    # Durable command receipts stay custodian-keyed; the replacer is never stamped owner.
    assert fixture.repository.commands
    assert all(
        receipt.actor_id == fixture.actor.id
        for receipt in fixture.repository.commands.values()
    )
    replay = fixture.service.provision(fixture.registry_id, replacement, other, uuid4())
    assert replay.generation == fixture.repository.binding.generation


def test_authorized_non_custodian_requests_runs_and_reads_connection_test() -> None:
    fixture = Fixture()
    binding = fixture.provision()
    requester, observer = Subject(uuid4(), SubjectKind.HUMAN), Subject(uuid4(), SubjectKind.HUMAN)
    request = RequestConnectionTest(
        expected_revision=fixture.repository.record.revision,
        credential_generation=binding.generation,
        idempotency_key=uuid4(),
    )
    accepted = fixture.service.accept_test(fixture.registry_id, request, requester, uuid4())
    retained = fixture.repository.tests[accepted.id]
    assert retained.requested_by == requester.id
    assert retained.owner_id == binding.owner_id
    # Any currently authorized Human may read the non-secret test status.
    assert (
        fixture.service.get_test(fixture.registry_id, accepted.id, requester, uuid4())
        == accepted
    )
    assert fixture.service.get_test(fixture.registry_id, accepted.id, observer, uuid4()) == accepted
    # The worker authorizes the recorded requester, not the custodian.
    completed = fixture.service.run_once(accepted.id, uuid4())
    assert completed.status == "passed" and fixture.transport.calls == 1


def test_authorized_non_custodian_revokes_keeping_custodian() -> None:
    fixture = Fixture()
    binding = fixture.provision()
    other = Subject(uuid4(), SubjectKind.HUMAN)
    request = RevokeCredential(
        expected_revision=fixture.repository.record.revision,
        generation=binding.generation,
        reason="shared revoke",
        idempotency_key=uuid4(),
    )
    result = fixture.service.revoke(fixture.registry_id, request, other, uuid4())
    assert result.status == "revoked"
    assert fixture.repository.binding is not None
    assert fixture.repository.binding.owner_id == fixture.actor.id
    assert fixture.repository.binding.revoked
    assert all(
        receipt.actor_id == fixture.actor.id
        for receipt in fixture.repository.commands.values()
    )


def test_disabled_custodian_does_not_block_authorized_humans() -> None:
    fixture = Fixture()
    binding = fixture.provision()
    other = Subject(uuid4(), SubjectKind.HUMAN)
    fixture.authority.denied_subjects.add(fixture.actor.id)
    state = fixture.service.state(fixture.registry_id, other, uuid4())
    assert state.status == "available"
    request = RequestConnectionTest(
        expected_revision=fixture.repository.record.revision,
        credential_generation=binding.generation,
        idempotency_key=uuid4(),
    )
    accepted = fixture.service.accept_test(fixture.registry_id, request, other, uuid4())
    assert fixture.repository.tests[accepted.id].requested_by == other.id
    assert fixture.service.run_once(accepted.id, uuid4()).status == "passed"


def test_unauthorized_human_denied() -> None:
    fixture = Fixture()
    fixture.provision()
    other = Subject(uuid4(), SubjectKind.HUMAN)
    fixture.authority.denied_subjects.add(other.id)
    with pytest.raises(AccessDeniedError):
        fixture.service.state(fixture.registry_id, other, uuid4())


def test_prod_and_stale_revision_are_denied() -> None:
    fixture = Fixture()
    fixture.repository.record = fixture.repository.record.model_copy(
        update={
            "configuration": fixture.repository.record.configuration.model_copy(
                update={"environment": "PROD"}
            ),
        }
    )
    with pytest.raises(CredentialError, match="credential_test_only"):
        fixture.service.provision(fixture.registry_id, fixture.request, fixture.actor, uuid4())
    fixture = Fixture()
    with pytest.raises(CredentialError, match="credential_revision_conflict"):
        fixture.service.provision(
            fixture.registry_id,
            fixture.request.model_copy(
                update={
                    "expected_revision": 2,
                }
            ),
            fixture.actor,
            uuid4(),
        )


def test_unconfigured_test_does_not_resolve_or_dispatch() -> None:
    fixture = Fixture(synthetic=False)
    fixture.provision()
    with patch.object(fixture.store, "resolve", side_effect=AssertionError("must not resolve")):
        with pytest.raises(CredentialError, match="connection_test_unconfigured"):
            fixture.accept()
    assert fixture.transport.calls == 0


def test_replacement_and_source_change_invalidate_old_binding() -> None:
    fixture = Fixture()
    old = fixture.provision()
    request = fixture.request.model_copy(
        update={"expected_revision": 2, "idempotency_key": uuid4()}
    )
    state = fixture.service.provision(fixture.registry_id, request, fixture.actor, uuid4())
    assert state.generation != old.generation
    fixture.service.state(fixture.registry_id, fixture.actor, uuid4())
    assert not fixture.store.available(old)
    fixture.repository.record = fixture.repository.record.model_copy(update={"revision": 4})
    assert (
        fixture.service.state(fixture.registry_id, fixture.actor, uuid4()).status == "unavailable"
    )


def _drift_registry_reference(fixture: Fixture, drift: str) -> ModelConfiguration:
    record = fixture.repository.record
    assert isinstance(record.configuration, ModelConfiguration)
    config = record.configuration.model_copy(
        update={
            "credential_reference": (
                None if drift == "cleared" else f"credential://test-memory/{uuid4()}/{uuid4()}"
            )
        }
    )
    fixture.repository.record = record.model_copy(
        update={
            "revision": record.revision + 1,
            "selected_revision": record.revision + 1,
            "configuration": config,
        }
    )
    return config


@pytest.mark.parametrize("drift", ["cleared", "replaced"])
@pytest.mark.parametrize("disabled", [False, True])
def test_owner_revoke_after_reference_drift_preserves_current_configuration(
    drift: str, disabled: bool
) -> None:
    fixture = Fixture()
    binding = fixture.provision()
    test_id = fixture.accept()
    config = _drift_registry_reference(fixture, drift)
    fixture.repository.record = fixture.repository.record.model_copy(update={"disabled": disabled})
    assert (
        fixture.service.state(fixture.registry_id, fixture.actor, uuid4()).status == "unavailable"
    )
    request = RevokeCredential(
        expected_revision=3,
        generation=binding.generation,
        reason="revoke retained synthetic generation",
        idempotency_key=uuid4(),
    )

    result = fixture.service.revoke(fixture.registry_id, request, fixture.actor, uuid4())

    assert result.status == "revoked" and result.registry_revision == 4
    assert result.owner_id == binding.owner_id and result.generation == binding.generation
    assert fixture.repository.record.configuration == config
    assert fixture.repository.record.disabled is disabled
    assert fixture.repository.binding == replace(binding, registry_revision=4, revoked=True)
    assert not fixture.store.available(binding)
    receipt = fixture.repository.command(fixture.actor.id, request.idempotency_key)
    assert receipt is not None and receipt.operation == "revoke"
    assert receipt.generation == binding.generation and receipt.registry_revision == 4
    persisted = list(fixture.repository.persisted)
    assert fixture.service.revoke(fixture.registry_id, request, fixture.actor, uuid4()) == result
    assert fixture.repository.persisted == persisted
    fixture.authority.denied.add(("model_credential", "revoke"))
    with pytest.raises(AccessDeniedError):
        fixture.service.revoke(fixture.registry_id, request, fixture.actor, uuid4())
    assert fixture.repository.record.configuration == config
    assert fixture.repository.record.disabled is disabled
    assert fixture.repository.persisted == persisted
    with patch.object(fixture.store, "resolve", side_effect=AssertionError("must not resolve")):
        blocked = fixture.service.run_once(test_id, uuid4())
    assert blocked.status == "blocked" and blocked.attempt_count == 0
    assert fixture.transport.calls == 0


@pytest.mark.parametrize("drift", ["cleared", "replaced"])
def test_disabled_registry_cannot_provision_after_reference_drift(drift: str) -> None:
    fixture = Fixture()
    binding = fixture.provision()
    _drift_registry_reference(fixture, drift)
    fixture.repository.record = fixture.repository.record.model_copy(update={"disabled": True})
    record = fixture.repository.record
    commands = dict(fixture.repository.commands)
    persisted = list(fixture.repository.persisted)
    request = fixture.request.model_copy(
        update={"expected_revision": 3, "idempotency_key": uuid4()}
    )
    with patch.object(fixture.store, "stage", side_effect=AssertionError("must not stage")):
        with pytest.raises(CredentialError, match="credential_unavailable"):
            fixture.service.provision(fixture.registry_id, request, fixture.actor, uuid4())
    assert fixture.repository.record == record
    assert fixture.repository.record.disabled is True
    assert fixture.repository.binding == binding
    assert fixture.repository.commands == commands
    assert fixture.repository.persisted == persisted
    assert (
        fixture.service.state(fixture.registry_id, fixture.actor, uuid4()).status == "unavailable"
    )
    assert fixture.transport.calls == 0


@pytest.mark.parametrize("drift", ["cleared", "replaced"])
def test_owner_provision_after_reference_drift_replaces_generation_without_old_use(
    drift: str,
) -> None:
    fixture = Fixture()
    old = fixture.provision()
    test_id = fixture.accept()
    config = _drift_registry_reference(fixture, drift)
    with patch.object(fixture.store, "resolve", side_effect=AssertionError("must not resolve")):
        with pytest.raises(CredentialError, match="credential_unavailable"):
            fixture.accept()
    assert len(fixture.repository.tests) == 1
    request = fixture.request.model_copy(
        update={"expected_revision": 3, "idempotency_key": uuid4()}
    )

    result = fixture.service.provision(fixture.registry_id, request, fixture.actor, uuid4())

    assert result.status == "unavailable" and result.registry_revision == 4
    assert result.owner_id == old.owner_id and result.generation != old.generation
    current = fixture.repository.binding
    assert current is not None and current.generation == result.generation
    assert fixture.repository.record.configuration == config.model_copy(
        update={"credential_reference": current.reference}
    )
    assert fixture.service.state(fixture.registry_id, fixture.actor, uuid4()).status == "available"
    assert not fixture.store.available(old)
    with patch.object(fixture.store, "resolve", side_effect=AssertionError("must not resolve")):
        with pytest.raises(CredentialError, match="credential_generation_conflict"):
            fixture.service.accept_test(
                fixture.registry_id,
                RequestConnectionTest(
                    expected_revision=4,
                    credential_generation=old.generation,
                    idempotency_key=uuid4(),
                ),
                fixture.actor,
                uuid4(),
            )
        blocked = fixture.service.run_once(test_id, uuid4())
    assert blocked.status == "blocked" and blocked.attempt_count == 0
    assert fixture.transport.calls == 0
    persisted = list(fixture.repository.persisted)
    assert (
        fixture.service.provision(fixture.registry_id, request, fixture.actor, uuid4()).generation
        == current.generation
    )
    assert fixture.repository.persisted == persisted
    fixture.authority.denied.add(("model_credential", "provision"))
    with pytest.raises(AccessDeniedError):
        fixture.service.provision(fixture.registry_id, request, fixture.actor, uuid4())
    assert fixture.repository.persisted == persisted


@pytest.mark.parametrize("drift", ["cleared", "replaced"])
@pytest.mark.parametrize("operation", ["provision", "revoke"])
@pytest.mark.parametrize("denial", ["unauthorized", "service", "stale_revision", "current_grant"])
def test_reference_drift_does_not_bypass_mutation_guards(
    drift: str, operation: str, denial: str
) -> None:
    fixture = Fixture()
    binding = fixture.provision()
    _drift_registry_reference(fixture, drift)
    subject = fixture.actor
    revision = 3
    error: type[Exception] = CredentialError
    code: str | None = "credential_denied"
    if denial == "unauthorized":
        subject = Subject(uuid4(), SubjectKind.HUMAN)
        fixture.authority.denied_subjects.add(subject.id)
        error, code = AccessDeniedError, None
    elif denial == "service":
        subject = Subject(fixture.actor.id, SubjectKind.SERVICE)
    elif denial == "stale_revision":
        revision = 2
        code = "credential_revision_conflict"
    else:
        fixture.authority.denied.add(("model_credential", operation))
        error, code = AccessDeniedError, None
    record = fixture.repository.record
    commands = dict(fixture.repository.commands)
    persisted = list(fixture.repository.persisted)
    with pytest.raises(error, match=code):
        if operation == "provision":
            fixture.service.provision(
                fixture.registry_id,
                fixture.request.model_copy(
                    update={"expected_revision": revision, "idempotency_key": uuid4()}
                ),
                subject,
                uuid4(),
            )
        else:
            fixture.service.revoke(
                fixture.registry_id,
                RevokeCredential(
                    expected_revision=revision,
                    generation=binding.generation,
                    reason="synthetic recovery denied",
                    idempotency_key=uuid4(),
                ),
                subject,
                uuid4(),
            )
    assert fixture.repository.record == record
    assert fixture.repository.binding == binding
    assert fixture.repository.commands == commands
    assert fixture.repository.persisted == persisted
    assert fixture.transport.calls == 0


@pytest.mark.parametrize("drift", ["cleared", "replaced"])
def test_reference_drift_does_not_allow_revoking_another_generation(drift: str) -> None:
    fixture = Fixture()
    binding = fixture.provision()
    _drift_registry_reference(fixture, drift)
    record = fixture.repository.record
    persisted = list(fixture.repository.persisted)
    with pytest.raises(CredentialError, match="credential_generation_conflict"):
        fixture.service.revoke(
            fixture.registry_id,
            RevokeCredential(
                expected_revision=3,
                generation=uuid4(),
                reason="synthetic wrong generation",
                idempotency_key=uuid4(),
            ),
            fixture.actor,
            uuid4(),
        )
    assert fixture.repository.record == record
    assert fixture.repository.binding == binding
    assert fixture.repository.persisted == persisted
    assert fixture.transport.calls == 0


def test_store_capacity_expiry_and_exact_association() -> None:
    fixture = Fixture()
    binding = fixture.provision()
    assert not fixture.store.available(replace(binding, registry_id=uuid4()))
    assert not fixture.store.available(replace(binding, owner_id=uuid4()))
    assert not fixture.store.available(replace(binding, endpoint="https://other.invalid"))
    for _ in range(9):
        another = replace(binding, registry_id=uuid4(), generation=uuid4())
        fixture.store.stage(another, fixture.request, fixture.actor.id)
    with pytest.raises(CredentialError, match="credential_capacity_exceeded"):
        fixture.store.stage(replace(binding, generation=uuid4()), fixture.request, fixture.actor.id)
    fixture.clock.now += timedelta(minutes=30)
    renewed = replace(
        binding,
        generation=uuid4(),
        created_at=fixture.clock(),
        expires_at=fixture.clock() + timedelta(minutes=30),
    )
    fixture.store.stage(renewed, fixture.request, fixture.actor.id)
    assert not fixture.store.available(binding)


def test_revoke_retains_receipt_and_prevents_dispatch() -> None:
    fixture = Fixture()
    binding = fixture.provision()
    test_id = fixture.accept()
    request = RevokeCredential(
        expected_revision=2,
        generation=binding.generation,
        reason="stop synthetic test",
        idempotency_key=uuid4(),
    )
    result = fixture.service.revoke(fixture.registry_id, request, fixture.actor, uuid4())
    assert result.status == "revoked" and result.registry_revision == 3
    assert fixture.service.revoke(fixture.registry_id, request, fixture.actor, uuid4()) == result
    assert fixture.service.run_once(test_id, uuid4()).status == "blocked"
    assert fixture.transport.calls == 0


def test_accepted_test_is_idempotent_and_read_does_not_execute() -> None:
    fixture = Fixture()
    binding = fixture.provision()
    request = RequestConnectionTest(
        expected_revision=2, credential_generation=binding.generation, idempotency_key=uuid4()
    )
    first = fixture.service.accept_test(fixture.registry_id, request, fixture.actor, uuid4())
    assert (
        fixture.service.accept_test(fixture.registry_id, request, fixture.actor, uuid4()) == first
    )
    assert fixture.service.get_test(fixture.registry_id, first.id, fixture.actor, uuid4()) == first
    assert fixture.transport.calls == 0
    fixture.authority.denied.add(("model_registry", "test_connection"))
    with pytest.raises(AccessDeniedError):
        fixture.service.get_test(fixture.registry_id, first.id, fixture.actor, uuid4())


def test_worker_success_is_exact_synthetic_observation_only() -> None:
    fixture = Fixture()
    fixture.provision()
    test_id = fixture.accept()
    result = fixture.service.run_once(test_id, uuid4())
    assert result.status == "passed" and result.evidence_kind == "synthetic_transport"
    assert result.attempt_count == 1
    assert fixture.service.run_once(test_id, uuid4()) == result
    assert fixture.transport.calls == 1
    assert fixture.repository.record.runtime_eligible is False
    assert fixture.repository.record.effective is False


def test_unknown_transport_outcome_is_redacted_and_never_retried() -> None:
    fixture = Fixture()
    fixture.provision()
    test_id = fixture.accept()

    def fail() -> None:
        raise RuntimeError(MATERIAL)

    fixture.transport.callback = fail
    result = fixture.service.run_once(test_id, uuid4())
    assert result.status == "unknown" and result.attempt_count == 1
    assert result.evidence_kind is None and MATERIAL not in result.model_dump_json()
    assert fixture.service.run_once(test_id, uuid4()) == result
    assert fixture.transport.calls == 1


def test_revocation_during_call_rejects_late_output() -> None:
    fixture = Fixture()
    fixture.provision()
    test_id = fixture.accept()
    fixture.transport.callback = lambda: fixture.authority.denied.add(("model_credential", "use"))
    result = fixture.service.run_once(test_id, uuid4())
    assert result.status == "blocked" and result.attempt_count == 1
    assert result.evidence_kind is None


def test_concurrent_workers_only_dispatch_once() -> None:
    fixture = Fixture()
    fixture.provision()
    test_id = fixture.accept()
    entered, release = Event(), Event()

    def block() -> None:
        entered.set()
        assert release.wait(3)

    fixture.transport.callback = block
    with ThreadPoolExecutor(max_workers=2) as workers:
        first = workers.submit(fixture.service.run_once, test_id, uuid4())
        assert entered.wait(3)
        second = workers.submit(fixture.service.run_once, test_id, uuid4()).result(timeout=3)
        assert second.status == "unknown"
        release.set()
        assert first.result(timeout=3).status == "passed"
    assert fixture.transport.calls == 1


def test_worker_rejects_ambient_transaction_before_claim_or_resolution() -> None:
    fixture = Fixture()
    fixture.provision()
    test_id = fixture.accept()
    # Setting the context sentinel requires no database connection or operation.
    with patch("agent_platform_api.persistence.connection._active") as active:
        active.get.return_value = object()
        with pytest.raises(RuntimeError, match="standalone transaction"):
            fixture.service.run_once(test_id, uuid4())
    assert fixture.repository.tests[test_id].result.status == "accepted"
    assert fixture.transport.calls == 0


@pytest.mark.parametrize("secret", ["", "line\nbreak", "a b", "é", "\ud800", "x" * 4097])
def test_invalid_secrets_are_bounded_and_errors_hide_input(secret: str) -> None:
    with pytest.raises(ValidationError) as failure:
        ProvisionCredential(
            expected_revision=1, secret=SecretStr(secret), reason="fixture", idempotency_key=uuid4()
        )
    assert "input_value" not in str(failure.value)


def test_secret_cannot_be_copied_into_reason() -> None:
    with pytest.raises(ValidationError):
        ProvisionCredential(
            expected_revision=1,
            secret=SecretStr(MATERIAL),
            reason=MATERIAL,
            idempotency_key=uuid4(),
        )


def test_owned_old_secret_cannot_be_journaled_as_reason() -> None:
    fixture = Fixture()
    binding = fixture.provision()
    revoke = RevokeCredential(
        expected_revision=2,
        generation=binding.generation,
        reason=MATERIAL,
        idempotency_key=uuid4(),
    )
    with pytest.raises(CredentialError, match="credential_invalid_secret"):
        fixture.service.revoke(fixture.registry_id, revoke, fixture.actor, uuid4())
    replace_request = ProvisionCredential(
        expected_revision=2,
        secret=SecretStr("another-synthetic-key"),
        reason=MATERIAL,
        idempotency_key=uuid4(),
    )
    with pytest.raises(CredentialError, match="credential_invalid_secret"):
        fixture.service.provision(fixture.registry_id, replace_request, fixture.actor, uuid4())
    assert fixture.repository.record.revision == 2
    assert MATERIAL not in repr(fixture.repository.persisted)


def test_revoke_replay_cannot_report_replacement_generation_as_revoked() -> None:
    fixture = Fixture()
    binding = fixture.provision()
    revoke = RevokeCredential(
        expected_revision=2,
        generation=binding.generation,
        reason="revoke fixture",
        idempotency_key=uuid4(),
    )
    fixture.service.revoke(fixture.registry_id, revoke, fixture.actor, uuid4())
    new_request = fixture.request.model_copy(
        update={"expected_revision": 3, "idempotency_key": uuid4()}
    )
    fixture.service.provision(fixture.registry_id, new_request, fixture.actor, uuid4())
    with pytest.raises(CredentialError, match="credential_generation_conflict"):
        fixture.service.revoke(fixture.registry_id, revoke, fixture.actor, uuid4())


def test_receipt_failure_rolls_back_registry_binding_and_secret() -> None:
    fixture = Fixture()
    fixture.repository.fail_command = True
    with pytest.raises(RuntimeError, match="synthetic receipt failure"):
        fixture.service.provision(fixture.registry_id, fixture.request, fixture.actor, uuid4())
    assert fixture.repository.record.revision == 1
    assert fixture.repository.binding is None
    assert fixture.repository.commands == {}
    assert fixture.repository.persisted == []


def test_unknown_claim_commit_blocks_transport_and_cannot_retry() -> None:
    fixture = Fixture()
    fixture.provision()
    test_id = fixture.accept()
    fixture.repository.fail_claim_commit = True
    with patch.object(fixture.store, "resolve", side_effect=AssertionError("must not resolve")):
        with pytest.raises(RuntimeError, match="synthetic commit outcome unknown"):
            fixture.service.run_once(test_id, uuid4())
    result = fixture.service.run_once(test_id, uuid4())
    assert result.status == "unknown" and result.attempt_count == 1
    assert fixture.transport.calls == 0


@pytest.mark.parametrize("change", ["revoke", "expire"])
def test_denial_after_attempt_fence_preserves_slot_without_dispatch(change: str) -> None:
    fixture = Fixture()
    fixture.provision()
    test_id = fixture.accept()

    def change_after_claim_commits() -> None:
        current = fixture.repository.tests[test_id].result
        if current.status == "unknown" and current.completed_at is None:
            if change == "revoke":
                fixture.authority.denied.add(("model_credential", "use"))
            else:
                fixture.clock.now += timedelta(minutes=30)

    fixture.repository.after_commit = change_after_claim_commits
    with patch.object(fixture.store, "resolve", side_effect=AssertionError("must not resolve")):
        result = fixture.service.run_once(test_id, uuid4())
    assert result.status == "blocked"
    assert result.attempt_count == 1
    assert result.evidence_kind is None
    assert result.completed_at is not None
    assert fixture.transport.calls == 0


def test_expired_secret_or_unknown_secret_in_reason_never_reaches_repository() -> None:
    fixture = Fixture()
    binding = fixture.provision()
    fixture.clock.now += timedelta(minutes=30)
    request = RevokeCredential(
        expected_revision=2,
        generation=binding.generation,
        reason=MATERIAL,
        idempotency_key=uuid4(),
    )
    result = fixture.service.revoke(fixture.registry_id, request, fixture.actor, uuid4())
    assert result.status == "revoked"
    unknown_material = "synthetic-old-value-not-held-by-this-process"
    provision = ProvisionCredential(
        expected_revision=3,
        secret=SecretStr("new-synthetic-value"),
        reason=unknown_material,
        idempotency_key=uuid4(),
    )
    fixture.service.provision(fixture.registry_id, provision, fixture.actor, uuid4())
    assert MATERIAL not in repr(fixture.repository.persisted)
    assert unknown_material not in repr(fixture.repository.persisted)
    assert "TEST credential revoked" in repr(fixture.repository.persisted)
    assert "TEST credential provisioned" in repr(fixture.repository.persisted)


def test_replayed_reason_is_not_part_of_durable_identity_or_stored_text() -> None:
    fixture = Fixture()
    binding = fixture.provision()
    reason = "synthetic reason text must not persist"
    replay = fixture.request.model_copy(update={"reason": reason})
    assert (
        fixture.service.provision(
            fixture.registry_id,
            replay,
            fixture.actor,
            uuid4(),
        ).generation
        == binding.generation
    )
    assert reason not in repr(fixture.repository.persisted)
    assert fixture.request.reason not in repr(fixture.repository.persisted)


@pytest.mark.parametrize("capacity", [0, 11, True, 1.5])
def test_invalid_capacity_is_rejected(capacity: int) -> None:
    with pytest.raises(CredentialError, match="credential_store_configuration"):
        MemoryCredentialStore(capacity=capacity)
