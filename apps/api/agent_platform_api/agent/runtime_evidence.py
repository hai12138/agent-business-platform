"""Independently authorized, exact-source TEST claims; no model IO or runtime activation."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.events.context import event_context

from .domain import AssembledCapability
from .entry import AgentEntryService
from .errors import AgentError
from .knowledge import AgentKnowledge
from .model_policy import AgentTestModelPolicies
from .model_selection import agent_policy_reference
from .publication import BusinessPublicationService
from .runtime_evidence_domain import (
    AgentRuntimeEvidenceRepository,
    AgentRuntimeTestClaim,
    AgentRuntimeTestRequest,
)


class AgentRuntimeTesting:
    def __init__(
        self,
        repository: AgentRuntimeEvidenceRepository,
        entry: AgentEntryService,
        publications: BusinessPublicationService,
        model_policies: AgentTestModelPolicies,
        *,
        knowledge: AgentKnowledge | None = None,
    ) -> None:
        self.repository, self.entry = repository, entry
        self.publications = publications
        self.knowledge = knowledge
        self.model_policies = model_policies.with_knowledge(knowledge)

    def request(
        self,
        configuration_id: UUID,
        request: AgentRuntimeTestRequest,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> AgentRuntimeTestClaim:
        request = AgentRuntimeTestRequest.model_validate(request.model_dump(mode="json"))
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.repository.transaction(),
        ):
            # Admission, current source resolution and dependency validation precede replay.
            admitted = self.entry.require_test_entry(
                configuration_id, request.channel, subject=subject, trace_id=trace_id
            )
            configuration, version = admitted.configuration, admitted.version
            if request.expected_configuration_revision != configuration.revision:
                raise AgentError("agent_runtime_revision_conflict")
            if version.configuration.extra_knowledge:
                if self.knowledge is None:
                    raise AgentError("agent_knowledge_policy_unresolved")
                self.knowledge.validate(
                    version.configuration.extra_knowledge, subject=subject, trace_id=trace_id
                )
            model = self.model_policies.resolve(
                agent_policy_reference(version.configuration),
                pool="agent_runtime",
                task="intent_classification",
                environment=configuration.environment,
            )
            if (
                not version.capabilities
                or tuple(item.publication_id for item in version.capabilities)
                != version.configuration.publication_ids
            ):
                raise AgentError("agent_runtime_test_source_mismatch")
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
                    raise AgentError("agent_runtime_test_source_mismatch")
            evidence = model.evidence
            previous = self.repository.existing(
                configuration_id, subject.id, request.idempotency_key
            )
            if previous is not None:
                if (
                    previous.configuration_revision != configuration.revision
                    or previous.configuration_digest != configuration.digest
                    or previous.agent_version_id != version.id
                    or previous.agent_hash != version.integrity_hash
                    or previous.capabilities != version.capabilities
                    or previous.model_evidence != evidence
                    or previous.channel != request.channel
                    or previous.user_input != request.user_input
                ):
                    raise AgentError("agent_runtime_test_idempotency_conflict")
                return previous
            claim = AgentRuntimeTestClaim(
                id=uuid4(),
                configuration_id=configuration.id,
                configuration_revision=configuration.revision,
                configuration_digest=configuration.digest,
                agent_id=version.agent_id,
                agent_version_id=version.id,
                agent_hash=version.integrity_hash,
                capabilities=version.capabilities,
                model_evidence=evidence,
                model_evidence_hash=snapshot_hash(evidence.model_dump(mode="json")),
                channel=request.channel,
                user_input=request.user_input,
                idempotency_key=request.idempotency_key,
                actor_id=subject.id,
                trace_id=trace_id,
                created_at=datetime.now(UTC),
                integrity_hash="0" * 64,
            )
            claim = claim.model_copy(
                update={"integrity_hash": snapshot_hash(claim.model_dump(mode="json"))}
            )
            self.repository.add_claim(claim)
            return claim

    def latest(
        self, configuration_id: UUID, limit: int, *, subject: Subject, trace_id: UUID
    ) -> tuple[AgentRuntimeTestClaim, ...]:
        """The caller's own newest claims for one configuration, under per-claim read authority."""
        if not 1 <= limit <= 20:
            raise AgentError("invalid_page")
        with self.repository.transaction():
            configuration = self.entry.administration.read(
                configuration_id, subject=subject, trace_id=trace_id
            )
            self.entry.administration.authority.require_platform(
                subject, "agent_test_runtime", "read", configuration.agent_version_id, trace_id
            )
            return self.repository.latest_claims(configuration_id, subject.id, limit)

    def read(self, identifier: UUID, *, subject: Subject, trace_id: UUID) -> AgentRuntimeTestClaim:
        with self.repository.transaction():
            claim = self.repository.claim(identifier)
            self.entry.administration.authority.require_platform(
                subject, "agent_test_runtime", "read", claim.agent_version_id, trace_id
            )
            if claim.actor_id != subject.id:
                raise AccessDeniedError()
            return claim

    def admit(self, identifier: UUID) -> AgentRuntimeTestClaim:
        """Trusted worker replay admission derives the Human from the retained request."""
        with self.repository.transaction():
            claim = self.repository.claim(identifier)
            current = self.request(
                claim.configuration_id,
                AgentRuntimeTestRequest(
                    expected_configuration_revision=claim.configuration_revision,
                    channel=claim.channel,
                    user_input=claim.user_input,
                    idempotency_key=claim.idempotency_key,
                ),
                subject=Subject(claim.actor_id, SubjectKind.HUMAN),
                trace_id=claim.trace_id,
            )
            if current != claim:
                raise AgentError("agent_runtime_test_source_mismatch")
            return claim
