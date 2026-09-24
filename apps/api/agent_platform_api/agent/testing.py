from datetime import UTC, datetime
from uuid import UUID, uuid4

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.runtime.queries import RuntimeQueries

from .authorization import BusinessCapabilityAuthorization
from .capability_queries import BusinessCapabilityQueries, QueryInput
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

    def query(
        self,
        candidate_id: UUID,
        request: QueryInput | None = None,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> PublicationTest:
        service = self.publications
        with service.repository.transaction():
            candidate = service.repository.candidate(candidate_id)
            result = BusinessCapabilityQueries(
                service, self.queries, self.authorization
            ).test_candidate(
                candidate_id, request or QueryInput(), subject=subject, trace_id=trace_id
            )
            now = datetime.now(UTC)
            execution = QueryExecutionEvidence(
                id=uuid4(),
                candidate_id=candidate.id,
                digest=candidate.digest,
                actor_id=subject.id,
                trace_id=trace_id,
                result=result,
                input=request,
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
