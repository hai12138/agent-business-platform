"""Explicit form tests and exact selected Analyst turns. No queue discovery or retries."""

import socket
from datetime import UTC, datetime
from ipaddress import ip_address
from typing import Literal
from urllib.parse import urlsplit
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from pydantic import Field, field_validator

from agent_platform_api.analyst.domain import (
    AnalystCancellationRequest,
    AnalystError,
    AnalystMessageRequest,
    AnalystTurn,
    ProviderAnalystTurn,
)
from agent_platform_api.analyst.provider_service import ProviderAnalystService
from agent_platform_api.analyst.provider_worker import ProviderAnalystWorker
from agent_platform_api.analyst.worker import AnalystWorkerAuthority
from agent_platform_api.authorization.domain import Subject
from agent_platform_api.authorization.errors import AccessDeniedError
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
from agent_platform_api.provider_boundary import (
    ANALYST_CHAT_ROUTE_EXECUTION_PROFILE,
    ANALYST_CHAT_ROUTE_MAX_OUTPUT_BYTES,
    ANALYST_CHAT_ROUTE_TIMEOUT_SECONDS,
    ANALYST_EXECUTION_PROFILE,
    DashScopeEmbeddingOptions,
    chat_options,
    dashscope_compatible_endpoint,
    model_address_allowed,
)

