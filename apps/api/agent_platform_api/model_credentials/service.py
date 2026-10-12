from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import datetime
from types import MappingProxyType
from typing import TYPE_CHECKING, Literal
from uuid import UUID, uuid4

from pydantic import JsonValue, SecretStr

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.events.context import event_context
from agent_platform_api.model_governance.domain import MetadataRecord, ModelConfiguration
from agent_platform_api.persistence.connection import require_standalone_dispatch
from agent_platform_api.provider_execution.domain import (
    CONNECTION_PROBE,
    ExecutionError,
    ProviderResultRejected,
)

if TYPE_CHECKING:
    from agent_platform_api.provider_execution.service import ProviderExecutionService

from .domain import (
    PROVISION_REASON,
    REVOKE_REASON,
    CommandReceipt,
    ConnectionTest,
    ConnectionTestRecord,
    CredentialBinding,
    CredentialError,
    CredentialRevealStatus,
    CredentialState,
    CredentialStatus,
    ProvisionCredential,
    RequestConnectionTest,
    RevealCredential,
    RevealedCredential,
    RevokeCredential,
    SyntheticProbe,
    SyntheticResult,
    TestCode,
)
from .ports import (
    CredentialAuthority,
    CredentialRepository,
    CredentialStore,
    SyntheticConnectionTransport,
)


