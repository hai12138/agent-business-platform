from datetime import UTC, datetime
from uuid import UUID, uuid4

from agent_platform_api.authorization.domain import PermissionDomain, ResourceFacts, Subject
from agent_platform_api.business.readiness import evaluate
from agent_platform_api.runtime.queries import RuntimeQueries

from .authorization import BusinessCapabilityAuthorization
from .errors import PublicationError
from .publication import BusinessPublicationService, PublicationTest, QueryExecutionEvidence


class BusinessCapabilityTesting:
    """Execute public platform queries; no supplied success flag or synthetic catalog evidence."""

    def __init__(
        self,
        publications: BusinessPublicationService,
        queries: RuntimeQueries,
        authorization: BusinessCapabilityAuthorization,
    ) -> None:
        self.publications, self.queries, self.authorization = publications, queries, authorization

    def query(self, candidate_id: UUID, *, subject: Subject, trace_id: UUID) -> PublicationTest:
        service = self.publications
        with service.repository.transaction():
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
            if mapping.operation != "instances" or candidate.declaration.kind != "Query":
                raise PublicationError("instance_query_test_required")
            self.authorization.require(
                subject,
                candidate.declaration,
                ResourceFacts(
                    "business_capability",
                    PermissionDomain.BUSINESS,
                    candidate.declaration.id,
                    environment="TEST",
                    business_id=mapping.business_id,
                    business_version_id=mapping.business_version_id,
                ),
                trace_id,
            )
            result = self.queries.instances(subject, business_id=mapping.business_id)
            result = result.model_copy(
                update={
                    "items": tuple(
                        item
                        for item in result.items
                        if item.version_id == mapping.business_version_id
                    )
                }
            )
            now = datetime.now(UTC)
            execution = QueryExecutionEvidence(
                id=uuid4(),
                candidate_id=candidate.id,
                digest=candidate.digest,
                actor_id=subject.id,
                trace_id=trace_id,
                result=result,
                created_at=now,
            )
            tested = PublicationTest(
                id=uuid4(),
                candidate_id=candidate.id,
                digest=candidate.digest,
                state="passed",
                execution_ref=execution.id,
                actor_id=subject.id,
                trace_id=trace_id,
                created_at=now,
            )
            service.repository.record_query_test(execution, tested)
            return tested
