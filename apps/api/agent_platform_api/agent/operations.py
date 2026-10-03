"""Approved owner recovery over retained operations; reading never dispatches work."""

from contextlib import AbstractContextManager
from typing import Literal, Protocol
from uuid import UUID

from pydantic import Field

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import Definition
from agent_platform_api.events.context import event_context

from .action_confirmation_domain import ActionOffer, ConfirmedActionInvocation
from .action_confirmations import ConversationActions
from .action_execution import ConversationActionExecution
from .action_execution_domain import ConversationActionReceipt
from .errors import AgentError
from .invocation_domain import AgentInvocation, AgentInvocationReceipt
from .invocations import AgentInvocationService


class OperationReference(Definition):
    kind: Literal["action", "query"]
    id: UUID


class OperationsRepository(Protocol):
    def transaction(self) -> AbstractContextManager[None]: ...
    def references(
        self, conversation_id: UUID, turn_id: UUID, limit: int, offset: int
    ) -> tuple[OperationReference, ...]: ...


class RetainedAction(Definition):
    kind: Literal["action"] = "action"
    offer: ActionOffer
    confirmation: ConfirmedActionInvocation | None = None
    receipt: ConversationActionReceipt | None = None


class RetainedQuery(Definition):
    kind: Literal["query"] = "query"
    invocation: AgentInvocation
    receipt: AgentInvocationReceipt | None = None


class ConversationOperations(Definition):
    conversation_id: UUID
    turn_id: UUID
    items: tuple[RetainedAction | RetainedQuery, ...] = Field(max_length=100)
    next_offset: int | None = Field(default=None, ge=0)


class ConversationOperationRecovery:
    def __init__(
        self,
        repository: OperationsRepository,
        actions: ConversationActions,
        execution: ConversationActionExecution,
        queries: AgentInvocationService,
    ) -> None:
        self.repository, self.actions = repository, actions
        self.execution, self.queries = execution, queries

    def list(
        self,
        conversation_id: UUID,
        turn_id: UUID,
        *,
        subject: Subject,
        trace_id: UUID,
        limit: int = 100,
        offset: int = 0,
    ) -> ConversationOperations:
        if not 1 <= limit <= 100 or offset < 0:
            raise AgentError("invalid_page")
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.repository.transaction(),
        ):
            self.actions.routing.turns.get(
                conversation_id, turn_id, subject=subject, trace_id=trace_id
            )
            references = self.repository.references(conversation_id, turn_id, limit + 1, offset)
            items: list[RetainedAction | RetainedQuery] = []
            for reference in references[:limit]:
                try:
                    if reference.kind == "action":
                        offer = self.actions.read_offer(
                            reference.id, subject=subject, trace_id=trace_id
                        )
                        if (offer.conversation_id, offer.turn_id) != (conversation_id, turn_id):
                            raise AgentError("action_offer_source_conflict")
                        confirmation = self.actions.repository.confirmation(offer.id)
                        receipt = None
                        if confirmation is not None:
                            confirmation = self.actions.get(
                                confirmation.id, subject=subject, trace_id=trace_id
                            )
                            if self.execution.repository.find(confirmation.id) is not None:
                                receipt = self.execution.receipt(
                                    confirmation.id, subject=subject, trace_id=trace_id
                                )
                        items.append(
                            RetainedAction(offer=offer, confirmation=confirmation, receipt=receipt)
                        )
                    else:
                        invocation = self.queries.get(
                            reference.id, subject=subject, trace_id=trace_id
                        )
                        if (invocation.conversation_id, invocation.turn_id) != (
                            conversation_id,
                            turn_id,
                        ):
                            raise AgentError("invocation_source_mismatch")
                        query_receipt = None
                        if self.queries.repository.receipt(invocation.id) is not None:
                            query_receipt = self.queries.receipt(
                                invocation.id, subject=subject, trace_id=trace_id
                            )
                        items.append(RetainedQuery(invocation=invocation, receipt=query_receipt))
                except AccessDeniedError:
                    # Retained history never discloses a now-ineligible operation.
                    continue
            return ConversationOperations(
                conversation_id=conversation_id,
                turn_id=turn_id,
                items=tuple(items),
                next_offset=offset + limit if len(references) > limit else None,
            )
