"""Explicit form tests and exact selected Analyst turns. No queue discovery or retries."""

from datetime import UTC, datetime
from typing import Literal
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from pydantic import Field, field_validator

from agent_platform_api.analyst.provider_service import ProviderAnalystService
from agent_platform_api.analyst.provider_worker import ProviderAnalystWorker
from agent_platform_api.authorization.domain import Subject
from agent_platform_api.business.domain import Definition, ResourceReference
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.model_credentials.domain import (
    ConnectionTest,
    CredentialError,
    CredentialState,
)
from agent_platform_api.model_credentials.service import ModelCredentialService
from agent_platform_api.model_governance.domain import (
    MetadataRecord,
    ModelConfiguration,
    PolicyConfiguration,
)
from agent_platform_api.persistence.connection import (
    platform_connection,
    require_standalone_dispatch,
)

from .configuration_binding import ConfigurationBindings
from .domain import ProviderAdmission
from .manual_probe import ManualConnectionProbe
from .probe_confirmation import (
    ConfirmConnectionProbe,
    ConnectionProbeOffer,
    ConnectionProbePolicy,
    make_offer,
)
from .service import ProviderExecutionService


class ModelExecutionPolicy(ConnectionProbePolicy):
    # Distinct approval; a probe-only policy cannot authorize Business content.
    purpose: Literal["configured_model_execution"]
    registry_id: UUID
    execution_approval_reference: str = Field(min_length=1, max_length=500)
    allow_analyst: bool = Field(strict=True)

    def supports(self, record: MetadataRecord) -> bool:
        return record.id == self.registry_id and super().supports(record)

    @field_validator("execution_approval_reference")
    @classmethod
    def explicit_execution_approval(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("model_execution_approval_required")
        return value


class ModelQualification(Definition):
    registry_id: UUID
    registry_revision: int
    credential: CredentialState
    test: ConnectionTest | None = None
    runtime_eligible: bool = False
    evidence_kind: Literal["real_provider", "synthetic_transport"] | None = None
    diagnostic_code: Literal["invalid_key", "timeout", "provider_rejected", "unknown"] | None = None


class ConfiguredModelRuntime(ManualConnectionProbe):
    """Requires explicit trusted ModelExecutionPolicy + the existing pinned transport."""

    def _admission(
        self,
        policy: ConnectionProbePolicy,
        offer: ConnectionProbeOffer,
        command: ConfirmConnectionProbe,
        *,
        identity: UUID,
        owner: UUID,
        trace: UUID,
    ) -> ProviderAdmission:
        admission = super()._admission(
            policy, offer, command, identity=identity, owner=owner, trace=trace
        )
        record = self.metadata.get("registry", offer.registry_id)
        config = record.configuration
        assert isinstance(config, ModelConfiguration)
        settings = config.call_settings
        if settings is None:
            return admission
        options = admission.configuration.deepseek
        assert options is not None
        operator = admission.configuration.model_copy(
            update={
                "timeout_seconds": min(
                    settings.timeout_seconds, admission.configuration.timeout_seconds
                ),
                "deepseek": options.model_copy(
                    update={"max_tokens": min(settings.max_output_tokens, options.max_tokens)}
                ),
            }
        )
        return ProviderAdmission.model_validate(
            admission.model_dump() | {"configuration": operator}
        )

    def _execution(self) -> tuple[ModelCredentialService, ProviderExecutionService]:
        credentials, execution = super()._execution()
        execution.configuration_bindings = ConfigurationBindings(self.dsn)
        return credentials, execution

    def offer(self, registry: UUID, actor: Subject, trace: UUID) -> ConnectionProbeOffer:
        with self.credentials.repository.transaction():
            record, binding = self.credentials._current(registry)
            self.credentials._require(
                actor, registry, binding.owner_id if binding else None, trace, operation="test"
            )
            policy = self.policy()
            if self.closed or not isinstance(policy, ModelExecutionPolicy) or binding is None:
                raise CredentialError("connection_test_unconfigured")
            self.credentials.use_binding(
                registry, record.revision, binding.generation, actor, trace, connection_test=True
            )
            identity = uuid5(
                NAMESPACE_URL, f"model-binding:{registry}:{record.revision}:{binding.generation}"
            )
            now = datetime.now(UTC)
            selected = MetadataRecord(
                id=identity,
                revision=1,
                selected_revision=1,
                configuration=PolicyConfiguration(
                    name="Exact model configuration",
                    scope="platform",
                    pool="platform_ai",
                    environment="TEST",
                    data_location="cloud",
                    cloud_fallback=False,
                    bindings={
                        "business_modeling": ResourceReference(
                            resource_id=registry, version=str(record.revision)
                        )
                    },
                ),
                actor_id=actor.id,
                trace_id=trace,
                created_at=now,
                updated_at=now,
                reason="Exact model execution binding",
            )
            self._capacity(policy)
            return make_offer(policy, record, binding, selected)

    def confirm(
        self, registry: UUID, command: ConfirmConnectionProbe, actor: Subject, trace: UUID
    ) -> ConnectionTest:
        with self.credentials.repository.transaction():
            # Retain replay semantics even after expiry/configuration changes.
            previous = self.credentials.repository.command(actor.id, command.idempotency_key)
            if previous is None:
                offer = self.offer(registry, actor, trace)
                binding = self.credentials.use_binding(
                    registry,
                    command.expected_revision,
                    command.credential_generation,
                    actor,
                    trace,
                    connection_test=True,
                )
                ConfigurationBindings(self.dsn).ensure(binding, trace)
                policy = self.policy()
                if not isinstance(policy, ModelExecutionPolicy):
                    raise CredentialError("connection_test_unconfigured")
                admission = self._admission(
                    policy, offer, command, identity=uuid4(), owner=actor.id, trace=trace
                )
                _, execution = self._execution()
                execution.admitted_ids = frozenset({admission.id})
                execution._current(admission, actor, trace, "connection_test", None)
            return super().confirm(registry, command, actor, trace)

    def qualification(self, registry: UUID, actor: Subject, trace: UUID) -> ModelQualification:
        with self.credentials.repository.transaction():
            state = self.credentials.state(registry, actor, trace)
            result = ModelQualification(
                registry_id=registry, registry_revision=state.registry_revision, credential=state
            )
            if state.generation is None:
                return result
            with platform_connection(self.dsn) as connection:
                row = connection.execute(
                    "SELECT id FROM platform_model_credentials.connection_test "
                    "WHERE registry_id=%s "
                    "AND registry_revision=%s AND generation=%s "
                    "ORDER BY created_at DESC,id DESC LIMIT 1",
                    (registry, state.registry_revision, state.generation),
                ).fetchone()
            if row is None:
                return result
            test = self.credentials.get_test(registry, row[0], actor, trace)
            result = result.model_copy(update={"test": test, "evidence_kind": test.evidence_kind})
            completion = self.repository.completion(test.id)
            if completion is not None:
                result = result.model_copy(update={"diagnostic_code": completion.diagnostic_code})
            if (
                test.status != "passed"
                or test.provider_completion_id is None
                or state.status != "available"
            ):
                return result
            saved = self.credentials.repository.test(test.id)
            admission = (
                self.repository.admission(saved.provider_admission_id)
                if saved and saved.provider_admission_id
                else None
            )
            policy = self.policy()
            if (
                admission is None
                or not isinstance(policy, ModelExecutionPolicy)
                or not policy.allow_analyst
                or self.closed
            ):
                return result
            # A changed operator approval/tariff/destination invalidates the old qualification too.
            if admission.probe_policy_hash != snapshot_hash(policy.model_dump(mode="json")):
                return result
            _, execution = self._execution()
            execution.admitted_ids = frozenset({admission.id})
            try:
                execution._current(admission, actor, trace, "connection_test", None)
                self._capacity(policy)
            except Exception:
                return result
            return result.model_copy(update={"runtime_eligible": True})

    def run_analyst(
        self,
        registry: UUID,
        conversation_id: UUID,
        turn_id: UUID,
        actor: Subject,
        trace: UUID,
        analyst: ProviderAnalystService,
        *,
        slot_owned: bool = False,
    ) -> None:
        """Explicit selected new turn only. No automatic recovery of accepted/historical work."""
        require_standalone_dispatch()
        if not slot_owned and not self.slot.acquire(blocking=False):
            raise CredentialError("connection_test_capacity_exceeded")
        try:
            with self.credentials.repository.transaction():
                qualified = self.qualification(registry, actor, trace)
                if not qualified.runtime_eligible:
                    raise CredentialError("credential_unavailable")
                conversation = analyst.repository.get(conversation_id)
                if conversation.owner_id != actor.id:
                    raise CredentialError("credential_denied")
                context = analyst.context(conversation, turn_id)
                offer = self.offer(registry, actor, trace)
                policy = self.policy()
                if not isinstance(policy, ModelExecutionPolicy) or not policy.allow_analyst:
                    raise CredentialError("connection_test_unconfigured")
                command = ConfirmConnectionProbe(
                    expected_revision=offer.registry_revision,
                    credential_generation=offer.credential_generation,
                    idempotency_key=uuid4(),
                    confirmed=True,
                    offer_hash=snapshot_hash(offer.model_dump(mode="json")),
                )
                probe = self._admission(
                    policy, offer, command, identity=uuid4(), owner=actor.id, trace=trace
                )
                values = probe.model_dump()
                values.update(
                    business_id=conversation.business_id,
                    business_revision=context.business_revision,
                    approved_context_hash=snapshot_hash(context.model_dump(mode="json")),
                    probe_policy_hash=None,
                    probe_budget_parent_version=None,
                )
                admission = ProviderAdmission.model_validate(values)
                _, execution = self._execution()
                execution.admitted_ids = frozenset({admission.id})
                execution._current(admission, actor, trace, "analyst_job", conversation.business_id)
                self.repository.admit(admission)
            approved_hash = snapshot_hash(policy.model_dump(mode="json"))

            def eligible(_turn: UUID, _admission: UUID) -> bool:
                current = self.policy()
                return (
                    not self.closed
                    and current is not None
                    and snapshot_hash(current.model_dump(mode="json")) == approved_hash
                )

            worker = ProviderAnalystWorker(
                analyst,
                self.access,
                execution,
                admissions={turn_id: admission.id},
                eligibility=eligible,
            )
            worker.run(conversation_id, turn_id)
        finally:
            self.slot.release()
