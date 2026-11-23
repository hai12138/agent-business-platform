from datetime import UTC, datetime
from uuid import UUID, uuid4

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.capability.runtime import CapabilityRuntime
from agent_platform_api.runtime.queries import RuntimeQueries

from .authorization import BusinessCapabilityAuthorization
from .capability_queries import BusinessCapabilityQueries, QueryInput
from .publication import (
    BusinessPublicationService,
    EnterpriseQueryResult,
    PublicationTest,
    QueryExecutionEvidence,
)


class BusinessCapabilityTesting:
    """Execute public platform queries; no supplied success flag or synthetic catalog evidence."""

    def __init__(
        self,
        publications: BusinessPublicationService,
        queries: RuntimeQueries,
        authorization: BusinessCapabilityAuthorization,
    ) -> None:
        self.publications, self.queries, self.authorization = publications, queries, authorization
        self.capabilities: CapabilityRuntime | None = None

    def query(
        self,
        candidate_id: UUID,
        request: QueryInput | None = None,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> PublicationTest:
        service = self.publications
        queries = BusinessCapabilityQueries(service, self.queries, self.authorization)
        if self.capabilities is not None:
            queries.attach_capabilities(self.capabilities)
        with service.repository.transaction():
            candidate = service.repository.candidate(candidate_id)
        enterprise: EnterpriseQueryResult | None = None
        if candidate.mapping.operation == "enterprise_query":
            # Phase 1 commits its durable intent; the external call runs outside any transaction.
            pending = queries.begin_enterprise_test(
                candidate_id, request or QueryInput(), subject=subject, trace_id=trace_id
            )
            enterprise = queries.complete_enterprise(pending)
        with service.repository.transaction():
            candidate = service.repository.candidate(candidate_id)
            result = (
                enterprise
                if enterprise is not None
                else queries.test_candidate(
                    candidate_id, request or QueryInput(), subject=subject, trace_id=trace_id
                )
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
