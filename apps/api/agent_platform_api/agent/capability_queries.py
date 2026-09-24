from uuid import UUID

from agent_platform_api.authorization.domain import (
    PermissionDomain,
    ResourceFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.business.readiness import evaluate
from agent_platform_api.events.context import event_context
from agent_platform_api.runtime.queries import RuntimeQueries

from .authorization import BusinessCapabilityAuthorization
from .errors import PublicationError
from .publication import (
    BusinessPublicationService,
    PublicationCandidate,
    QueryResult,
    validate_query_mapping,
)
from .publication import QueryInput as QueryInput


class BusinessCapabilityQueries:
    """Exact published queries, or independently authorized candidate tests, over S3 facts."""

    def __init__(
        self,
        publications: BusinessPublicationService,
        queries: RuntimeQueries,
        authority: BusinessCapabilityAuthorization,
    ) -> None:
        self.publications, self.queries, self.authority = publications, queries, authority

    def query(
        self, publication_id: UUID, request: QueryInput, *, subject: Subject, trace_id: UUID
    ) -> QueryResult:
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.publications.repository.transaction(),
        ):
            self.queries.require_human(subject)
            candidate = self.publications.resolve_available(publication_id)
            return self._execute(candidate, request, subject, trace_id)

    def test_candidate(
        self, candidate_id: UUID, request: QueryInput, *, subject: Subject, trace_id: UUID
    ) -> QueryResult:
        service = self.publications
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            service.repository.transaction(),
        ):
            candidate = service.repository.candidate(candidate_id)
            mapping = candidate.mapping
            service.authority.require_platform(
                subject, "business_publication", "test", mapping.business_version_id, trace_id
            )
            version = service.modeling.version(mapping.business_id, mapping.business_version_id)
            readiness = evaluate(version.blueprint, service.modeling.resolver)
            if (
                version.integrity_hash != candidate.business_hash
                or not readiness.test_ready
                or readiness.evidence_origin != "authoritative"
            ):
                raise PublicationError("authoritative_dependencies_required")
            return self._execute(candidate, request, subject, trace_id)

    def _execute(
        self, candidate: PublicationCandidate, request: QueryInput, subject: Subject, trace_id: UUID
    ) -> QueryResult:
        mapping = candidate.mapping
        if candidate.declaration.kind != "Query" or mapping.operation not in (
            "instances",
            "instance",
            "task",
        ):
            raise PublicationError("query_mapping_required")
        version = self.publications.modeling.version(
            mapping.business_id, mapping.business_version_id
        )
        validate_query_mapping(mapping, candidate.declaration, version.blueprint)
        if mapping.operation == "instances":
            if request.target_id is not None:
                raise PublicationError("query_target_mismatch")
            self._authorize(candidate, subject, trace_id, owner=None)
            page = self.queries.instances(
                subject, business_id=mapping.business_id, after_id=request.after_id
            )
            return page.model_copy(
                update={
                    "items": tuple(
                        item
                        for item in page.items
                        if item.version_id == mapping.business_version_id
                    )
                }
            )
        if request.target_id is None or request.after_id is not None:
            raise PublicationError("query_target_mismatch")
        human = self.queries.human
        if mapping.operation == "task":
            task = human.tasks.task(request.target_id)
            instance = human.runtime.instance(task.instance_id)
            if task.node_id != mapping.node_id:
                raise PublicationError("query_target_mismatch")
            owners = [
                p.user_id
                for p in task.participants
                if p.placement == "original" and p.state not in ("completed", "closed")
            ]
            owner = Subject(owners[0], SubjectKind.HUMAN) if len(owners) == 1 else None
        else:
            instance = human.runtime.instance(request.target_id)
            owner = Subject(instance.applicant_id, SubjectKind.HUMAN)
        if (instance.business_id, instance.version_id) != (
            mapping.business_id,
            mapping.business_version_id,
        ):
            raise PublicationError("query_target_mismatch")
        self._authorize(candidate, subject, trace_id, owner=owner)
        if mapping.operation == "task":
            interaction = self.queries.interaction(request.target_id, subject)
            return interaction.model_copy(
                update={
                    "fields": tuple(
                        field
                        for field in interaction.fields
                        if field.id in candidate.declaration.output_fields
                    )
                }
            )
        detail = self.queries.instance_detail(request.target_id, subject)
        return detail.model_copy(
            update={
                "fields": tuple(
                    field
                    for field in detail.fields
                    if field.id in candidate.declaration.output_fields
                )
            }
        )

    def _authorize(
        self,
        candidate: PublicationCandidate,
        subject: Subject,
        trace_id: UUID,
        *,
        owner: Subject | None,
    ) -> None:
        mapping = candidate.mapping
        self.authority.require(
            subject,
            candidate.declaration,
            ResourceFacts(
                "business_capability",
                PermissionDomain.BUSINESS,
                candidate.declaration.id,
                environment="TEST",
                business_id=mapping.business_id,
                business_version_id=mapping.business_version_id,
                owner=owner,
            ),
            trace_id,
        )