class ModelCredentialService:
    """TEST write-only credentials and separately admitted, at-most-once connection probes."""

    def __init__(
        self,
        repository: CredentialRepository,
        authority: CredentialAuthority,
        store: CredentialStore,
        transport: SyntheticConnectionTransport | None = None,
        *,
        reveal_enabled: bool = False,
    ) -> None:
        if type(reveal_enabled) is not bool:
            raise CredentialError("credential_store_configuration")
        if transport is not None and transport.evidence_kind != "synthetic_transport":
            raise CredentialError("connection_test_unconfigured")
        self.repository, self.authority, self.store = repository, authority, store
        self._transport = transport
        self._reveal_enabled = reveal_enabled
        self._provider: ProviderExecutionService | None = None
        self._provider_admissions: Mapping[UUID, UUID] = MappingProxyType({})
        self._provider_eligibility: Callable[[UUID, UUID], bool] | None = None

    def configure_provider(
        self,
        provider: "ProviderExecutionService",
        admissions: Mapping[UUID, UUID],
        *,
        eligibility: Callable[[UUID, UUID], bool] | None = None,
    ) -> None:
        """Trusted same-process composition only; no HTTP or automatic admission selection."""
        if (
            self._transport is not None
            or provider.credentials is not self
            or provider.transport is None
            or len(admissions) > 100
            or not set(admissions.values()).issubset(provider.admitted_ids)
        ):
            raise CredentialError("credential_store_configuration")
        self._provider_eligibility = eligibility
        self._provider, self._provider_admissions = provider, MappingProxyType(dict(admissions))

    def _provider_selection(self, binding: CredentialBinding | None) -> UUID | None:
        provider = self._provider
        if provider is None or binding is None:
            return None
        identifier = self._provider_admissions.get(binding.registry_id)
        if identifier is None or identifier not in provider.admitted_ids:
            return None
        if self._provider_eligibility is not None and not self._provider_eligibility(
            binding.registry_id, identifier
        ):
            return None
        admission = provider.repository.admission(identifier)
        if (
            admission is None
            or admission.owner_id != binding.owner_id
            or admission.registry_id != binding.registry_id
            or admission.registry_revision != binding.registry_revision
            or admission.credential_generation != binding.generation
            or admission.business_id is not None
            or admission.expires_at <= self.store.clock()
            or provider.repository.revoked(identifier)
        ):
            return None
        return identifier

    def _require(
        self,
        subject: Subject,
        registry_id: UUID,
        owner_id: UUID | None,
        trace: UUID,
        *,
        operation: Literal["read", "provision", "revoke", "test", "use"],
    ) -> None:
        if subject.kind != SubjectKind.HUMAN or owner_id not in (None, subject.id):
            raise CredentialError("credential_denied")
        self.authority.require(subject, "model_registry", "read", registry_id, owner_id, trace)
        self.authority.require(subject, "model_credential", "read", registry_id, owner_id, trace)
        if operation in ("provision", "revoke"):
            self.authority.require(
                subject, "model_registry", "update", registry_id, owner_id, trace
            )
            self.authority.require(
                subject, "model_credential", operation, registry_id, owner_id, trace
            )
        if operation in ("provision", "test", "use"):
            self.authority.require(
                subject,
                "model_credential",
                "use",
                registry_id,
                owner_id,
                trace,
                initial_provision=operation == "provision" and owner_id is None,
            )
        if operation == "test":
            self.authority.require(
                subject, "model_registry", "test_connection", registry_id, owner_id, trace
            )

    def _current(self, registry_id: UUID) -> tuple[MetadataRecord, CredentialBinding | None]:
        record = self.repository.registry(registry_id)
        if not isinstance(record.configuration, ModelConfiguration):
            raise CredentialError("credential_not_found")
        if record.configuration.environment != "TEST":
            raise CredentialError("credential_test_only")
        return record, self.repository.credential(registry_id)

    @staticmethod
    def _matches(record: MetadataRecord, binding: CredentialBinding) -> bool:
        config = record.configuration
        return (
            isinstance(config, ModelConfiguration)
            and not record.disabled
            and record.id == binding.registry_id
            and record.revision == binding.registry_revision
            and config.environment == "TEST"
            and config.credential_reference == binding.reference
            and (config.provider, config.model_id, config.endpoint)
            == (binding.provider, binding.model_id, binding.endpoint)
        )

    def _state(
        self,
        record: MetadataRecord,
        binding: CredentialBinding | None,
        *,
        activate: bool = True,
    ) -> CredentialState:
        status: CredentialStatus = "missing"
        if binding:
            status = "unavailable"
            if binding.revoked:
                status = "revoked"
                self.store.discard(binding.generation)
            elif binding.expires_at is not None and binding.expires_at <= self.store.clock():
                status = "expired"
                self.store.discard(binding.generation)
            elif self._matches(record, binding):
                if activate and self.repository.committed_binding(binding.generation) == binding:
                    self.store.activate(binding)
                if self.store.available(binding):
                    status = "available"
        return CredentialState(
            registry_id=record.id,
            registry_revision=record.revision,
            credential_reference=binding.reference if binding else None,
            generation=binding.generation if binding else None,
            owner_id=binding.owner_id if binding else None,
            status=status,
            expires_at=binding.expires_at if binding else None,
            storage=binding.storage if binding else self.store.storage,
            test_admission=(
                "synthetic"
                if self._transport
                else "provider"
                if self._provider_selection(binding) is not None
                else "unconfigured"
            ),
        )

    def state(self, registry_id: UUID, subject: Subject, trace: UUID) -> CredentialState:
        with self.repository.transaction():
            record, binding = self._current(registry_id)
            self._require(
                subject, registry_id, binding.owner_id if binding else None, trace, operation="read"
            )
            return self._state(record, binding)

    def _reveal_authority(self, registry: UUID, owner: UUID, actor: Subject, trace: UUID) -> None:
        self._require(actor, registry, owner, trace, operation="use")
        self.authority.require(actor, "model_registry", "update", registry, owner, trace)

    def reveal_status(
        self, registry_id: UUID, actor: Subject, trace: UUID
    ) -> CredentialRevealStatus:
        """Metadata only: never activates, resolves or decrypts credential material."""
        with self.repository.transaction():
            record, binding = self._current(registry_id)
            self._require(
                actor, registry_id, binding.owner_id if binding else None, trace, operation="read"
            )
            status: Literal["missing", "stored", "revoked", "expired", "unavailable"] = "missing"
            allowed = False
            if binding:
                status = "unavailable"
                if binding.revoked:
                    status = "revoked"
                elif binding.expires_at is not None and binding.expires_at <= self.store.clock():
                    status = "expired"
                elif (
                    self._matches(record, binding)
                    and self.repository.committed_binding(binding.generation) == binding
                    and binding.storage == self.store.storage
                    and binding.session_id == self.store.session_id
                ):
                    status = "stored"
                if self._reveal_enabled and status == "stored":
                    try:
                        self._reveal_authority(registry_id, binding.owner_id, actor, trace)
                        allowed = True
                    except (AccessDeniedError, CredentialError):
                        pass
            return CredentialRevealStatus(
                registry_id=record.id,
                registry_revision=record.revision,
                generation=binding.generation if binding else None,
                status=status,
                feature_enabled=self._reveal_enabled,
                reveal_allowed=allowed,
            )

    def reveal(
        self, registry_id: UUID, request: RevealCredential, actor: Subject, trace: UUID
    ) -> RevealedCredential:
        """The separately enabled explicit owner response is not a Provider dispatch."""
        if not self._reveal_enabled:
            raise CredentialError("credential_reveal_unconfigured")
        if request.confirmed is not True:
            raise CredentialError("credential_denied")
        with self.repository.transaction():
            record, binding = self._current(registry_id)
            if binding is None:
                raise CredentialError("credential_unavailable")
            self._reveal_authority(registry_id, binding.owner_id, actor, trace)
            binding = self.use_binding(
                registry_id, request.expected_revision, request.generation, actor, trace
            )
            secret = self.store.resolve(binding)
            # Keep the security latch, and fail closed if state/authority changes during resolution.
            current_record, current_binding = self._current(registry_id)
            self._reveal_authority(registry_id, binding.owner_id, actor, trace)
            if (
                current_binding != binding
                or not self._matches(current_record, binding)
                or binding.revoked
                or binding.expires_at is not None
                and binding.expires_at <= self.store.clock()
                or self.repository.committed_binding(binding.generation) != binding
            ):
                raise CredentialError("credential_unavailable")
            return RevealedCredential(
                registry_id=record.id,
                registry_revision=record.revision,
                generation=binding.generation,
                secret=secret,
            )

    def use_binding(
        self,
        registry_id: UUID,
        revision: int,
        generation: UUID,
        subject: Subject,
        trace: UUID,
        *,
        connection_test: bool = False,
    ) -> CredentialBinding:
        """Internal current-use gate; no transport prerequisite and no public secret endpoint."""
        with self.repository.transaction():
            record, binding = self._current(registry_id)
            self._require(
                subject,
                registry_id,
                binding.owner_id if binding else None,
                trace,
                operation="test" if connection_test else "use",
            )
            if binding is None or binding.generation != generation or record.revision != revision:
                raise CredentialError("credential_generation_conflict")
            if self._state(record, binding).status != "available":
                raise CredentialError("credential_unavailable")
            return binding

    def resolve_for_use(
        self,
        registry_id: UUID,
        revision: int,
        generation: UUID,
        subject: Subject,
        trace: UUID,
        *,
        connection_test: bool = False,
    ) -> SecretStr:
        """Trusted same-process caller only, after the independent durable provider claim."""
        with self.repository.transaction():
            binding = self.use_binding(
                registry_id, revision, generation, subject, trace, connection_test=connection_test
            )
            return self.store.resolve(binding)

    def provision(
        self,
        registry_id: UUID,
        request: ProvisionCredential,
        subject: Subject,
        trace: UUID,
        *,
        retained_expiry: datetime | None = None,
    ) -> CredentialState:
        staged: CredentialBinding | None = None
        try:
            with (
                event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace),
                self.repository.transaction(),
            ):
                record, binding = self._current(registry_id)
                self._require(
                    subject,
                    registry_id,
                    binding.owner_id if binding else None,
                    trace,
                    operation="provision",
                )
                self.store.reject_secret_in_text(registry_id, subject.id, request.reason)
                receipt = self.repository.command(subject.id, request.idempotency_key)
                if receipt:
                    if (
                        receipt.operation != "provision"
                        or receipt.registry_id != registry_id
                        or receipt.expected_revision != request.expected_revision
                        or receipt.reason != PROVISION_REASON
                    ):
                        raise CredentialError("credential_idempotency_conflict")
                    matches = self.store.replay_matches(receipt.generation, subject.id, request)
                    if matches is None:
                        raise CredentialError("credential_reentry_required")
                    if not matches:
                        raise CredentialError("credential_idempotency_conflict")
                    if binding is None or binding.generation != receipt.generation:
                        raise CredentialError("credential_generation_conflict")
                    return self._state(record, binding, activate=False)
                if record.revision != request.expected_revision:
                    raise CredentialError("credential_revision_conflict")
                if record.disabled:
                    raise CredentialError("credential_unavailable")
                config = record.configuration
                assert isinstance(config, ModelConfiguration)
                now = self.store.clock()
                staged = CredentialBinding(
                    registry_id,
                    record.revision + 1,
                    uuid4(),
                    subject.id,
                    self.store.session_id,
                    config.provider,
                    config.model_id,
                    config.endpoint,
                    now,
                    self.store.expiry(now, retained_expiry),
                    storage=self.store.storage,
                )
                self.store.stage(staged, request, subject.id)
                # User reason text may contain an old key. Persist only this owned description.
                updated = self.repository.provision(
                    staged, record.revision, PROVISION_REASON, trace
                )
                if not self._matches(updated, staged):
                    raise CredentialError("credential_unavailable")
                self.repository.save_command(
                    CommandReceipt(
                        subject.id,
                        request.idempotency_key,
                        "provision",
                        registry_id,
                        request.expected_revision,
                        staged.generation,
                        updated.revision,
                        PROVISION_REASON,
                    )
                )
                # HTTP has an outer transaction: never activate from this inner result.
                return self._state(updated, staged, activate=False)
        except BaseException:
            if staged:
                self.store.discard(staged.generation)
            raise

    def revoke(
        self,
        registry_id: UUID,
        request: RevokeCredential,
        subject: Subject,
        trace: UUID,
    ) -> CredentialState:
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace),
            self.repository.transaction(),
        ):
            record, binding = self._current(registry_id)
            self._require(
                subject,
                registry_id,
                binding.owner_id if binding else None,
                trace,
                operation="revoke",
            )
            self.store.reject_secret_in_text(registry_id, subject.id, request.reason)
            receipt = self.repository.command(subject.id, request.idempotency_key)
            if receipt:
                if (
                    receipt.operation != "revoke"
                    or receipt.registry_id != registry_id
                    or receipt.expected_revision != request.expected_revision
                    or receipt.generation != request.generation
                    or receipt.reason != REVOKE_REASON
                ):
                    raise CredentialError("credential_idempotency_conflict")
                if binding is None or binding.generation != receipt.generation:
                    raise CredentialError("credential_generation_conflict")
                return self._state(record, binding, activate=False)
            if record.revision != request.expected_revision:
                raise CredentialError("credential_revision_conflict")
            if binding is None or binding.generation != request.generation:
                raise CredentialError("credential_generation_conflict")
            revoked = replace(binding, registry_revision=record.revision + 1, revoked=True)
            updated = self.repository.revoke(revoked, record.revision, REVOKE_REASON, trace)
            self.repository.save_command(
                CommandReceipt(
                    subject.id,
                    request.idempotency_key,
                    "revoke",
                    registry_id,
                    request.expected_revision,
                    binding.generation,
                    updated.revision,
                    REVOKE_REASON,
                )
            )
            # Fail closed even if the outer transaction later rolls back or commit is uncertain.
            self.store.discard(binding.generation)
            return self._state(updated, revoked, activate=False)

    def _admitted(
        self,
        record: MetadataRecord,
        binding: CredentialBinding | None,
        generation: UUID,
    ) -> CredentialBinding:
        if self._transport is None and self._provider_selection(binding) is None:
            raise CredentialError("connection_test_unconfigured")
        if binding is None or binding.generation != generation:
            raise CredentialError("credential_generation_conflict")
        if self._state(record, binding).status != "available":
            raise CredentialError("credential_unavailable")
        return binding

    def accept_test(
        self,
        registry_id: UUID,
        request: RequestConnectionTest,
        subject: Subject,
        trace: UUID,
    ) -> ConnectionTest:
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace),
            self.repository.transaction(),
        ):
            record, binding = self._current(registry_id)
            self._require(
                subject, registry_id, binding.owner_id if binding else None, trace, operation="test"
            )
            receipt = self.repository.command(subject.id, request.idempotency_key)
            if receipt:
                if (
                    receipt.operation != "test"
                    or receipt.registry_id != registry_id
                    or receipt.expected_revision != request.expected_revision
                    or receipt.generation != request.credential_generation
                    or not receipt.test_id
                ):
                    raise CredentialError("credential_idempotency_conflict")
                return self.get_test(registry_id, receipt.test_id, subject, trace)
            if record.revision != request.expected_revision:
                raise CredentialError("credential_revision_conflict")
            binding = self._admitted(record, binding, request.credential_generation)
            result = ConnectionTest(
                id=uuid4(),
                registry_id=registry_id,
                registry_revision=record.revision,
                credential_generation=binding.generation,
                status="accepted",
                created_at=self.store.clock(),
            )
            if not self.repository.save_test(
                ConnectionTestRecord(
                    result, subject.id, binding, self._provider_selection(binding)
                ),
                None,
            ):
                raise CredentialError("connection_test_conflict")
            self.repository.save_command(
                CommandReceipt(
                    subject.id,
                    request.idempotency_key,
                    "test",
                    registry_id,
                    request.expected_revision,
                    binding.generation,
                    record.revision,
                    test_id=result.id,
                )
            )
            return result

    def get_test(
        self,
        registry_id: UUID,
        test_id: UUID,
        subject: Subject,
        trace: UUID,
    ) -> ConnectionTest:
        with self.repository.transaction():
            _, binding = self._current(registry_id)
            retained = self.repository.test(test_id)
            self._require(
                subject, registry_id, binding.owner_id if binding else None, trace, operation="test"
            )
            if retained is None or retained.result.registry_id != registry_id:
                raise CredentialError("connection_test_not_found")
            if retained.owner_id != subject.id:
                raise CredentialError("credential_denied")
            return retained.result

    def _test_current(self, retained: ConnectionTestRecord, trace: UUID) -> CredentialBinding:
        result = retained.result
        record, binding = self._current(result.registry_id)
        self._require(
            Subject(retained.owner_id, SubjectKind.HUMAN),
            result.registry_id,
            binding.owner_id if binding else None,
            trace,
            operation="test",
        )
        if record.revision != result.registry_revision or binding != retained.binding:
            raise CredentialError("credential_revision_conflict")
        if retained.provider_admission_id is not None:
            if self._provider_selection(binding) != retained.provider_admission_id:
                raise CredentialError("connection_test_unconfigured")
        elif self._transport is None:
            raise CredentialError("connection_test_unconfigured")
        return self._admitted(record, binding, result.credential_generation)

    def _finish(
        self,
        retained: ConnectionTestRecord,
        *,
        status: Literal["passed", "failed", "unknown", "blocked"],
        code: TestCode | None,
        attempted: Literal[0, 1],
        evidence: bool = False,
        provider_completion_id: UUID | None = None,
        provider_evidence: Literal["real_provider", "synthetic_transport"] | None = None,
    ) -> ConnectionTest:
        result = retained.result.model_copy(
            update={
                "status": status,
                "code": code,
                "attempt_count": attempted,
                "evidence_kind": provider_evidence or ("synthetic_transport" if evidence else None),
                "provider_completion_id": provider_completion_id,
                "completed_at": self.store.clock(),
            }
        )
        if not self.repository.save_test(replace(retained, result=result), retained.result.status):
            raise CredentialError("connection_test_conflict")
        return result

    def run_once(self, test_id: UUID, trace: UUID) -> ConnectionTest:
        """Trusted worker only, outside *all* ambient transactions. Never invoked by GET.

        The committed unknown fence consumes the sole attempt before resolution/transport.
        Lost workers or uncertain completion remain unknown; there is no retry/recovery dispatch.
        """
        require_standalone_dispatch()
        with self.repository.transaction():
            retained = self.repository.test(test_id)
            if retained is None:
                raise CredentialError("connection_test_not_found")
        with event_context(actor_id=retained.owner_id, actor_kind="human", trace_id=trace):
            return self._run_once(test_id, trace)

    def _run_once(self, test_id: UUID, trace: UUID) -> ConnectionTest:
        require_standalone_dispatch()
        with self.repository.transaction():
            retained = self.repository.test(test_id)
            if retained is None:
                raise CredentialError("connection_test_not_found")
            if retained.result.status != "accepted":
                return retained.result
            try:
                self._test_current(retained, trace)
            except (CredentialError, AccessDeniedError):
                return self._finish(
                    retained, status="blocked", code="connection_test_denied", attempted=0
                )
            fence = retained.result.model_copy(update={"status": "unknown", "attempt_count": 1})
            claimed = replace(retained, result=fence)
            if not self.repository.save_test(claimed, "accepted"):
                raise CredentialError("connection_test_conflict")
        # Dispatch has no open transaction. Current security is rechecked after the durable fence.
        if claimed.provider_admission_id is not None:
            return self._run_provider(claimed, trace)
        try:
            with self.repository.transaction():
                binding = self._test_current(claimed, trace)
                secret = self.store.resolve(binding)
        except (CredentialError, AccessDeniedError):
            with self.repository.transaction():
                return self._finish(
                    claimed, status="blocked", code="connection_test_denied", attempted=1
                )
        outcome: SyntheticResult | None = None
        try:
            transport = self._transport
            assert transport is not None
            require_standalone_dispatch()
            outcome = transport.run(
                SyntheticProbe(
                    binding.registry_id,
                    binding.registry_revision,
                    binding.generation,
                ),
                secret,
            )
        except Exception:
            # Never retain exception repr, upstream body, headers or secret-derived fields.
            pass
        finally:
            del secret
        with self.repository.transaction():
            try:
                self._test_current(claimed, trace)
            except (CredentialError, AccessDeniedError):
                return self._finish(
                    claimed, status="blocked", code="connection_test_denied", attempted=1
                )
            if not isinstance(outcome, SyntheticResult) or type(outcome.passed) is not bool:
                return self._finish(
                    claimed, status="unknown", code="connection_test_unknown", attempted=1
                )
            return self._finish(
                claimed,
                status="passed" if outcome.passed else "failed",
                code=None if outcome.passed else "connection_test_failed",
                attempted=1,
                evidence=True,
            )

    def _run_provider(self, claimed: ConnectionTestRecord, trace: UUID) -> ConnectionTest:
        """Budget claim precedes all credential resolution; never use the synthetic seam."""
        provider = self._provider
        subject = Subject(claimed.owner_id, SubjectKind.HUMAN)
        probe: dict[str, JsonValue] = dict(CONNECTION_PROBE)
        try:
            if provider is None or claimed.provider_admission_id is None:
                raise CredentialError("connection_test_unconfigured")
            outcome = provider.execute(
                claimed.provider_admission_id,
                "connection_test",
                claimed.result.id,
                probe,
                eligibility=lambda: (
                    self._provider is provider
                    and self._provider_selection(claimed.binding) == claimed.provider_admission_id
                ),
                subject=subject,
                trace=trace,
            )
        except (ProviderResultRejected, AccessDeniedError, CredentialError):
            with self.repository.transaction():
                return self._finish(
                    claimed, status="blocked", code="connection_test_denied", attempted=1
                )
        except Exception:
            # Only retained ledger evidence can classify an uncertain call as pre-send blocked.
            completion = (
                None if provider is None else provider.repository.completion(claimed.result.id)
            )
            blocked = completion is not None and completion.status == "blocked"
            with self.repository.transaction():
                return self._finish(
                    claimed,
                    status="blocked" if blocked else "unknown",
                    code="connection_test_denied" if blocked else "connection_test_unknown",
                    attempted=1,
                )
        with self.repository.transaction():
            try:
                self._test_current(claimed, trace)
                provider.require_current_result(claimed.result.id, subject, trace)
            except (ExecutionError, AccessDeniedError, CredentialError):
                return self._finish(
                    claimed, status="blocked", code="connection_test_denied", attempted=1
                )
            return self._finish(
                claimed,
                status="passed",
                code=None,
                attempted=1,
                provider_completion_id=outcome.receipt.claim_id,
                provider_evidence=outcome.receipt.evidence_kind,
            )
