"""Trusted batch intent-classification worker; never prepares a Query or offers an Action."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.events.context import event_context
from agent_platform_api.persistence.connection import require_standalone_dispatch

from .conversation_domain import ConversationRequest
from .errors import AgentError
from .router import AgentRouter, CapabilityLayerCache
from .routing import ConversationRouting
from .routing_evaluation import AgentRoutingEvaluations
from .routing_evaluation_domain import (
    AgentRoutingEvaluationResult,
    AgentRoutingEvaluationRun,
    routing_verdict,
)
from .turn_domain import MessageRequest

_FAILED = "routing_failed"


class AgentRoutingEvaluationWorker:
    """Operator composition owns the loop; run accepts only a persisted run ID."""

    def __init__(self, evaluations: AgentRoutingEvaluations, routing: ConversationRouting) -> None:
        self.evaluations, self.base = evaluations, routing
        self.repository = evaluations.repository
        self.capability_cache: CapabilityLayerCache | None = None

    def run(self, identifier: UUID) -> tuple[AgentRoutingEvaluationResult, ...]:
        require_standalone_dispatch()
        run = self.evaluations.admit(identifier)
        self.capability_cache = CapabilityLayerCache()
        recorded = {item.case_index for item in self.repository.results(run.id)}
        for index in range(len(run.cases)):
            if index not in recorded:
                self._case(run, index)
        return self.repository.results(run.id)

    def _case(self, run: AgentRoutingEvaluationRun, index: int) -> None:
        ids: dict[str, UUID] = {}
        try:
            self._record(run, index, **self._classify(run, index, ids))
        except Exception as error:  # noqa: BLE001 -- finite code only, never provider text
            code = str(error) if isinstance(error, AgentError) and str(error) else _FAILED
            self._record(run, index, verdict="error", error_code=code[:120], **ids)

    def _classify(
        self, run: AgentRoutingEvaluationRun, index: int, ids: dict[str, UUID]
    ) -> dict[str, object]:
        self.evaluations.admit(run.id)
        subject = Subject(run.actor_id, SubjectKind.HUMAN)
        turns = self.base.turns
        key = f"routing-eval:{run.id}:{index}"
        with (
            event_context(actor_id=run.actor_id, actor_kind="human", trace_id=run.trace_id),
            self.repository.transaction(),
        ):
            conversation = turns.conversations.create_test(
                ConversationRequest(
                    configuration_id=run.configuration_id,
                    channel=run.channel,
                    title=f"自动测试第 {index + 1} 条",
                    idempotency_key=key,
                ),
                subject=subject,
                trace_id=run.trace_id,
            )
            turn = turns.send(
                conversation.id,
                MessageRequest(
                    expected_conversation_revision=conversation.revision,
                    idempotency_key=key,
                    text=run.cases[index].utterance,
                ),
                subject=subject,
                trace_id=run.trace_id,
            )
        ids["conversation_id"], ids["turn_id"] = conversation.id, turn.id
        model = self.evaluations.model_policies.resolve(
            run.model_evidence.policy,
            pool="agent_runtime",
            task="intent_classification",
            environment="TEST",
        )
        if model.evidence != run.model_evidence:
            raise AgentError("routing_evaluation_source_mismatch")
        routing = ConversationRouting(
            self.base.repository,
            self.base.turns,
            AgentRouter(
                self.base.router.conversations,
                self.base.router.queries,
                model,
                actions=self.base.router.actions,
                knowledge=self.evaluations.knowledge,
                capability_cache=self.capability_cache,
            ),
            model_evidence=model.evidence.evidence_kind,
            read_latch="shared",
        )
        response = routing.run(turn.id)
        decision = response.decision
        selected = tuple(item.reference.publication_id for item in decision.choices)
        return {
            "verdict": routing_verdict(
                run.cases[index].expected_publication_id, decision.outcome, selected
            ),
            "response_id": response.id,
            "response_hash": response.integrity_hash,
            "outcome": decision.outcome,
            "selected_publication_ids": selected,
            **ids,
        }

    def _record(self, run: AgentRoutingEvaluationRun, index: int, **fields: object) -> None:
        with (
            event_context(actor_id=run.actor_id, actor_kind="human", trace_id=run.trace_id),
            self.repository.transaction(),
        ):
            result = AgentRoutingEvaluationResult.model_validate(
                {
                    "id": uuid4(),
                    "run_id": run.id,
                    "run_hash": run.integrity_hash,
                    "case_index": index,
                    "actor_id": run.actor_id,
                    "trace_id": run.trace_id,
                    "created_at": datetime.now(UTC),
                    "integrity_hash": "0" * 64,
                    **fields,
                }
            )
            result = result.model_copy(
                update={"integrity_hash": snapshot_hash(result.model_dump(mode="json"))}
            )
            self.repository.add_result(result)
