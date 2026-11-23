"""Candidate tests for external Queries: HTTP only enqueues; a worker dispatches and records."""

from typing import Literal
from uuid import UUID

from pydantic import JsonValue

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import Definition
from agent_platform_api.capability.errors import CapabilityError
from agent_platform_api.events.context import event_context
from agent_platform_api.persistence.invocation_repository import PostgresInvocationRepository

from .capability_queries import BusinessCapabilityQueries, QueryInput
from .errors import PublicationError
from .publication import (
    BusinessPublicationService,
    EnterpriseQueryResult,
    PublicationTest,
    QueryExecutionEvidence,
)

ReceiptState = Literal["queued", "dispatching", "passed", "failed", "result_unknown", "rejected"]


class EnterpriseTestReceipt(Definition):
    request_id: UUID
    candidate_id: UUID
    invocation_id: UUID
    state: ReceiptState
    test_id: UUID | None = None
    error_code: str | None = None


def _fields(value: JsonValue) -> dict[str, JsonValue]:
    return value if isinstance(value, dict) else {}


class PublicationQueryTests:
    def __init__(
        self,
        publications: BusinessPublicationService,
        queries: BusinessCapabilityQueries,
        invocations: PostgresInvocationRepository,
    ) -> None:
        self.publications, self.queries, self.invocations = publications, queries, invocations

    def submit(
        self,
        candidate_id: UUID,
        fields: dict[str, JsonValue],
        request_id: UUID,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> EnterpriseTestReceipt:
        pending = self.queries.begin_enterprise_test(
            candidate_id,
            QueryInput.model_validate({"fields": fields}),
            subject=subject,
            trace_id=trace_id,
            request_id=request_id,
        )
        return self._receipt(candidate_id, request_id, pending.invocation_id)

    def read(
        self, candidate_id: UUID, request_id: UUID, *, subject: Subject, trace_id: UUID
    ) -> EnterpriseTestReceipt:
        self.publications.read_candidate(candidate_id, subject=subject, trace_id=trace_id)
        invocation = self.invocations.find_publication_test(candidate_id, request_id)
        if invocation is None:
            raise PublicationError("test_request_not_found")
        return self._receipt(candidate_id, request_id, invocation.id)

    def _receipt(
        self, candidate_id: UUID, request_id: UUID, invocation_id: UUID
    ) -> EnterpriseTestReceipt:
        invocation = self.invocations.get(invocation_id)
        test = self.publications.repository.find_test(invocation_id)
        state: ReceiptState
        code: str | None = None
        if test is not None:
            state = test.state
            code = test.failure_code
        elif invocation.state == "queued":
            state = "queued"
        elif invocation.state in ("failed", "rejected", "result_unknown"):
            state = invocation.state
            code = f"enterprise_query_{invocation.state}"
        else:
            state = "dispatching"
        return EnterpriseTestReceipt(
            request_id=request_id,
            candidate_id=candidate_id,
            invocation_id=invocation_id,
            state=state,
            test_id=test.id if test else None,
            error_code=code,
        )


class PublicationQueryTestWorker:
    """Bounded and idempotent: evidence and test share the invocation id as identity."""

    def __init__(
        self,
        publications: BusinessPublicationService,
        queries: BusinessCapabilityQueries,
        invocations: PostgresInvocationRepository,
    ) -> None:
        self.publications, self.queries, self.invocations = publications, queries, invocations

    def run_once(self, limit: int = 20) -> tuple[UUID, ...]:
        done = []
        for identity in self.invocations.pending_publication_tests(limit):
            if self.run(identity):
                done.append(identity)
        return tuple(done)

    def run(self, invocation_id: UUID) -> bool:
        """Returns True when a passing test was recorded by this call."""
        service = self.publications
        invocation = self.invocations.get(invocation_id)
        command = invocation.command
        if command.origin != "publication_test" or command.publication_test is None:
            return False
        with service.repository.transaction():
            candidate = service.repository.candidate(command.publication_test.candidate_id)
            if service.repository.find_test(invocation_id) is not None:
                return False
        pending = self.queries.pending_for_candidate(invocation_id, candidate)
        try:
            result = self.queries.complete_enterprise(pending)
        except PublicationError:
            return False  # the ledger keeps the failed/unknown state; nothing passes
        except CapabilityError:
            return False
        subject = Subject(command.initiated_by, SubjectKind.HUMAN)
        with (
            event_context(
                actor_id=subject.id, actor_kind=subject.kind.value, trace_id=command.trace_id
            ),
            service.repository.transaction(),
        ):
            if service.repository.find_test(invocation_id) is not None:
                return False
            failure: str | None = None
            try:
                service.authority.require_platform(
                    subject,
                    "business_publication",
                    "test",
                    candidate.mapping.business_version_id,
                    command.trace_id,
                )
            except AccessDeniedError:
                failure = "test_authority_lost"
            if failure is None:
                try:
                    version = service.modeling.version(
                        candidate.mapping.business_id, candidate.mapping.business_version_id
                    )
                    service.require_frozen(version)
                except PublicationError:
                    failure = "version_not_frozen"
                else:
                    if version.integrity_hash != candidate.business_hash:
                        failure = "business_changed"
            now = invocation.updated_at
            # A terminal failed test (with an empty result as its evidence) keeps the row from
            # being picked again; only a clean re-check records a pass.
            evidence = QueryExecutionEvidence(
                id=invocation_id,
                candidate_id=candidate.id,
                digest=candidate.digest,
                actor_id=subject.id,
                trace_id=command.trace_id,
                result=result if failure is None else EnterpriseQueryResult(fields=()),
                created_at=now,
            )
            tested = PublicationTest(
                id=invocation_id,
                candidate_id=candidate.id,
                digest=candidate.digest,
                state="passed" if failure is None else "failed",
                execution_ref=invocation_id,
                actor_id=subject.id,
                trace_id=command.trace_id,
                created_at=now,
                failure_code=failure,
            )
            service.repository.record_query_test(evidence, tested)
        return failure is None
