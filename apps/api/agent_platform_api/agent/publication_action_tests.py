"""Candidate tests for external Actions: HTTP only enqueues; a worker writes once and records."""

from uuid import UUID

from pydantic import JsonValue

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.capability.errors import CapabilityError
from agent_platform_api.events.context import event_context
from agent_platform_api.persistence.invocation_repository import PostgresInvocationRepository

from .capability_queries import BusinessCapabilityQueries
from .errors import PublicationError
from .publication import BusinessPublicationService, PublicationTest
from .publication_query_tests import EnterpriseTestReceipt, ReceiptState


class PublicationActionTests:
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
        invocation_id = self.queries.begin_action_test(
            candidate_id, fields, subject=subject, trace_id=trace_id, request_id=request_id
        )
        return self._receipt(candidate_id, request_id, invocation_id)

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


class PublicationActionTestWorker:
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
        for identity in self.invocations.pending_action_tests(limit):
            if self.run(identity):
                done.append(identity)
        return tuple(done)

    def run(self, invocation_id: UUID) -> bool:
        """Returns True when a passing test was recorded by this call."""
        service, capabilities = self.publications, self.queries.capabilities
        invocation = self.invocations.get(invocation_id)
        command = invocation.command
        if (
            capabilities is None
            or command.origin != "publication_test"
            or command.publication_test is None
            or command.contract.kind != "Action"
        ):
            return False
        with service.repository.transaction():
            candidate = service.repository.candidate(command.publication_test.candidate_id)
            if service.repository.find_test(invocation_id) is not None:
                return False
        try:
            if invocation.state == "queued":
                capabilities.dispatch(invocation_id)
            if self.invocations.get(invocation_id).state == "result_unknown":
                capabilities.verify_once(invocation_id, trace_id=command.trace_id)
        except (CapabilityError, AccessDeniedError):
            pass
        invocation = self.invocations.get(invocation_id)
        failure: str | None
        if invocation.state == "verified":
            failure = None
        elif invocation.state == "result_unknown":
            failure = "enterprise_action_result_unknown"
        elif invocation.state in ("failed", "rejected"):
            failure = "enterprise_action_rejected"
        else:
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
            if failure != "test_authority_lost":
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
            invocation = self.invocations.get(invocation_id)
            tested = PublicationTest(
                id=invocation_id,
                candidate_id=candidate.id,
                digest=candidate.digest,
                state="passed" if failure is None else "failed",
                execution_ref=invocation_id,
                actor_id=subject.id,
                trace_id=command.trace_id,
                created_at=invocation.updated_at,
                failure_code=failure,
            )
            service.repository.record_enterprise_action_test(tested, invocation.state)
        return failure is None
