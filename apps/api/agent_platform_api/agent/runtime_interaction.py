"""Expose selected current interactions without model instructions or execution authority."""

from uuid import UUID

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.authorization.errors import AccessDeniedError

from .action_projection import BusinessActionProjection
from .capability_queries import BusinessCapabilityQueries
from .knowledge import AgentKnowledge
from .model_policy import AgentTestModelPolicies
from .routing_domain import RoutingRepository
from .runtime_interaction_domain import ConversationInteraction, ConversationInteractionChoice
from .runtime_worker import _runtime_routing
from .turn import ConversationTurns


class ConversationInteractionService:
    def __init__(
        self,
        repository: RoutingRepository,
        turns: ConversationTurns,
        queries: BusinessCapabilityQueries,
        policies: AgentTestModelPolicies,
        *,
        actions: BusinessActionProjection | None = None,
        knowledge: AgentKnowledge | None = None,
    ) -> None:
        self.repository, self.turns = repository, turns
        self.queries, self.policies, self.actions = (
            queries,
            policies.with_knowledge(knowledge),
            actions,
        )
        self.knowledge = knowledge

    def get(
        self, conversation_id: UUID, turn_id: UUID, *, subject: Subject, trace_id: UUID
    ) -> ConversationInteraction:
        with self.repository.transaction():
            routing = _runtime_routing(
                self.repository,
                self.turns,
                self.queries,
                self.policies,
                conversation_id,
                turn_id,
                subject,
                trace_id,
                self.actions,
                self.knowledge,
            )
            response = routing.get(conversation_id, turn_id, subject=subject, trace_id=trace_id)
            turn = self.turns.repository.get(turn_id)
            message = self.turns.repository.message(turn.message_id)
            current = routing.router.prepare(
                conversation_id,
                message.text,
                subject=subject,
                trace_id=trace_id,
                require_active=False,
            )
            available = {item.reference: item for item in current.layers[2].items}
            choices = []
            for selected in response.decision.choices:
                capability = available.get(selected.reference)
                if capability is None:
                    raise AccessDeniedError()
                choices.append(
                    ConversationInteractionChoice(
                        capability=capability,
                        projections=tuple(
                            item.projection
                            for item in current.layers[3].items
                            if item.publication_id == selected.reference.publication_id
                        ),
                    )
                )
            # Only the selected, freshly authorized capability and S3 projection cross this seam.
            # Targets remain plural; no model output or first item is treated as a Human choice.
            return ConversationInteraction(response=response, choices=tuple(choices))
