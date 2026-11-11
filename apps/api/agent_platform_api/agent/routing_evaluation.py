"""Exact-source TEST routing evaluations; intent classification only, never invokes a capability."""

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
from .publication import BusinessPublicationService
from .routing_domain import RoutingRepository
from .routing_evaluation_domain import (
    AgentRoutingEvaluationListItem,
    AgentRoutingEvaluationReadback,
    AgentRoutingEvaluationRepository,
    AgentRoutingEvaluationRequest,
    AgentRoutingEvaluationResult,
    AgentRoutingEvaluationResultView,
    AgentRoutingEvaluationRun,
    evaluation_state,
    result_category,
    summarize,
)


class AgentRoutingEvaluations:
    def __init__(
        self,
        repository: AgentRoutingEvaluationRepository,
        entry: AgentEntryService,
        publications: BusinessPublicationService,
        model_policies: AgentTestModelPolicies,
        *,
        knowledge: AgentKnowledge | None = None,
        routing: RoutingRepository | None = None,
    ) -> None:
        self.repository, self.entry = repository, entry
        self.routing = routing
        self.publications = publications
        self.knowledge = knowledge
        self.model_policies = model_policies.with_knowledge(knowledge)

    def request(
        self,
        configuration_id: UUID,
        request: AgentRoutingEvaluationRequest,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> AgentRoutingEvaluationRun:
        request = AgentRoutingEvaluationRequest.model_validate(request.model_dump(mode="json"))
        if len({item.utterance for item in request.cases}) != len(request.cases):
            raise AgentError("routing_evaluation_duplicate_utterance")
        if all(item.expected_publication_id is None for item in request.cases):
            raise AgentError("routing_evaluation_positive_case_required")
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.repository.transaction(),
        ):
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
                version.configuration.model_policy,
                pool="agent_runtime",
                task="intent_classification",
                environment=configuration.environment,
            )
            if (
                not version.capabilities
                or tuple(item.publication_id for item in version.capabilities)
                != version.configuration.publication_ids
            ):
                raise AgentError("routing_evaluation_source_mismatch")
            allowed = set(version.configuration.publication_ids)
            if any(
                item.expected_publication_id is not None
                and item.expected_publication_id not in allowed
                for item in request.cases
            ):
                raise AgentError("routing_evaluation_expected_capability_invalid")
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
                    raise AgentError("routing_evaluation_source_mismatch")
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
                    or previous.cases != request.cases
                ):
                    raise AgentError("routing_evaluation_idempotency_conflict")
                return previous
            if self.repository.has_incomplete(configuration.id, subject.id):
                raise AgentError("routing_evaluation_in_progress")
            run = AgentRoutingEvaluationRun(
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
                cases=request.cases,
                idempotency_key=request.idempotency_key,
                actor_id=subject.id,
                trace_id=trace_id,
                created_at=datetime.now(UTC),
                integrity_hash="0" * 64,
            )
            run = run.model_copy(
                update={"integrity_hash": snapshot_hash(run.model_dump(mode="json"))}
            )
            self.repository.add_run(run)
            return run

    def read(
        self, identifier: UUID, *, subject: Subject, trace_id: UUID
    ) -> AgentRoutingEvaluationReadback:
        with self.repository.transaction():
            run = self._owned(identifier, subject=subject, trace_id=trace_id)
            results = self.repository.results(run.id)
            return AgentRoutingEvaluationReadback(
                run=run,
                results=self.analysed(run, results),
                summary=summarize(run, results),
                state=evaluation_state(run, results),
            )

    def analysed(
        self, run: AgentRoutingEvaluationRun, results: tuple[AgentRoutingEvaluationResult, ...]
    ) -> tuple[AgentRoutingEvaluationResultView, ...]:
        views = []
        for result in results:
            claim = (
                self.routing.claim_for_turn(result.turn_id)
                if self.routing is not None and result.turn_id is not None
                else None
            )
            presented = tuple(item.publication_id for item in claim.allowed) if claim else ()
            expected = run.cases[result.case_index].expected_publication_id
            views.append(
                AgentRoutingEvaluationResultView(
                    **result.model_dump(),
                    presented_publication_ids=presented,
                    category=result_category(expected, result, presented),
                )
            )
        return tuple(views)

    def list(
        self,
        configuration_id: UUID,
        *,
        subject: Subject,
        trace_id: UUID,
        limit: int,
        offset: int,
    ) -> tuple[AgentRoutingEvaluationListItem, ...]:
        with self.repository.transaction():
            configuration = self.entry.administration.read(
                configuration_id, subject=subject, trace_id=trace_id
            )
            self.entry.administration.authority.require_platform(
                subject, "agent_test_runtime", "read", configuration.agent_version_id, trace_id
            )
            items = []
            for run in self.repository.runs(configuration_id, subject.id, limit, offset):
                results = self.repository.results(run.id)
                items.append(
                    AgentRoutingEvaluationListItem(
                        run=run,
                        summary=summarize(run, results),
                        state=evaluation_state(run, results),
                    )
                )
            return tuple(items)

    def admit(self, identifier: UUID) -> AgentRoutingEvaluationRun:
        """Trusted worker replay admission derives the Human from the retained request."""
        with self.repository.transaction():
            run = self.repository.run(identifier)
            current = self.request(
                run.configuration_id,
                AgentRoutingEvaluationRequest(
                    expected_configuration_revision=run.configuration_revision,
                    channel=run.channel,
                    cases=run.cases,
                    idempotency_key=run.idempotency_key,
                ),
                subject=Subject(run.actor_id, SubjectKind.HUMAN),
                trace_id=run.trace_id,
            )
            if current != run:
                raise AgentError("routing_evaluation_source_mismatch")
            return run

    def _owned(
        self, identifier: UUID, *, subject: Subject, trace_id: UUID
    ) -> AgentRoutingEvaluationRun:
        run = self.repository.run(identifier)
        self.entry.administration.authority.require_platform(
            subject, "agent_test_runtime", "read", run.agent_version_id, trace_id
        )
        if run.actor_id != subject.id:
            raise AccessDeniedError()
        return run
