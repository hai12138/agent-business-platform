"""Trusted ordinary-Conversation routing; no HTTP model upload or Business dispatch."""

from uuid import UUID

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.batch_isolation import IsolatedBatch, run_round
from agent_platform_api.persistence.connection import require_standalone_dispatch

from .action_projection import BusinessActionProjection
from .capability_queries import BusinessCapabilityQueries
from .errors import AgentError
from .knowledge import AgentKnowledge
from .model_policy import AgentTestModelPolicies
from .model_selection import agent_policy_reference
from .router import AgentRouter
from .routing import ConversationRouting
from .routing_domain import AssistantResponse, RoutingRepository
from .turn import ConversationTurns


def _runtime_routing(
    repository: RoutingRepository,
    turns: ConversationTurns,
    queries: BusinessCapabilityQueries,
    policies: AgentTestModelPolicies,
    conversation_id: UUID,
    turn_id: UUID,
    subject: Subject,
    trace_id: UUID,
    actions: BusinessActionProjection | None,
    knowledge: AgentKnowledge | None = None,
) -> ConversationRouting:
    """Internal composition shared by the worker and owner-bound read projection."""
    turn = turns.get(conversation_id, turn_id, subject=subject, trace_id=trace_id)
    conversation = turns.conversations.get(conversation_id, subject=subject, trace_id=trace_id)
    if conversation.mode != "runtime":
        raise AgentError("ordinary_runtime_conversation_required")
    version = turns.conversations.entry.administration.agents.version(
        conversation.agent_id, turn.agent_version_id
    )
    model = policies.resolve(
        agent_policy_reference(version.configuration),
        pool="agent_runtime",
        task="intent_classification",
        environment="TEST",
    )
    return ConversationRouting(
        repository,
        turns,
        AgentRouter(turns.conversations, queries, model, actions=actions, knowledge=knowledge),
        model_evidence=model.evidence.evidence_kind,
    )


class ConversationRuntimeWorker:
    """Derive the original Human and exact model binding only from committed platform facts."""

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

    def run_once(self, limit: int = 100) -> IsolatedBatch[AssistantResponse]:
        require_standalone_dispatch()
        if type(limit) is not int or not 1 <= limit <= 100:
            raise AgentError("invalid_runtime_turn_batch")
        return run_round(
            self.turns.repository.pending_runtime,
            lambda turn: self.run(turn.id),
            (AgentError, AccessDeniedError),
            limit,
        )

    def run(self, turn_id: UUID) -> AssistantResponse:
        require_standalone_dispatch()
        with self.repository.transaction():
            turn = self.turns.repository.get(turn_id)
            routing = _runtime_routing(
                self.repository,
                self.turns,
                self.queries,
                self.policies,
                turn.conversation_id,
                turn.id,
                Subject(turn.owner_id, SubjectKind.HUMAN),
                turn.trace_id,
                self.actions,
                self.knowledge,
            )
        # Routing commits its unique claim before any potentially billed model latency.
        # Failed/routing attempts remain retained; this worker never resets or retries them.
        return routing.run(turn_id)
