import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from pydantic import JsonValue, SecretStr, TypeAdapter, ValidationError

from agent_platform_api.agent.failure_diagnosis_domain import FailureDiagnosisOutput
from agent_platform_api.agent.instruction_repair_domain import InstructionRepairOutput
from agent_platform_api.agent.router import IntentClassification
from agent_platform_api.agent.routing_case_domain import RoutingCaseOutput
from agent_platform_api.analyst.domain import ProviderAnalystOutcome, Questions
from agent_platform_api.analytics.model_output import AnalyticsModelOutput
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import (
    AuthorizationContext,
    PermissionDomain,
    ResourceFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.repository import PolicySnapshot
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.capability.egress import (
    AnalystEgressRequest,
    EgressService,
    TestEgressRequest,
    decide_analyst_egress,
)
from agent_platform_api.dataqa.model_output import DataQaModelOutput
from agent_platform_api.datasets.model_output import DatasetAnalysisOutput
from agent_platform_api.events.context import event_context
from agent_platform_api.model_credentials.domain import CredentialError
from agent_platform_api.model_credentials.service import ModelCredentialService
from agent_platform_api.model_governance.domain import ModelConfiguration, PolicyConfiguration
from agent_platform_api.model_governance.execution import resolve_policy
from agent_platform_api.persistence.connection import require_standalone_dispatch
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository
from agent_platform_api.persistence.model_governance_repository import (
    PostgresModelGovernanceRepository,
)
from agent_platform_api.provider_boundary import (
    AGENT_INTENT_EXECUTION_PROFILE,
    AGENT_SESSION_EXECUTION_PROFILE,
    ANALYST_CHAT_ROUTE_EXECUTION_PROFILE,
    ANALYST_EXECUTION_PROFILE,
    ANALYTICS_MODEL_EXECUTION_PROFILE,
    DATAQA_MODEL_EXECUTION_PROFILE,
    DATASET_ANALYSIS_EXECUTION_PROFILE,
    FAILURE_DIAGNOSIS_EXECUTION_PROFILE,
    INSTRUCTION_REPAIR_EXECUTION_PROFILE,
    ROUTING_CASE_EXECUTION_PROFILE,
    ProviderBoundaryError,
    chat_options,
)

from .configuration_binding import ConfigurationBindings
from .domain import (
    CONNECTION_PROBE,
    OUTPUT_FAILURE_CODES,
    PRE_SEND_FAILURE_CODES,
    ExecutionError,
    ProviderAdmission,
    ProviderClaim,
    ProviderCompletion,
    ProviderResultRejected,
    diagnostic_of,
    failure_code_of,
)
from .location import effective_location
from .observer import (
    FailureClass,
    ObservedCall,
    ProviderObserver,
    ProviderStage,
    exception_class,
    observing,
)
from .policy_limits import PolicyUsageRepository
from .repository import ProviderExecutionRepository
from .transport import ClaimExecutionTransport, ExecutionTransport


@dataclass(frozen=True, repr=False)
class ProviderOutcome:
    receipt: ProviderCompletion
    output: JsonValue


def egress_denied(code: str) -> ExecutionError:
    """The refusal plus the egress decision's finite code, for logs only."""
    error = ExecutionError("provider_egress_denied")
    error.egress_code = code  # type: ignore[attr-defined]
    return error


class ProviderExecutionService:
    """Opt-in TEST execution. Configuration alone never creates approval or grants."""

    def __init__(
        self,
        repository: ProviderExecutionRepository,
        credentials: ModelCredentialService,
        access: AccessApplication,
        metadata: PostgresModelGovernanceRepository,
        egress: PostgresEgressRepository,
        *,
        admitted_ids: frozenset[UUID] = frozenset(),
        transport: ExecutionTransport | ClaimExecutionTransport | None = None,
        configuration_bindings: ConfigurationBindings | None = None,
        observer: ProviderObserver | None = None,
        policy_usage: PolicyUsageRepository | None = None,
    ) -> None:
        self.repository, self.credentials, self.access = repository, credentials, access
        self.configuration_bindings = configuration_bindings
        self._observer = observer
        self.policy_usage = policy_usage
        self.metadata, self.egress, self.admitted_ids, self.transport = (
            metadata,
            egress,
            admitted_ids,
            transport,
        )

    def _current_platform(
        self,
        admission: ProviderAdmission,
        subject: Subject,
        trace: UUID,
        *,
        connection_test: bool = False,
    ) -> PolicySnapshot:
        """Current common checks; a read-only candidate does not authorize dispatch."""
        analyst_profile = admission.configuration.execution_profile in (
            ANALYST_EXECUTION_PROFILE,
            ANALYST_CHAT_ROUTE_EXECUTION_PROFILE,
        )
        agent_profile = admission.configuration.execution_profile in (
            AGENT_INTENT_EXECUTION_PROFILE,
            AGENT_SESSION_EXECUTION_PROFILE,
        )
        routing_profile = (
            admission.configuration.execution_profile == ROUTING_CASE_EXECUTION_PROFILE
        )
        repair_profile = (
            admission.configuration.execution_profile == INSTRUCTION_REPAIR_EXECUTION_PROFILE
        )
        diagnosis_profile = (
            admission.configuration.execution_profile == FAILURE_DIAGNOSIS_EXECUTION_PROFILE
        )
        analytics_profile = admission.configuration.execution_profile in (
            ANALYTICS_MODEL_EXECUTION_PROFILE,
            DATASET_ANALYSIS_EXECUTION_PROFILE,
            DATAQA_MODEL_EXECUTION_PROFILE,
        )
        if (
            analyst_profile
            or agent_profile
            or routing_profile
            or repair_profile
            or diagnosis_profile
            or analytics_profile
        ) and (connection_test):
            raise ExecutionError("provider_workload_mismatch")
        if (
            admission.id not in self.admitted_ids
            or subject.kind is not SubjectKind.HUMAN
            or admission.expires_at <= datetime.now(UTC)
            or self.repository.revoked(admission.id)
        ):
            raise ExecutionError("provider_admission_unavailable")
        self.credentials.use_binding(
            admission.registry_id,
            admission.registry_revision,
            admission.credential_generation,
            subject,
            trace,
            connection_test=connection_test,
        )
        registry = self.metadata.get("registry", admission.registry_id)
        internal = (
            self.configuration_bindings.read(admission.policy_id)
            if self.configuration_bindings and not agent_profile
            else None
        )
        policy = internal or self.metadata.get(
            "policy",
            admission.policy_id,
            admission.policy_revision if agent_profile and self.policy_usage is not None else None,
        )
        config, selected = registry.configuration, policy.configuration
        openai = admission.configuration.openai_compatible
        accepted_types = (
            ("Chat", "Embedding", "Vision", "Reranker")
            if admission.configuration.protocol == "dashscope-compatible/1"
            else (openai.model_type, *(("Vision",) if openai.model_type == "Chat" else ()))
            if admission.configuration.protocol == "openai-compatible/1" and openai is not None
            else ("Chat",)
        )
        if (
            not isinstance(config, ModelConfiguration)
            or not isinstance(selected, PolicyConfiguration)
            or registry.disabled
            or policy.disabled
            or config.environment != "TEST"
            or (
                policy.selected_revision
                if agent_profile and self.policy_usage is not None
                else policy.revision
            )
            != admission.policy_revision
            or selected.environment != "TEST"
            or config.endpoint != admission.configuration.endpoint
            or config.provider != admission.provider_name
            or config.model_id != admission.model_name
            or config.type not in accepted_types
            or selected.data_location != effective_location(config.endpoint, config.location)
        ):
            raise ExecutionError("provider_policy_unqualified")
        if agent_profile:
            self._agent_policy(admission, selected)
        elif (
            selected.pool != "platform_ai"
            or selected.scope != "platform"
            or selected.bindings.get("business_modeling") != admission.configuration.evidence.model
        ):
            raise ExecutionError("provider_policy_unqualified")
        snapshot = self.access.repository.policy_snapshot()
        if not snapshot.initialized:
            raise AccessDeniedError()
        decision = self.access.authorization.authorize(
            AuthorizationContext(
                self.access.directory.principal(subject),
                "read",
                ResourceFacts(
                    "model_registry" if internal else "model_policy",
                    PermissionDomain.PLATFORM,
                    registry.id if internal else policy.id,
                    "TEST",
                ),
            ),
            snapshot.policies,
            policy_version=snapshot.version,
            trace_id=str(trace),
        )
        self.access.repository.append_audit(decision)
        if not decision.allowed:
            raise AccessDeniedError(decision)
        if internal and not analyst_profile:
            # A per-model selection never relaxes an existing platform ceiling/locality rule.
            identities = self.metadata.ids("policy", 101, 0)
            if len(identities) > 100:
                raise ExecutionError("provider_policy_unqualified")
            for identity in identities:
                current = self.metadata.get("policy", identity)
                limits = current.configuration
                if (
                    isinstance(limits, PolicyConfiguration)
                    and limits.scope == "platform"
                    and limits.pool == "platform_ai"
                    and limits.environment == "TEST"
                ):
                    if current.disabled or limits.data_location != effective_location(
                        config.endpoint, config.location
                    ):
                        raise ExecutionError("provider_policy_unqualified")
        return snapshot

    def _agent_policy(self, admission: ProviderAdmission, selected: PolicyConfiguration) -> None:
        """Exact Agent policy and platform parent identity; policy limits are not enforced."""
        if self.policy_usage is not None:
            effective = resolve_policy(
                self.metadata, admission.configuration.evidence.policy, "fast"
            )
            if (
                effective.model != admission.configuration.evidence.model
                or effective.policy.configuration.scope != "agent"
                or effective.policy.configuration.pool != "agent_runtime"
                or effective.policy.configuration.environment != "TEST"
            ):
                raise ExecutionError("provider_policy_unqualified")
            return
        parent_reference = selected.parent_policy
        if (
            selected.scope != "agent"
            or selected.pool != "agent_runtime"
            or selected.bindings.get("fast") != admission.configuration.evidence.model
            or parent_reference is None
        ):
            raise ExecutionError("provider_policy_unqualified")
        parent = self.metadata.get("policy", parent_reference.resource_id)
        inherited = parent.configuration
        if (
            parent.disabled
            or str(parent.revision) != parent_reference.version
            or not isinstance(inherited, PolicyConfiguration)
            or inherited.scope != "platform"
            or inherited.pool != "agent_runtime"
            or inherited.environment != "TEST"
            or inherited.data_location != selected.data_location
        ):
            raise ExecutionError("provider_policy_unqualified")

    def _business_preflight(
        self, admission: ProviderAdmission, subject: Subject, trace: UUID
    ) -> None:
        self._current_platform(admission, subject, trace)
        # This decision checks only platform Public egress. A concrete
        # Business still needs its independent decide_analyst_egress below.
        result = EgressService().decide_test(
            TestEgressRequest(
                destination_id=admission.configuration.evidence.destination.resource_id,
                classifications=("Public",),
            ),
            self.egress.policies(),
        )
        if not result.allowed:
            raise egress_denied(result.code)

    def _current(
        self,
        admission: ProviderAdmission,
        subject: Subject,
        trace: UUID,
        source: Literal[
            "connection_test",
            "analyst_job",
            "agent_intent",
            "routing_case_generation",
            "agent_instruction_repair",
            "routing_failure_diagnosis",
            "process_analytics_model",
            "dataset_analysis",
            "dataqa_model",
            "agent_session_step",
        ],
        business: UUID | None,
    ) -> tuple[tuple[UUID, int], ...]:
        if (
            (source == "agent_intent")
            != (admission.configuration.execution_profile == AGENT_INTENT_EXECUTION_PROFILE)
            or (source == "routing_case_generation")
            != (admission.configuration.execution_profile == ROUTING_CASE_EXECUTION_PROFILE)
            or (source == "agent_instruction_repair")
            != (admission.configuration.execution_profile == INSTRUCTION_REPAIR_EXECUTION_PROFILE)
            or (source == "routing_failure_diagnosis")
            != (admission.configuration.execution_profile == FAILURE_DIAGNOSIS_EXECUTION_PROFILE)
            or (source == "process_analytics_model")
            != (admission.configuration.execution_profile == ANALYTICS_MODEL_EXECUTION_PROFILE)
            or (source == "dataset_analysis")
            != (admission.configuration.execution_profile == DATASET_ANALYSIS_EXECUTION_PROFILE)
            or (source == "dataqa_model")
            != (admission.configuration.execution_profile == DATAQA_MODEL_EXECUTION_PROFILE)
            or (source == "agent_session_step")
            != (admission.configuration.execution_profile == AGENT_SESSION_EXECUTION_PROFILE)
        ):
            raise ExecutionError("provider_workload_mismatch")
        snapshot = self._current_platform(
            admission, subject, trace, connection_test=source == "connection_test"
        )
        if source == "analyst_job":
            if business is None or business != admission.business_id:
                raise ExecutionError("provider_business_unapproved")
            resource = self.access.directory.resource("business_definition", business, "TEST")
            if resource.owner != subject:
                raise AccessDeniedError()
            decision = self.access.authorization.authorize(
                AuthorizationContext(self.access.directory.principal(subject), "propose", resource),
                snapshot.policies,
                policy_version=snapshot.version,
                trace_id=str(trace),
            )
            self.access.repository.append_audit(decision)
            if not decision.allowed:
                raise AccessDeniedError(decision)
        policies = self.egress.policies()
        destination = admission.configuration.evidence.destination.resource_id
        if source in (
            "connection_test",
            "agent_intent",
            "routing_case_generation",
            "agent_instruction_repair",
            "routing_failure_diagnosis",
            "process_analytics_model",
            "dataset_analysis",
            "dataqa_model",
            "agent_session_step",
        ):
            # Agent intent and routing-case content is limited to platform-scope Public TEST egress.
            if business is not None:
                raise ExecutionError("provider_workload_mismatch")
            result = EgressService().decide_test(
                TestEgressRequest(destination_id=destination, classifications=("Public",)), policies
            )
        else:
            if business is None:
                raise ExecutionError("provider_workload_mismatch")
            result = decide_analyst_egress(
                AnalystEgressRequest(
                    business_id=business, destination_id=destination, classifications=("Public",)
                ),
                policies,
                business_optional=True,
            )
        if not result.allowed:
            raise egress_denied(result.code)
        return result.policy_revisions

    def execute(
        self,
        admission_id: UUID,
        source: Literal[
            "connection_test",
            "analyst_job",
            "agent_intent",
            "routing_case_generation",
            "agent_instruction_repair",
            "routing_failure_diagnosis",
            "process_analytics_model",
            "dataset_analysis",
            "dataqa_model",
            "agent_session_step",
        ],
        source_id: UUID,
        context: JsonValue,
        *,
        subject: Subject,
        trace: UUID,
        business_id: UUID | None = None,
        eligibility: Callable[[], bool] | None = None,
        requested_by: UUID | None = None,
    ) -> ProviderOutcome:
        require_standalone_dispatch()
        if self.transport is None:
            raise ExecutionError("provider_unconfigured")
        context = TypeAdapter(JsonValue).validate_python(context)
        if not isinstance(context, dict):
            raise ExecutionError("provider_context_invalid")
        if source == "connection_test" and context != CONNECTION_PROBE:
            raise ExecutionError("provider_context_unapproved")
        digest = snapshot_hash(context)
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace),
            self.repository.transaction(),
        ):
            admission = self.repository.admission(admission_id)
            if admission is None:
                raise ExecutionError("provider_admission_unavailable")
            if source == "analyst_job" and digest != admission.approved_context_hash:
                raise ExecutionError("provider_context_unapproved")
            if eligibility is not None and not eligibility():
                raise ProviderResultRejected("provider_selection_unavailable")
            revisions = self._current(admission, subject, trace, source, business_id)
            if (
                len(json.dumps(context, ensure_ascii=False, allow_nan=False).encode())
                > admission.configuration.max_input_bytes
            ):
                raise ExecutionError("provider_input_limit_exceeded")
            claim = ProviderClaim(
                id=source_id,
                source_id=source_id,
                source=source,
                admission_id=admission.id,
                owner_id=admission.owner_id,
                requested_by=subject.id if requested_by is None else requested_by,
                business_id=business_id,
                context_hash=digest,
                evidence_hash=snapshot_hash(
                    admission.configuration.evidence.model_dump(mode="json")
                ),
                reserved_minor_units=admission.configuration.max_cost_minor_units,
                egress_revisions=revisions,
                created_at=datetime.now(UTC),
                trace_id=trace,
            )
            if source in ("agent_intent", "agent_session_step") and self.policy_usage is not None:
                # This transaction holds the same platform latch used by reserve().
                # An existing claim is never a second request, even after a policy change.
                if self.repository.claim(claim.id) is not None:
                    raise ExecutionError("provider_already_claimed")
            if not self.repository.reserve(claim):
                raise ExecutionError("provider_already_claimed")

        # Only this successful committed insertion may proceed. Lost process => reserved unknown.
        observation = ObservedCall(self._observer, claim.id, admission.id, trace)
        observation.emit(ProviderStage.DISPATCH_ENTERED)
        eligibility_rejected = False
        callback_timed_out = False

        def current_workload() -> None:
            if eligibility is not None and not eligibility():
                raise ProviderResultRejected("provider_selection_unavailable")
            if not self.repository.workload_current(claim, admission):
                raise ExecutionError("provider_workload_unavailable")

        def resolve() -> SecretStr:
            nonlocal eligibility_rejected, callback_timed_out
            try:
                with self.repository.transaction():
                    self._current(admission, subject, trace, source, business_id)
                    current_workload()
                    return self.credentials.resolve_for_use(
                        admission.registry_id,
                        admission.registry_revision,
                        admission.credential_generation,
                        subject,
                        trace,
                        connection_test=source == "connection_test",
                    )
            except Exception as error:
                callback_timed_out |= isinstance(error, TimeoutError)
                observation.fail(
                    ProviderStage.CREDENTIAL_RESOLUTION_FAILED,
                    exception_class(ProviderStage.CREDENTIAL_RESOLUTION_FAILED, error),
                )
                eligibility_rejected = True
                raise ProviderBoundaryError("provider_credential_unavailable") from None

        def cancelled() -> bool:
            nonlocal eligibility_rejected, callback_timed_out
            # This transaction's successful authorization/workload read is the
            # dispatch eligibility check. Its exit and a later socket write are not
            # atomic: revocation after this check can race with an in-flight send.
            # Persist accounting regardless; the separate post-receipt check below
            # prevents a then-revoked caller from applying the returned output.
            try:
                with self.repository.transaction():
                    self._current(admission, subject, trace, source, business_id)
                    current_workload()
                return False
            except Exception as error:
                callback_timed_out |= isinstance(error, TimeoutError)
                observation.fail(
                    ProviderStage.CURRENT_STATE_FAILED,
                    exception_class(ProviderStage.CURRENT_STATE_FAILED, error),
                )
                eligibility_rejected = True
                return True

        try:
            with observing(observation):
                if isinstance(self.transport, ClaimExecutionTransport):
                    result = self.transport.run_claim(claim, admission, context, resolve, cancelled)
                else:
                    result = self.transport.run(admission, context, resolve, cancelled)
            if result.content_kind == "connection_probe":
                if (
                    source != "connection_test"
                    or not isinstance(result.output, str)
                    or not result.output.strip()
                    or len(result.output.encode("utf-8")) > admission.configuration.max_output_bytes
                ):
                    raise ProviderBoundaryError("provider_response_unproven", outcome_unknown=True)
                output: JsonValue = result.output
            elif result.content_kind == "analyst" and source not in (
                "agent_intent",
                "routing_case_generation",
                "agent_instruction_repair",
                "routing_failure_diagnosis",
                "process_analytics_model",
                "dataset_analysis",
                "dataqa_model",
                "agent_session_step",
            ):
                validated: ProviderAnalystOutcome = TypeAdapter(
                    ProviderAnalystOutcome
                ).validate_python(result.output)
                output = validated.model_dump(mode="json")
            elif result.content_kind == "analyst_route" and source == "analyst_job":
                if (
                    admission.configuration.execution_profile
                    != ANALYST_CHAT_ROUTE_EXECUTION_PROFILE
                    or not isinstance(result.output, dict)
                ):
                    raise ProviderBoundaryError("provider_response_unproven", outcome_unknown=True)
                if result.output.get("kind") == "questions":
                    output = Questions.model_validate(result.output).model_dump(mode="json")
                elif result.output == {"kind": "analyze"}:
                    output = {"kind": "analyze"}
                else:
                    raise ProviderBoundaryError("provider_response_unproven", outcome_unknown=True)
            elif result.content_kind == "agent_session_step" and source == "agent_session_step":
                if not isinstance(result.output, dict):
                    raise ProviderBoundaryError("provider_response_unproven", outcome_unknown=True)
                output = result.output
            elif result.content_kind == "agent_intent" and source == "agent_intent":
                output = IntentClassification.model_validate(result.output).model_dump(mode="json")
            elif (
                result.content_kind == "routing_case_generation"
                and source == "routing_case_generation"
            ):
                output = RoutingCaseOutput.model_validate(result.output).model_dump(mode="json")
            elif (
                result.content_kind == "instruction_repair" and source == "agent_instruction_repair"
            ):
                output = InstructionRepairOutput.model_validate(result.output).model_dump(
                    mode="json"
                )
            elif result.content_kind == "analytics_model" and source == "process_analytics_model":
                output = AnalyticsModelOutput.model_validate(result.output).model_dump(mode="json")
            elif result.content_kind == "dataqa_model" and source == "dataqa_model":
                output = DataQaModelOutput.model_validate(result.output).model_dump(mode="json")
            elif result.content_kind == "dataset_analysis" and source == "dataset_analysis":
                output = DatasetAnalysisOutput.model_validate(result.output).model_dump(mode="json")
            elif (
                result.content_kind == "failure_diagnosis" and source == "routing_failure_diagnosis"
            ):
                output = FailureDiagnosisOutput.model_validate(result.output).model_dump(
                    mode="json", by_alias=True
                )
            else:
                raise ProviderBoundaryError("provider_response_unproven", outcome_unknown=True)
            observation.emit(ProviderStage.RESPONSE_VALIDATED)
            receipt = ProviderCompletion(
                claim_id=claim.id,
                status="passed",
                evidence_kind=self.transport.evidence_kind,
                cost_minor_units=result.cost_minor_units
                if admission.configuration.protocol == "deepseek-chat/1"
                or (
                    admission.configuration.protocol == "openai-compatible/1"
                    and chat_options(admission.configuration) is not None
                )
                else claim.reserved_minor_units,
                input_tokens=result.input_tokens,
                output_tokens=result.output_tokens,
                output_hash=snapshot_hash({"output": output}),
                completed_at=datetime.now(UTC),
                trace_id=trace,
                measured_dimensions=result.measured_dimensions,
            )
        except Exception as error:
            stage = (
                ProviderStage.VALIDATION_FAILED
                if isinstance(error, ValidationError)
                else ProviderStage.DISPATCH_FAILED
            )
            observation.fail(stage, exception_class(stage, error))
            status: Literal["unknown", "blocked"] = (
                "blocked"
                if isinstance(error, ExecutionError)
                or isinstance(error, ProviderBoundaryError)
                and not error.outcome_unknown
                else "unknown"
            )
            receipt = ProviderCompletion(
                claim_id=claim.id,
                status=status,
                evidence_kind=None,
                cost_minor_units=None,
                input_tokens=None,
                output_tokens=None,
                output_hash=None,
                completed_at=datetime.now(UTC),
                trace_id=trace,
                diagnostic_code=diagnostic_of(error, status, callback_timed_out),
                failure_code=failure_code_of(error),
                failure_detail=(str(getattr(error, "detail", "")) or None),
            )
            self._complete_observed(receipt, observation)
            if not eligibility_rejected:
                try:
                    with self.repository.transaction():
                        self._current(admission, subject, trace, source, business_id)
                        current_workload()
                except Exception:
                    eligibility_rejected = True
            if eligibility_rejected:
                # Preserve unknown accounting after send, without inventing model failure.
                raise ProviderResultRejected("provider_current_state_rejected") from None
            code = failure_code_of(error)
            raise ExecutionError(
                code
                if code in OUTPUT_FAILURE_CODES or code in PRE_SEND_FAILURE_CODES
                else "provider_call_" + status
            ) from None
        self._complete_observed(receipt, observation)
        try:
            with self.repository.transaction():
                self._current(admission, subject, trace, source, business_id)
                current_workload()
        except AccessDeniedError:
            raise
        except Exception as error:
            code = (
                str(error)
                if isinstance(error, (ExecutionError, CredentialError))
                else "provider_result_unavailable"
            )
            raise ProviderResultRejected(code) from None
        return ProviderOutcome(receipt, output)

    def _complete_observed(self, receipt: ProviderCompletion, observation: ObservedCall) -> None:
        try:
            self.repository.complete(receipt)
        except Exception:
            observation.emit(ProviderStage.RECEIPT_WRITE_FAILED, FailureClass.STORAGE_ERROR)
            raise
        observation.emit(ProviderStage.RECEIPT_COMMITTED)

    def require_current_result(self, claim_id: UUID, subject: Subject, trace: UUID) -> None:
        """Recheck immediately in the consuming transaction; no request or secret resolution."""
        claim = self.repository.claim(claim_id)
        admission = None if claim is None else self.repository.admission(claim.admission_id)
        if claim is None or admission is None:
            raise ProviderResultRejected("provider_workload_unavailable")
        self._current(admission, subject, trace, claim.source, claim.business_id)
        if not self.repository.workload_current(claim, admission):
            raise ProviderResultRejected("provider_workload_unavailable")
