from typing import Literal, Protocol, Self
from uuid import UUID

from pydantic import Field, model_validator

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import Definition
from agent_platform_api.events.context import event_context
from agent_platform_api.persistence.connection import require_standalone_dispatch
from agent_platform_api.runtime.domain import RuntimeConflict, RuntimeNotFound

from .capability_queries import BusinessCapabilityQueries, QueryInput
from .context import CapabilityContext, ContextBuilder, LayeredContext, RuntimeContext
from .conversation import ConversationService
from .errors import AgentError, PublicationError


class IntentClassification(Definition):
    matching_publication_ids: tuple[UUID, ...] = Field(default=(), max_length=100)
    clarification: str | None = Field(default=None, min_length=1, max_length=1000)

    @model_validator(mode="after")
    def distinct_choices(self) -> Self:
        if len(set(self.matching_publication_ids)) != len(self.matching_publication_ids):
            raise ValueError("duplicate_intent_choice")
        return self


class IntentProvider(Protocol):
    """Governed model Port; context provenance is not authority or permission to execute."""

    def classify(self, context: LayeredContext) -> IntentClassification: ...


class RoutingDecision(Definition):
    outcome: Literal["single_match", "ambiguous", "no_match", "clarification_required"]
    choices: tuple[CapabilityContext, ...]
    requires_confirmation: bool
    clarification: str | None = None


class AgentRouter:
    """An ephemeral current-authority selection, never an executable authorization token."""

    def __init__(
        self,
        conversations: ConversationService,
        queries: BusinessCapabilityQueries,
        intent: IntentProvider,
    ) -> None:
        self.conversations, self.queries, self.intent = conversations, queries, intent

    def route(
        self, conversation_id: UUID, text: str, *, subject: Subject, trace_id: UUID
    ) -> RoutingDecision:
        require_standalone_dispatch()
        context = self._context(conversation_id, text, subject=subject, trace_id=trace_id)
        allowed = {item.reference.publication_id: item for item in context.layers[2].items}
        if not allowed:
            return RoutingDecision(outcome="no_match", choices=(), requires_confirmation=False)
        response = self.intent.classify(context)
        response = IntentClassification.model_validate(response.model_dump())
        if any(identifier not in allowed for identifier in response.matching_publication_ids):
            raise AgentError("router_selection_invalid")
        # Model latency never holds the security latch. Recheck current entry and dependencies
        # before returning any selection; the result remains non-executable context.
        with self.conversations.repository.transaction():
            current = self._context(conversation_id, text, subject=subject, trace_id=trace_id)
            available = {item.reference.publication_id: item for item in current.layers[2].items}
            choices = tuple(
                available[identifier]
                for identifier in response.matching_publication_ids
                if identifier in available
            )
            if not available:
                return RoutingDecision(outcome="no_match", choices=(), requires_confirmation=False)
            outcome: Literal["single_match", "ambiguous", "no_match", "clarification_required"] = (
                "clarification_required"
                if response.clarification
                else "single_match"
                if len(choices) == 1
                else "ambiguous"
                if choices
                else "no_match"
            )
            return RoutingDecision(
                outcome=outcome,
                choices=choices,
                requires_confirmation=False,
                clarification=response.clarification,
            )

    def _context(
        self, conversation_id: UUID, text: str, *, subject: Subject, trace_id: UUID
    ) -> LayeredContext:
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.conversations.repository.transaction(),
        ):
            conversation = self.conversations.get(
                conversation_id, subject=subject, trace_id=trace_id
            )
            if conversation.status != "active":
                raise AgentError("conversation_not_active")
            agent = self.conversations.entry.administration.agents.version(
                conversation.agent_id, conversation.agent_version_id
            )
            capabilities, runtime = [], []
            for reference in agent.capabilities:
                try:
                    candidate = self.queries.publications.resolve_available(
                        reference.publication_id
                    )
                    mapping = candidate.mapping
                    if (
                        candidate.id,
                        candidate.digest,
                        candidate.business_hash,
                        mapping.business_id,
                        mapping.business_version_id,
                        candidate.declaration.id,
                        candidate.declaration.version,
                    ) != (
                        reference.candidate_id,
                        reference.digest,
                        reference.business_hash,
                        reference.business_id,
                        reference.business_version_id,
                        reference.capability_id,
                        reference.capability_version,
                    ):
                        raise AgentError("router_capability_source_mismatch")
                    # A target-less first slice admits only independently authorized collections.
                    if mapping.operation != "instances" or candidate.declaration.kind != "Query":
                        continue
                    projection = self.queries.query(
                        reference.publication_id, QueryInput(), subject=subject, trace_id=trace_id
                    )
                except (AccessDeniedError, PublicationError, RuntimeConflict, RuntimeNotFound):
                    continue
                capabilities.append(
                    CapabilityContext(
                        reference=reference,
                        name=candidate.declaration.name,
                        kind=candidate.declaration.kind,
                        description=candidate.declaration.semantics,
                    )
                )
                runtime.append(
                    RuntimeContext(publication_id=reference.publication_id, projection=projection)
                )
            return ContextBuilder().build(
                agent=agent,
                capabilities=tuple(capabilities),
                runtime=tuple(runtime),
                user_input=text,
            )
