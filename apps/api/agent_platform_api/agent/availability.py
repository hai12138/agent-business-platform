"""Current TEST deployment admission; historical testers never delegate their authority."""

from datetime import UTC, datetime
from uuid import UUID

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.events.context import event_context

from .availability_domain import (
    AgentAvailabilityRepository,
    AgentRuntimeAvailabilityState,
    AgentRuntimeDeployRequest,
    AgentRuntimeDisableRequest,
)
from .domain import AssembledCapability
from .entry import AgentRuntimeAdministration
from .entry_domain import AgentRuntimeConfiguration
from .errors import AgentError
from .invocation_domain import AgentInvocationRepository
from .knowledge import AgentKnowledge
from .model_policy import AgentTestModelPolicies
from .model_selection import agent_policy_reference
from .publication import BusinessPublicationService
from .runtime_evidence_domain import (
    AgentRuntimeEvidenceRepository,
    AgentRuntimeTestClaim,
    AgentRuntimeTestResult,
)


class AgentRuntimeAvailability:
    def __init__(
        self,
        repository: AgentAvailabilityRepository,
        administration: AgentRuntimeAdministration,
        evidence: AgentRuntimeEvidenceRepository,
        invocations: AgentInvocationRepository,
        publications: BusinessPublicationService,
        model_policies: AgentTestModelPolicies,
        *,
        knowledge: AgentKnowledge | None = None,
    ) -> None:
        self.repository, self.administration = repository, administration
        self.evidence, self.invocations = evidence, invocations
        self.publications, self.model_policies = publications, model_policies
        self.knowledge = knowledge

    def read(
        self, configuration_id: UUID, *, subject: Subject, trace_id: UUID
    ) -> AgentRuntimeAvailabilityState | None:
        """Authorized persisted facts; enabled history alone is not current entry admission."""
        with self.repository.transaction():
            self.administration.read(configuration_id, subject=subject, trace_id=trace_id)
            return self.repository.find(configuration_id)

    def deploy(
        self,
        configuration_id: UUID,
        request: AgentRuntimeDeployRequest,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> AgentRuntimeAvailabilityState:
        request = AgentRuntimeDeployRequest.model_validate(request.model_dump(mode="json"))
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.repository.transaction(),
        ):
            config = self.administration.repository.get(configuration_id)
            self.administration.authority.require_platform(
                subject, "agent_test_runtime", "deploy", config.agent_version_id, trace_id
            )
            if config.revision != request.expected_configuration_revision:
                raise AgentError("agent_runtime_revision_conflict")
            previous = self.repository.find(configuration_id)
            if request.expected_availability_revision != (previous.revision if previous else 0):
                raise AgentError("agent_availability_revision_conflict")
            claim, result = self._matching(config, request.result_id)
            version = self.administration.agents.version(config.agent_id, config.agent_version_id)
            if version.configuration.extra_knowledge:
                assert self.knowledge is not None
                self.knowledge.validate(
                    version.configuration.extra_knowledge, subject=subject, trace_id=trace_id
                )
            state = AgentRuntimeAvailabilityState(
                configuration_id=config.id,
                configuration_revision=config.revision,
                configuration_digest=config.digest,
                agent_id=config.agent_id,
                agent_version_id=config.agent_version_id,
                agent_hash=config.agent_hash,
                claim_id=claim.id,
                claim_hash=claim.integrity_hash,
                result_id=result.id,
                result_hash=result.integrity_hash,
                model_evidence_hash=claim.model_evidence_hash,
                capabilities=claim.capabilities,
                revision=request.expected_availability_revision + 1,
                actor_id=subject.id,
                trace_id=trace_id,
                changed_at=datetime.now(UTC),
                integrity_hash="0" * 64,
            )
            state = state.model_copy(
                update={"integrity_hash": snapshot_hash(state.model_dump(mode="json"))}
            )
            self.repository.save(state, request.expected_availability_revision)
            return state

    def disable(
        self,
        configuration_id: UUID,
        request: AgentRuntimeDisableRequest,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> AgentRuntimeAvailabilityState:
        request = AgentRuntimeDisableRequest.model_validate(request.model_dump(mode="json"))
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.repository.transaction(),
        ):
            config = self.administration.repository.get(configuration_id)
            self.administration.authority.require_platform(
                subject, "agent_test_runtime", "disable", config.agent_version_id, trace_id
            )
            previous = self.repository.find(configuration_id)
            if previous is None:
                raise AgentError("agent_availability_not_found")
            if request.expected_availability_revision != previous.revision:
                raise AgentError("agent_availability_revision_conflict")
            if not previous.enabled:
                return previous
            # Closing admission must remain possible when configuration or dependencies changed.
            # Keep the former deployment's exact sources without testing or resolving them again.
            disabled = previous.model_copy(
                update={
                    "enabled": False,
                    "revision": previous.revision + 1,
                    "actor_id": subject.id,
                    "trace_id": trace_id,
                    "changed_at": datetime.now(UTC),
                }
            )
            disabled = disabled.model_copy(
                update={"integrity_hash": snapshot_hash(disabled.model_dump(mode="json"))}
            )
            self.repository.save(disabled, previous.revision)
            return disabled

    def require(self, configuration: AgentRuntimeConfiguration) -> None:
        """Trusted entry port: no tester replay admission or receipt contents reach the caller."""
        with self.repository.transaction():
            current = self.administration.repository.get(configuration.id)
            state = self.repository.find(configuration.id)
            if (
                current != configuration
                or state is None
                or not state.enabled
                or (state.configuration_revision, state.configuration_digest)
                != (current.revision, current.digest)
            ):
                raise AccessDeniedError()
            claim, result = self._matching(current, state.result_id)
            if (
                (state.agent_id, state.agent_version_id, state.agent_hash)
                != (current.agent_id, current.agent_version_id, current.agent_hash)
                or (state.claim_id, state.claim_hash) != (claim.id, claim.integrity_hash)
                or state.result_hash != result.integrity_hash
                or state.model_evidence_hash != claim.model_evidence_hash
                or state.capabilities != claim.capabilities
            ):
                raise AgentError("agent_availability_source_mismatch")

    def _matching(
        self, config: AgentRuntimeConfiguration, result_id: UUID
    ) -> tuple[AgentRuntimeTestClaim, AgentRuntimeTestResult]:
        result = self.evidence.result_by_id(result_id)
        claim = self.evidence.claim(result.claim_id)
        version = self.administration.agents.version(config.agent_id, config.agent_version_id)
        if (
            (claim.configuration_id, claim.configuration_revision, claim.configuration_digest)
            != (config.id, config.revision, config.digest)
            or (claim.agent_id, claim.agent_version_id, claim.agent_hash)
            != (config.agent_id, config.agent_version_id, config.agent_hash)
            or version.integrity_hash != config.agent_hash
            or claim.capabilities != version.capabilities
            or not version.capabilities
            or tuple(item.publication_id for item in version.capabilities)
            != version.configuration.publication_ids
            or claim.environment != config.environment
            or result.claim_hash != claim.integrity_hash
            or result.model_evidence_hash != claim.model_evidence_hash
            or result.coverage.capability not in claim.capabilities
            or result.coverage.channel != claim.channel
            or claim.channel not in config.policy.channels
        ):
            raise AgentError("agent_availability_source_mismatch")
        # Current Human knowledge authority is checked by AgentEntryService on every entry.
        # Deployment checks its own actor above; availability metadata grants no source access.
        if version.configuration.extra_knowledge and self.knowledge is None:
            raise AgentError("agent_knowledge_policy_unresolved")
        model = self.model_policies.resolve(
            agent_policy_reference(version.configuration),
            pool="agent_runtime",
            task="intent_classification",
            environment=config.environment,
        )
        if model.evidence != claim.model_evidence:
            raise AgentError("agent_availability_source_mismatch")
        # Full current dependency validation is distinct from selected_query execution coverage.
        for reference in version.capabilities:
            candidate = self.publications.resolve_available(reference.publication_id)
            mapping = candidate.mapping
            current = AssembledCapability(
                publication_id=reference.publication_id,
                candidate_id=candidate.id,
                digest=candidate.digest,
                business_id=mapping.business_id,
                business_version_id=mapping.business_version_id,
                business_hash=candidate.business_hash,
                capability_id=mapping.capability_id,
                capability_version=candidate.declaration.version,
            )
            if current != reference:
                raise AgentError("agent_availability_source_mismatch")
        attempt = self.evidence.attempt(claim.id)
        dispatch = self.evidence.dispatch(claim.id)
        invocation = self.invocations.get(result.invocation_id)
        receipt = self.invocations.receipt(invocation.id)
        if (
            attempt is None
            or dispatch is None
            or receipt is None
            or (attempt.id, attempt.claim_hash) != (result.attempt_id, claim.integrity_hash)
            or (attempt.conversation_id, attempt.turn_id)
            != (result.conversation_id, result.turn_id)
            or (dispatch.attempt_id, dispatch.invocation_id, dispatch.invocation_hash)
            != (attempt.id, invocation.id, invocation.integrity_hash)
            or result.invocation_hash != invocation.integrity_hash
            or (invocation.conversation_id, invocation.turn_id)
            != (result.conversation_id, result.turn_id)
            or (invocation.response_id, invocation.response_hash)
            != (result.response_id, result.response_hash)
            or (invocation.agent_version_id, invocation.agent_hash)
            != (claim.agent_version_id, claim.agent_hash)
            or invocation.capability != result.coverage.capability
            or invocation.execution_id != result.execution_id
            or (receipt.result_ref, snapshot_hash(receipt.model_dump(mode="json")))
            != (result.receipt_ref, result.receipt_hash)
            or any(
                (actor, trace) != (claim.actor_id, claim.trace_id)
                for actor, trace in (
                    (attempt.actor_id, attempt.trace_id),
                    (dispatch.actor_id, dispatch.trace_id),
                    (result.actor_id, result.trace_id),
                    (invocation.owner_id, invocation.trace_id),
                )
            )
        ):
            raise AgentError("agent_availability_source_mismatch")
        return claim, result