from .configuration_binding import ConfigurationBindings
from .domain import CONNECTION_PROBE, ExecutionError, ProviderAdmission, ProviderCompletion
from .location import effective_location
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
    # Page approvals may additionally authorize Agent intent use (3b-3b); file
    # policies never carry it, so they cannot admit Agent workloads.
    allow_agent: bool = Field(default=False, strict=True)
    # Retained for old policies/probes. Analyst profiles use technical accounting bounds.
    analyst_budget_mode: Literal["enforced", "meter_only"] = "enforced"

    def supports(self, record: MetadataRecord) -> bool:
        if self.protocol == "dashscope-compatible/1":
            return super().supports(record)
        return record.id == self.registry_id and super().supports(record)

    @field_validator("execution_approval_reference")
    @classmethod
    def explicit_execution_approval(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("model_execution_approval_required")
        return value


def current_global_addresses(host: str) -> tuple[str, ...]:
    try:
        answers = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except OSError:
        return ()
    found = {
        str(ip_address(row[4][0]))
        for row in answers
        if model_address_allowed(str(ip_address(row[4][0])), "cloud")
    }
    return tuple(sorted(found))


def connection_policy_for(
    policy: ConnectionProbePolicy | None, record: MetadataRecord
) -> ConnectionProbePolicy | None:
    """Connection tests follow the saved model. Analyst keeps the original policy."""
    if not isinstance(policy, ModelExecutionPolicy) or policy.supports(record):
        return policy
    config = record.configuration
    options = policy.deepseek
    host = urlsplit(config.endpoint).hostname if isinstance(config, ModelConfiguration) else None
    if (
        options is None
        or not isinstance(config, ModelConfiguration)
        or config.provider != "阿里百炼"
        or host is None
        or not dashscope_compatible_endpoint(config.endpoint)
    ):
        return policy
    addresses = current_global_addresses(host)
    if not addresses:
        return policy
    return policy.model_copy(
        update={
            "id": uuid5(NAMESPACE_URL, f"bailian-connection-probe:{policy.id}"),
            "provider_name": "阿里百炼",
            "protocol": "dashscope-compatible/1",
            "endpoint": config.endpoint,
            "registry_id": record.id,
            "allow_analyst": False,
            "deepseek": None,
            "embedding": DashScopeEmbeddingOptions(
                dimensions=config.embedding_dimensions,
                input_minor_units_per_million=options.input_minor_units_per_million,
                price_reference=options.price_reference,
                price_valid_until=options.price_valid_until,
            ),
            "allowed_addresses": addresses,
            "execution_approval_reference": "connection test follows the saved Bailian model",
        }
    )


RuntimeBlocker = Literal[
    "not_tested",
    "connection_unverified",
    "credential_unavailable",
    "business_disabled",
    "runtime_unconfigured",
    "configuration_changed",
    "permission_denied",
    "egress_denied",
    "budget_exhausted",
]


class ModelQualification(Definition):
    registry_id: UUID
    registry_revision: int
    credential: CredentialState
    test: ConnectionTest | None = None
    runtime_eligible: bool = False
    runtime_blocker: RuntimeBlocker | None = "not_tested"
    evidence_kind: Literal["real_provider", "synthetic_transport"] | None = None
    diagnostic_code: Literal["invalid_key", "timeout", "provider_rejected", "unknown"] | None = None
    analyst_execution_profile: Literal["business-analyst-max/1"] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    # True only when the business analyst really runs this model with reasoning on.
    analyst_reasoning: bool | None = Field(default=None, exclude_if=lambda value: value is None)


class ConfiguredModelRuntime(ManualConnectionProbe):
    """Requires explicit trusted ModelExecutionPolicy + the existing pinned transport."""

    # CR-ANALYST-CHAT-ROUTING-20261215: one light call decides reply or analysis. The composition
    # switches it on; a runtime built without it analyses every message exactly as before.
    chat_route = False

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
        operator = admission.configuration
        if settings is not None:
            operator = operator.model_copy(
                update={"timeout_seconds": min(settings.timeout_seconds, operator.timeout_seconds)}
            )
        options = chat_options(operator)
        if options is not None:
            options_key = "deepseek" if operator.deepseek is not None else "openai_compatible"
            # No platform output cap: the model's own maximum applies; a stored registry
            # max_output_tokens (left over from the removed model pages) is never sent.
            operator = operator.model_copy(
                update={options_key: options.model_copy(update={"max_tokens": None})}
            )
        return ProviderAdmission.model_validate(
            admission.model_dump() | {"configuration": operator}
        )

    def _execution(self) -> tuple[ModelCredentialService, ProviderExecutionService]:
        credentials, execution = super()._execution()
        execution.configuration_bindings = ConfigurationBindings(self.dsn)
        return credentials, execution

    def offer(self, registry: UUID, actor: Subject, trace: UUID) -> ConnectionProbeOffer:
        return self._build_offer(
            registry, actor, trace, self.policy(registry), connection_test=True
        )

    def _build_offer(
        self,
        registry: UUID,
        actor: Subject,
        trace: UUID,
        policy: ConnectionProbePolicy | None,
        *,
        connection_test: bool,
    ) -> ConnectionProbeOffer:
        """Pure current quote construction; Business does not borrow probe permissions."""
        with self.credentials.repository.transaction():
            record, binding = self.credentials._current(registry)
            self.credentials._require(
                actor,
                registry,
                binding.owner_id if binding else None,
                trace,
                operation="test" if connection_test else "use",
            )
            policy = connection_policy_for(policy, record)
            if self.closed or not isinstance(policy, ModelExecutionPolicy) or binding is None:
                raise CredentialError("connection_test_unconfigured")
            self.credentials.use_binding(
                registry,
                record.revision,
                binding.generation,
                actor,
                trace,
                connection_test=connection_test,
            )
            identity = uuid5(
                NAMESPACE_URL, f"model-binding:{registry}:{record.revision}:{binding.generation}"
            )
            now = datetime.now(UTC)
            saved = record.configuration
            selected = MetadataRecord(
                id=identity,
                revision=1,
                selected_revision=1,
                configuration=PolicyConfiguration(
                    name="Exact model configuration",
                    scope="platform",
                    pool="platform_ai",
                    environment="TEST",
                    data_location=(
                        effective_location(saved.endpoint, saved.location)
                        if isinstance(saved, ModelConfiguration)
                        else "cloud"
                    ),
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
            return make_offer(policy, record, binding, selected)

    def _business_candidate(
        self,
        policy: ModelExecutionPolicy,
        offer: ConnectionProbeOffer,
        actor: Subject,
        trace: UUID,
        *,
        route: bool = False,
    ) -> ProviderAdmission:
        # Reuse the bounded quote-to-admission value builder, without confirm(), a
        # ConnectionTest or any persistence. The new Business context is bound later.
        command = ConfirmConnectionProbe(
            expected_revision=offer.registry_revision,
            credential_generation=offer.credential_generation,
            idempotency_key=uuid4(),
            confirmed=True,
            offer_hash=snapshot_hash(offer.model_dump(mode="json")),
        )
        custodian = self.credentials.repository.credential(offer.registry_id)
        if custodian is None:
            raise CredentialError("credential_unavailable")
        value = super()._admission(
            policy, offer, command, identity=uuid4(), owner=custodian.owner_id, trace=trace
        )
        options = chat_options(value.configuration)
        assert options is not None and options.output_minor_units_per_million is not None
        estimate = 1  # nominal marker only; nothing is reserved or enforced
        configuration = value.configuration.model_copy(
            update={
                "execution_profile": (
                    ANALYST_CHAT_ROUTE_EXECUTION_PROFILE if route else ANALYST_EXECUTION_PROFILE
                ),
                "timeout_seconds": ANALYST_CHAT_ROUTE_TIMEOUT_SECONDS if route else 600,
                "max_input_bytes": 131072,
                "max_output_bytes": ANALYST_CHAT_ROUTE_MAX_OUTPUT_BYTES if route else 262144,
                "max_cost_minor_units": estimate,
            }
        )
        return ProviderAdmission.model_validate(
            value.model_dump()
            | {
                "configuration": configuration.model_dump(),
                "total_minor_units": estimate,
                "attempt_limit": 1,
                "probe_policy_hash": None,
                "probe_budget_parent_version": None,
            }
        )

    def _connection_proven(
        self,
        test: ConnectionTest,
        state: CredentialState,
        completion: ProviderCompletion | None,
    ) -> bool:
        """Verify immutable associations, never reuse the old authority or expiry."""
        if (
            test.status != "passed"
            or test.completed_at is None
            or test.attempt_count != 1
            or test.provider_completion_id != test.id
            or test.code is not None
            or test.evidence_kind != self.transport.evidence_kind
            or (test.registry_id, test.registry_revision, test.credential_generation)
            != (state.registry_id, state.registry_revision, state.generation)
            or completion is None
            or completion.claim_id != test.id
            or completion.status != "passed"
            or completion.diagnostic_code is not None
            or completion.evidence_kind != test.evidence_kind
            or completion.completed_at > test.completed_at
        ):
            return False
        saved = self.credentials.repository.test(test.id)
        admission = (
            self.repository.admission(saved.provider_admission_id)
            if saved and saved.provider_admission_id
            else None
        )
        claim = self.repository.claim(test.id)
        if saved is None or admission is None or claim is None:
            return False
        binding = saved.binding
        return (
            saved.result == test
            and saved.owner_id == state.owner_id == binding.owner_id
            and binding.owner_id == admission.owner_id == claim.owner_id
            and (binding.registry_id, binding.registry_revision, binding.generation)
            == (test.registry_id, test.registry_revision, test.credential_generation)
            == (admission.registry_id, admission.registry_revision, admission.credential_generation)
            and (binding.provider, binding.model_id, binding.endpoint)
            == (admission.provider_name, admission.model_name, admission.configuration.endpoint)
            and claim.id == claim.source_id == test.id
            and claim.source == "connection_test"
            and (claim.requested_by or claim.owner_id) == (saved.requested_by or saved.owner_id)
            and claim.business_id is None
            and admission.business_id is None
            and claim.admission_id == admission.id
            and claim.context_hash == snapshot_hash(dict(CONNECTION_PROBE))
            and claim.evidence_hash
            == snapshot_hash(admission.configuration.evidence.model_dump(mode="json"))
            and claim.reserved_minor_units == admission.configuration.max_cost_minor_units
            and admission.created_at <= claim.created_at <= completion.completed_at
        )

    @staticmethod
    def _runtime_blocker(error: Exception) -> RuntimeBlocker:
        if isinstance(error, AccessDeniedError):
            return "permission_denied"
        if isinstance(error, CredentialError):
            if error.code == "connection_test_capacity_exceeded":
                return "budget_exhausted"
            if error.code == "connection_test_busy":
                return "runtime_unconfigured"
            if error.code in ("credential_generation_conflict", "credential_revision_conflict"):
                return "configuration_changed"
            if error.code == "credential_denied":
                return "permission_denied"
            if error.code in ("credential_unavailable", "credential_not_found"):
                return "credential_unavailable"
        if isinstance(error, ExecutionError):
            if str(error) == "provider_egress_denied":
                return "egress_denied"
            if str(error) == "provider_policy_unqualified":
                return "configuration_changed"
        return "runtime_unconfigured"

    def confirm(
        self, registry: UUID, command: ConfirmConnectionProbe, actor: Subject, trace: UUID
    ) -> ConnectionTest:
        with self.credentials.repository.transaction():
            # Retain replay semantics even after expiry/configuration changes.
            prior_binding = self.credentials.repository.credential(registry)
            custodian = prior_binding.owner_id if prior_binding else actor.id
            previous = self.credentials.repository.command(custodian, command.idempotency_key)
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
                current_record, _current_binding = self.credentials._current(registry)
                policy = connection_policy_for(self.policy(registry), current_record)
                if not isinstance(policy, ModelExecutionPolicy):
                    raise CredentialError("connection_test_unconfigured")
                admission = self._admission(
                    policy, offer, command, identity=uuid4(), owner=binding.owner_id, trace=trace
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
                return result.model_copy(update={"runtime_blocker": "credential_unavailable"})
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
            # state() already checked current read/owner authority. The public test
            # polling method additionally requires test_connection; Business proof
            # readback must not borrow permission to submit a fresh connection test.
            retained = self.credentials.repository.test(row[0])
            if retained is None or (
                retained.result.registry_id,
                retained.result.registry_revision,
                retained.result.credential_generation,
            ) != (registry, state.registry_revision, state.generation):
                return result.model_copy(update={"runtime_blocker": "connection_unverified"})
            test = retained.result
            result = result.model_copy(update={"test": test, "evidence_kind": test.evidence_kind})
            completion = self.repository.completion(test.id)
            if completion is not None:
                result = result.model_copy(update={"diagnostic_code": completion.diagnostic_code})
            if state.status != "available":
                return result.model_copy(update={"runtime_blocker": "credential_unavailable"})
            if not self._connection_proven(test, state, completion):
                return result.model_copy(update={"runtime_blocker": "connection_unverified"})
            policy = self.policy(registry)
            if self.closed or not isinstance(policy, ModelExecutionPolicy):
                return result.model_copy(update={"runtime_blocker": "runtime_unconfigured"})
            if not policy.allow_analyst:
                return result.model_copy(update={"runtime_blocker": "business_disabled"})
            try:
                current = self.metadata.get("registry", registry)
                if not policy.supports(current):
                    saved = current.configuration
                    if isinstance(saved, ModelConfiguration) and saved.provider == "阿里百炼":
                        return result.model_copy(update={"runtime_blocker": "business_disabled"})
                    return result.model_copy(update={"runtime_blocker": "configuration_changed"})
                offer = self._build_offer(registry, actor, trace, policy, connection_test=False)
                candidate = self._business_candidate(policy, offer, actor, trace)
                _, execution = self._execution()
                execution.admitted_ids = frozenset({candidate.id})
                execution._business_preflight(candidate, actor, trace)
            except Exception as error:
                return result.model_copy(update={"runtime_blocker": self._runtime_blocker(error)})
            return result.model_copy(
                update={
                    "runtime_eligible": True,
                    "runtime_blocker": None,
                    "analyst_execution_profile": ANALYST_EXECUTION_PROFILE,
                    "analyst_reasoning": self._reasoning_on(candidate),
                }
            )

    @staticmethod
    def _reasoning_on(admission: ProviderAdmission) -> bool:
        configuration = admission.configuration
        if configuration.protocol == "deepseek-chat/1":
            return True
        options = configuration.openai_compatible
        return options is not None and options.reasoning not in (None, "none")

    def _analyst_candidate(
        self,
        registry: UUID,
        conversation_id: UUID,
        turn_id: UUID,
        actor: Subject,
        trace: UUID,
        analyst: ProviderAnalystService,
        *,
        route: bool = False,
        after_route: bool = False,
    ) -> tuple[ModelExecutionPolicy, ProviderAdmission, ProviderExecutionService]:
        """Check current authority/context and build values; never admit or resolve secrets.

        `route`: the admission of the light routing call (same context, own profile).
        `after_route`: the turn already carries a finished routing job; build the analysis one."""
        conversation = analyst.repository.get(conversation_id)
        if conversation.owner_id != actor.id:
            raise CredentialError("credential_denied")
        turn = analyst.repository.turn(conversation_id, turn_id)
        if after_route:
            if not isinstance(turn, ProviderAnalystTurn) or turn.status != "generating":
                raise AnalystError("analyst_turn_not_generating")
        elif not isinstance(turn, AnalystTurn) or turn.status != "accepted" or turn.job is not None:
            raise AnalystError("analyst_turn_not_accepted")
        if turn.owner_id != actor.id or turn.business_id != conversation.business_id:
            raise CredentialError("credential_denied")
        messages = analyst.repository.messages(conversation_id)
        if not messages or messages[-1].id != turn.message_id:
            raise AnalystError("analyst_turn_context_conflict")
        context = analyst.context(conversation, turn_id, after_route=after_route)
        qualified = self.qualification(registry, actor, trace)
        if not qualified.runtime_eligible:
            raise CredentialError("credential_unavailable")
        policy = self.policy(registry)
        if not isinstance(policy, ModelExecutionPolicy) or not policy.allow_analyst:
            raise CredentialError("connection_test_unconfigured")
        offer = self._build_offer(registry, actor, trace, policy, connection_test=False)
        values = self._business_candidate(policy, offer, actor, trace, route=route).model_dump()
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
        return policy, admission, execution

    def preflight_analyst(
        self,
        registry: UUID,
        conversation_id: UUID,
        turn_id: UUID,
        actor: Subject,
        trace: UUID,
        analyst: ProviderAnalystService,
    ) -> None:
        """Synchronous rejection only; the caller retains slot ownership and dispatch choice."""
        with self.credentials.repository.transaction():
            self._analyst_candidate(registry, conversation_id, turn_id, actor, trace, analyst)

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
        if not slot_owned and not self.slot.acquire(blocking=False):
            raise CredentialError("connection_test_busy")
        try:
            require_standalone_dispatch()
            routed = self._routed(analyst, conversation_id, turn_id)
            with self.credentials.repository.transaction():
                policy, admission, execution = self._analyst_candidate(
                    registry,
                    conversation_id,
                    turn_id,
                    actor,
                    trace,
                    analyst,
                    **({"route": True} if routed else {}),
                )
                self.repository.admit(admission)
            approved_hash = snapshot_hash(policy.model_dump(mode="json"))

            def eligible(_turn: UUID, _admission: UUID) -> bool:
                current = self.policy(registry)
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
            if routed:
                # One light call first: a greeting or a how-to question is answered at once;
                # anything else (or any doubt, or a failure after the call) goes on to analysis.
                if worker.run(conversation_id, turn_id, phase="route").status != "generating":
                    return
                with self.credentials.repository.transaction():
                    policy, admission, execution = self._analyst_candidate(
                        registry, conversation_id, turn_id, actor, trace, analyst, after_route=True
                    )
                    self.repository.admit(admission)
                worker = ProviderAnalystWorker(
                    analyst,
                    self.access,
                    execution,
                    admissions={turn_id: admission.id},
                    eligibility=eligible,
                )
                worker.run(conversation_id, turn_id, phase="analysis_after_route")
            else:
                worker.run(conversation_id, turn_id)
            repair_id = self._analyst_repair(analyst, conversation_id, turn_id, trace)
            if repair_id is None:
                return
            # One automatic repair round for platform-rejected proposals; the repair
            # Turn/message is stored under the owner exactly like the Human's own
            # "按以上问题修正后重新生成" reply and gets its own metered admission.
            try:
                with self.credentials.repository.transaction():
                    policy, admission, execution = self._analyst_candidate(
                        registry, conversation_id, repair_id, actor, trace, analyst
                    )
                    self.repository.admit(admission)
            except Exception:
                self._cancel_repair(analyst, conversation_id, repair_id, trace)
                return
            worker = ProviderAnalystWorker(
                analyst,
                self.access,
                execution,
                admissions={repair_id: admission.id},
                eligibility=eligible,
            )
            worker.run(conversation_id, repair_id)
        finally:
            self.slot.release()

    def _routed(
        self, analyst: ProviderAnalystService, conversation_id: UUID, turn_id: UUID
    ) -> bool:
        """The routing call applies to a person's own message, not to the platform's repair turn."""
        if not self.chat_route:
            return False
        turn = analyst.repository.turn(conversation_id, turn_id)
        return not turn.request.idempotency_key.startswith("analyst-repair:")

    def _cancel_repair(
        self,
        analyst: ProviderAnalystService,
        conversation_id: UUID,
        repair_id: UUID,
        trace: UUID,
    ) -> None:
        """A repair Turn that cannot be admitted must not leave the conversation blocked."""
        try:
            with analyst.repository.transaction():
                conversation = analyst.repository.get(conversation_id)
                turn = analyst.repository.turn(conversation_id, repair_id)
                if turn.status != "accepted":
                    return
                analyst.analyst.cancel(
                    conversation,
                    repair_id,
                    AnalystCancellationRequest(
                        expected_conversation_revision=conversation.revision,
                        expected_turn_revision=turn.revision,
                    ),
                    trace,
                )
        except Exception:  # noqa: BLE001 -- the original failure stays authoritative
            return

    def _analyst_repair(
        self,
        analyst: ProviderAnalystService,
        conversation_id: UUID,
        turn_id: UUID,
        trace: UUID,
    ) -> UUID | None:
        """Return a new repair Turn id when the failed proposal looks model-repairable."""
        try:
            with analyst.repository.transaction():
                conversation = analyst.repository.get(conversation_id)
                turn = analyst.repository.turn(conversation_id, turn_id)
                if (
                    not isinstance(turn, ProviderAnalystTurn)
                    or turn.status != "failed"
                    or turn.failure is None
                ):
                    return None
                if turn.failure.code == "analyst_output_truncated":
                    return None
                if turn.request.idempotency_key.startswith("analyst-repair:"):
                    return None
                AnalystWorkerAuthority(
                    analyst.analyst,
                    self.access.repository,
                    self.access.directory,
                    self.access.authorization,
                    environment=self.access.environment,
                ).authorize_propose(conversation, trace)
                business = analyst.modeling.get(conversation.business_id)
                repair = analyst.analyst.send(
                    conversation,
                    AnalystMessageRequest(
                        expected_conversation_revision=conversation.revision,
                        expected_business_revision=business.revision,
                        idempotency_key=f"analyst-repair:{turn_id}",
                        text="按以上问题修正后重新生成",
                    ),
                    trace,
                )
                return repair.id
        except Exception:
            # A repair that cannot be queued must not mask the original failure.
            return None
