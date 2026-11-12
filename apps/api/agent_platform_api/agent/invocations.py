"""Stored Query dispatch admission and current-authority callback execution over S3 facts."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from pydantic import TypeAdapter

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.events.context import event_context
from agent_platform_api.runtime.query_models import InstanceDetail, InstancePage, TaskInteraction

from .capability_queries import BusinessCapabilityQueries, QueryInput
from .domain import AssembledCapability
from .errors import AgentError
from .gateway_authentication import VerifiedForward
from .invocation_domain import (
    AgentInvocation,
    AgentInvocationReceipt,
    AgentInvocationRepository,
    QueryPreparation,
    QueryReceiptData,
    SessionToolCall,
    TargetedQueryInvocationRequest,
)
from .invocation_domain import QueryInvocationRequest as QueryInvocationRequest
from .publication import QueryResult
from .routing import ConversationRouting


class AgentInvocationService:
    """A verified Gateway may select a stored reference, never nominate its Human or fields."""

    def __init__(
        self,
        repository: AgentInvocationRepository,
        routing: ConversationRouting,
        queries: BusinessCapabilityQueries,
    ) -> None:
        self.repository, self.routing, self.queries = repository, routing, queries

    def prepare_query(
        self,
        conversation_id: UUID,
        turn_id: UUID,
        request: QueryPreparation,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> AgentInvocation:
        request = TypeAdapter(QueryPreparation).validate_python(request.model_dump())
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.repository.transaction(),
        ):
            conversation = self.routing.turns.conversations.get(
                conversation_id, subject=subject, trace_id=trace_id
            )
            if conversation.status != "active":
                raise AgentError("conversation_not_active")
            response = self.routing.get(
                conversation_id, turn_id, subject=subject, trace_id=trace_id
            )
            if response.decision.outcome not in ("single_match", "ambiguous"):
                raise AgentError("invocation_selection_required")
            choice = next(
                (
                    item
                    for item in response.decision.choices
                    if item.reference.publication_id == request.publication_id
                ),
                None,
            )
            if choice is None or choice.kind != "Query":
                raise AgentError("invocation_selection_invalid")
            self._query(choice.reference, request, subject, trace_id)
            request_hash = snapshot_hash(
                {
                    "turn_id": str(turn_id),
                    "response_hash": response.integrity_hash,
                    "request": request.model_dump(mode="json"),
                }
            )
            existing = self.repository.existing(conversation_id, request.idempotency_key)
            if existing is not None:
                if existing.request_hash != request_hash:
                    raise AgentError("invocation_idempotency_conflict")
                self._current(existing, subject, trace_id, active=True)
                return existing
            invocation = AgentInvocation(
                id=uuid4(),
                conversation_id=conversation_id,
                turn_id=turn_id,
                response_id=response.id,
                response_hash=response.integrity_hash,
                owner_id=subject.id,
                agent_version_id=conversation.agent_version_id,
                agent_hash=conversation.agent_hash,
                capability=choice.reference,
                request=request,
                request_hash=request_hash,
                execution_id=uuid4(),
                request_id=uuid4(),
                trace_id=trace_id,
                created_at=datetime.now(UTC),
                integrity_hash="0" * 64,
            )
            invocation = invocation.model_copy(
                update={"integrity_hash": snapshot_hash(invocation.model_dump(mode="json"))}
            )
            self.repository.save(invocation)
            return invocation

    def prepare_session_query(
        self,
        conversation_id: UUID,
        call: SessionToolCall,
        request: QueryPreparation,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> AgentInvocation:
        """Query invocation from a stored DSH tool call; live authority is rechecked."""
        request = TypeAdapter(QueryPreparation).validate_python(request.model_dump())
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.repository.transaction(),
        ):
            conversation = self.routing.turns.conversations.get(
                conversation_id, subject=subject, trace_id=trace_id
            )
            stored = self.repository.session_tool_call(call.id)
            if (
                conversation.status != "active"
                or stored != call
                or call.kind != "Query"
                or call.owner_id != subject.id
                or call.conversation_id != conversation.id
                or call.capability.publication_id != request.publication_id
            ):
                raise AgentError("invocation_selection_invalid")
            self._query(call.capability, request, subject, trace_id)
            request_hash = snapshot_hash(
                {
                    "turn_id": str(call.turn_id),
                    "tool_call_id": str(call.id),
                    "request": request.model_dump(mode="json"),
                }
            )
            existing = self.repository.existing(conversation_id, request.idempotency_key)
            if existing is not None:
                if existing.request_hash != request_hash:
                    raise AgentError("invocation_idempotency_conflict")
                self._current(existing, subject, trace_id, active=True)
                return existing
            invocation = AgentInvocation(
                id=uuid4(),
                conversation_id=conversation_id,
                turn_id=call.turn_id,
                tool_call_id=call.id,
                owner_id=subject.id,
                agent_version_id=conversation.agent_version_id,
                agent_hash=conversation.agent_hash,
                capability=call.capability,
                request=request,
                request_hash=request_hash,
                execution_id=uuid4(),
                request_id=uuid4(),
                trace_id=trace_id,
                created_at=datetime.now(UTC),
                integrity_hash="0" * 64,
            )
            invocation = invocation.model_copy(
                update={"integrity_hash": snapshot_hash(invocation.model_dump(mode="json"))}
            )
            self.repository.save(invocation)
            return invocation

    def execute(self, forward: VerifiedForward) -> AgentInvocationReceipt:
        """Trusted authenticated callback seam; no public body can supply a VerifiedForward."""
        forward = VerifiedForward.model_validate(forward.model_dump())
        with self.repository.transaction():
            invocation = self.repository.get(forward.invocation_ref)
            if (forward.execution_id, forward.trace_id, forward.mode) != (
                invocation.execution_id,
                invocation.trace_id,
                invocation.mode,
            ):
                raise AgentError("invocation_correlation_conflict")
            subject = Subject(invocation.owner_id, SubjectKind.HUMAN)
            with event_context(
                actor_id=subject.id, actor_kind="human", trace_id=invocation.trace_id
            ):
                current = self._current(invocation, subject, invocation.trace_id, active=True)
                previous = self.repository.receipt(invocation.id)
                if previous is not None:
                    self._visible(previous, current, subject)
                    return previous
                result = AgentInvocationReceipt(
                    invocation_ref=invocation.id,
                    execution_id=invocation.execution_id,
                    trace_id=invocation.trace_id,
                    result_ref=uuid4(),
                    result=QueryReceiptData(data=current),
                )
                self.repository.save_receipt(result)
                return result

    def admit_dispatch(self, identifier: UUID) -> AgentInvocation:
        """Trusted worker admission from stored cause; this method never performs external IO."""
        with self.repository.transaction():
            invocation = self.repository.get(identifier)
            subject = Subject(invocation.owner_id, SubjectKind.HUMAN)
            current = self._current(invocation, subject, invocation.trace_id, active=True)
            previous = self.repository.receipt(invocation.id)
            if previous is not None:
                self._visible(previous, current, subject)
            return invocation

    def get(self, identifier: UUID, *, subject: Subject, trace_id: UUID) -> AgentInvocation:
        with self.repository.transaction():
            invocation = self.repository.get(identifier)
            self._current(invocation, subject, trace_id, active=False)
            return invocation

    def receipt(
        self, identifier: UUID, *, subject: Subject, trace_id: UUID
    ) -> AgentInvocationReceipt:
        _, result = self.read_retained(identifier, subject=subject, trace_id=trace_id)
        if result is None:
            raise AgentError("invocation_receipt_unavailable")
        return result

    def read_retained(
        self, identifier: UUID, *, subject: Subject, trace_id: UUID
    ) -> tuple[AgentInvocation, AgentInvocationReceipt | None]:
        """Read the original invocation and receipt under one current-authority check."""
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.repository.transaction(),
        ):
            invocation = self.repository.get(identifier)
            current = self._current(invocation, subject, trace_id, active=False)
            result = self.repository.receipt(identifier)
            if result is not None:
                self._visible(result, current, subject)
            return invocation, result

    def _current(
        self, invocation: AgentInvocation, subject: Subject, trace_id: UUID, *, active: bool
    ) -> QueryResult:
        if subject.kind is not SubjectKind.HUMAN or subject.id != invocation.owner_id:
            raise AccessDeniedError()
        conversation = self.routing.turns.conversations.get(
            invocation.conversation_id, subject=subject, trace_id=trace_id
        )
        if active and conversation.status != "active":
            raise AgentError("conversation_not_active")
        if (conversation.agent_version_id, conversation.agent_hash) != (
            invocation.agent_version_id,
            invocation.agent_hash,
        ):
            raise AgentError("invocation_source_mismatch")
        if invocation.tool_call_id is not None:
            call = self.repository.session_tool_call(invocation.tool_call_id)
            if (
                call is None
                or call.kind != "Query"
                or (call.turn_id, call.conversation_id, call.owner_id)
                != (invocation.turn_id, conversation.id, invocation.owner_id)
                or call.capability != invocation.capability
                or call.target_id != getattr(invocation.request, "target_id", None)
            ):
                raise AgentError("invocation_source_mismatch")
            return self._query(invocation.capability, invocation.request, subject, trace_id)
        response = self.routing.get(
            conversation.id, invocation.turn_id, subject=subject, trace_id=trace_id
        )
        assert invocation.response_id is not None
        if (response.id, response.integrity_hash) != (
            invocation.response_id,
            invocation.response_hash,
        ) or not any(
            item.kind == "Query" and item.reference == invocation.capability
            for item in response.decision.choices
        ):
            raise AgentError("invocation_source_mismatch")
        return self._query(invocation.capability, invocation.request, subject, trace_id)

    def _query(
        self,
        reference: AssembledCapability,
        request: QueryPreparation,
        subject: Subject,
        trace_id: UUID,
    ) -> QueryResult:
        candidate = self.queries.publications.resolve_available(reference.publication_id)
        if (
            (
                candidate.id,
                candidate.digest,
                candidate.business_hash,
                candidate.mapping.business_id,
                candidate.mapping.business_version_id,
                candidate.declaration.id,
                candidate.declaration.version,
            )
            != (
                reference.candidate_id,
                reference.digest,
                reference.business_hash,
                reference.business_id,
                reference.business_version_id,
                reference.capability_id,
                reference.capability_version,
            )
            or candidate.mapping.operation not in ("instances", "instance", "task")
            or candidate.declaration.kind != "Query"
        ):
            raise AgentError("invocation_source_mismatch")
        return self.queries.query(
            reference.publication_id,
            QueryInput(
                target_id=request.target_id
                if isinstance(request, TargetedQueryInvocationRequest)
                else None
            ),
            subject=subject,
            trace_id=trace_id,
        )

    def _visible(
        self, receipt: AgentInvocationReceipt, current: QueryResult, subject: Subject
    ) -> None:
        # A historical collection cannot expose rows that disappeared from current permission.
        # The receipt remains immutable; a denied row denies its read rather than rewriting it.
        data = receipt.result.data
        if isinstance(data, InstancePage) and isinstance(current, InstancePage):
            # `_current` just built this page under current instance-read authority in
            # the same transaction. Reuse that evidence for summary-only receipts;
            # loading every instance's fields and tasks here duplicates unrelated work.
            visible = {(item.id, item.business_id, item.version_id) for item in current.items}
            for summary in data.items:
                if (summary.id, summary.business_id, summary.version_id) not in visible:
                    # A row may have moved outside the current page, or lost access.
                    # Absence never grants historical visibility.
                    self.queries.queries.instance_detail(summary.id, subject)
            return
        if not isinstance(data, (InstanceDetail, TaskInteraction)) or type(data) is not type(
            current
        ):
            raise AgentError("invocation_result_mismatch")
        if not isinstance(current, (InstanceDetail, TaskInteraction)) or (
            data.summary.id,
            data.summary.business_id,
            data.summary.version_id,
        ) != (current.summary.id, current.summary.business_id, current.summary.version_id):
            raise AgentError("invocation_result_mismatch")
        if not {field.id for field in data.fields}.issubset(field.id for field in current.fields):
            raise AccessDeniedError()
        if isinstance(data, TaskInteraction) and isinstance(current, TaskInteraction):
            if data.task.id != current.task.id:
                raise AgentError("invocation_result_mismatch")
        elif isinstance(data, InstanceDetail) and isinstance(current, InstanceDetail):
            if not {task.id for task in data.tasks}.issubset(task.id for task in current.tasks):
                raise AccessDeniedError()
