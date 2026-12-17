"""Trusted batch intent-classification worker; never prepares a Query or offers an Action."""

import logging
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.events.context import event_context
from agent_platform_api.persistence.connection import require_standalone_dispatch

from .agent_session import build_tools, target_options
from .agent_session_worker import DshAgentSessionWorker
from .conversation_domain import ConversationRequest
from .errors import AgentError
from .evaluation_responder import (
    MAX_FOLLOW_UP_ROUNDS,
    FollowUpKind,
    ResponderField,
    ResponderTool,
    next_message,
)
from .router import AgentRouter, CapabilityLayerCache
from .routing import ConversationRouting
from .routing_evaluation import AgentRoutingEvaluations
from .routing_evaluation_domain import (
    AgentRoutingEvaluationFollowUp,
    AgentRoutingEvaluationResult,
    AgentRoutingEvaluationRun,
    follow_up_verdict,
    routing_verdict,
)
from .turn_domain import MessageRequest

logger = logging.getLogger(__name__)
_FAILED = "routing_failed"


def _step_and_action(name: str) -> tuple[str, str]:
    """Capability names of task actions read 办理「步骤」·动作; others have no action."""
    head, separator, action = name.rpartition("·")
    if not separator or not head.startswith("办理「"):
        return "", ""
    return head, action.strip()


class AgentRoutingEvaluationWorker:
    """Operator composition owns the loop; run accepts only a persisted run ID."""

    def __init__(
        self,
        evaluations: AgentRoutingEvaluations,
        routing: ConversationRouting,
        sessions: DshAgentSessionWorker | None = None,
    ) -> None:
        self.sessions = sessions
        self.evaluations, self.base = evaluations, routing
        self.repository = evaluations.repository
        self.capability_cache: CapabilityLayerCache | None = None

    def run(self, identifier: UUID) -> tuple[AgentRoutingEvaluationResult, ...]:
        require_standalone_dispatch()
        try:
            run = self.evaluations.admit(identifier)
        except AgentError as error:
            # Refused before any case started (no model call): every case records the refusal,
            # so the run ends instead of staying incomplete and blocking the next test run.
            stored = self.repository.run(identifier)
            recorded = {item.case_index for item in self.repository.results(stored.id)}
            code = (str(error) or _FAILED)[:120]
            for index in range(len(stored.cases)):
                if index not in recorded:
                    self._record(stored, index, verdict="error", error_code=code)
            return self.repository.results(stored.id)
        self.capability_cache = CapabilityLayerCache()
        if self.sessions is not None:
            self.sessions.routing.router.capability_cache = self.capability_cache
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
            if not isinstance(error, AgentError):
                tail = error.__traceback__
                while tail is not None and tail.tb_next is not None:
                    tail = tail.tb_next
                where = (
                    f"{tail.tb_frame.f_code.co_filename.rsplit('/', 1)[-1]}:{tail.tb_lineno}"
                    if tail
                    else "?"
                )
                logger.error(
                    "routing evaluation case %s of run %s failed: %s at %s",
                    index,
                    run.id,
                    type(error).__name__,
                    where,
                    exc_info=True,
                )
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
            if self.sessions is not None:
                self.repository.add_conversation_link(run, index, conversation.id)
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
        if self.sessions is not None:
            return self._classify_session(run, index, ids, conversation.id, turn.id, key)
        routing = self._routing(run)
        response = routing.run(turn.id)
        decision = response.decision
        selected = tuple(item.reference.publication_id for item in decision.choices)
        case = run.cases[index]
        verdict: str = routing_verdict(case.expected_publication_id, decision.outcome, selected)
        extra: dict[str, object] = {}
        if (
            case.expected_publication_id is not None
            and decision.outcome == "clarification_required"
            and case.follow_up
        ):
            # One extra model call: the same conversation receives the complete follow-up message.
            with (
                event_context(actor_id=run.actor_id, actor_kind="human", trace_id=run.trace_id),
                self.repository.transaction(),
            ):
                current = turns.conversations.get(
                    conversation.id, subject=subject, trace_id=run.trace_id
                )
                follow = turns.send(
                    conversation.id,
                    MessageRequest(
                        expected_conversation_revision=current.revision,
                        idempotency_key=f"{key}:follow-up",
                        text=case.follow_up,
                    ),
                    subject=subject,
                    trace_id=run.trace_id,
                )
            second = routing.run(follow.id)
            second_selected = tuple(
                item.reference.publication_id for item in second.decision.choices
            )
            verdict = follow_up_verdict(
                case.expected_publication_id, second.decision.outcome, second_selected
            )
            extra = {
                "follow_up_turn_id": follow.id,
                "follow_up_response_id": second.id,
                "follow_up_response_hash": second.integrity_hash,
                "follow_up_outcome": second.decision.outcome,
                "follow_up_selected_publication_ids": second_selected,
            }
        return {
            "verdict": verdict,
            "response_id": response.id,
            "response_hash": response.integrity_hash,
            "outcome": decision.outcome,
            "selected_publication_ids": selected,
            **extra,
            **ids,
        }

    def _session_outcome(
        self,
        turn_id: UUID,
        run: AgentRoutingEvaluationRun | None = None,
        skip_queries: bool = False,
    ) -> tuple[str, tuple[UUID, ...], UUID | None, tuple[UUID, ...]]:
        """Outcome of one completed session turn by its first tool call: a business capability
        call, or a `query_data_<8 hex>` call mapped back to the assembled 问数 model. With
        `skip_queries` (the expected target is an action) business QUERY calls are preparatory
        ("先查再办"): the first non-query call decides, and only queries mean no selection."""
        assert self.sessions is not None
        evidence = self.sessions.repository.turn_evidence(turn_id)
        if evidence is None or evidence["ending"] != "completed":
            raise AgentError("routing_evaluation_session_not_completed")
        models = {
            model.hex[:8]: model for model in (getattr(run, "data_qa_models", ()) if run else ())
        }
        first_business = evidence.get("first_capability_call_at")
        for call in evidence.get("data_qa_calls", ()):
            if first_business is not None and call["created_at"] > first_business:
                break
            model = models.get(str(call["tool_name"]).removeprefix("query_data_"))
            if model is None:
                return "no_match", (), None, ()
            return "single_match", (), UUID(str(call["id"])), (model,)
        for call in evidence["calls"]:
            if skip_queries and call.get("kind") == "Query":
                continue
            return (
                "single_match",
                (UUID(str(call["capability"]["publication_id"])),),
                UUID(str(call["id"])),
                (),
            )
        return "no_match", (), None, ()

    def _expects_action(
        self,
        run: AgentRoutingEvaluationRun,
        conversation_id: UUID,
        text: str,
        expected: UUID | None,
    ) -> bool:
        """True when the case expects an Action capability (start / task action), by the kind the
        session itself offers; query, 问数 and negative cases keep the first-call judgement."""
        routing = getattr(self.sessions, "routing", None)
        if expected is None or not hasattr(routing, "_context_under_shared_latch"):
            return False
        subject = Subject(run.actor_id, SubjectKind.HUMAN)
        assert routing is not None
        context = routing._context_under_shared_latch(  # noqa: SLF001
            conversation_id, text, subject, run.trace_id, cached=True
        )
        return any(
            tool.kind == "Action" and tool.capability.reference.publication_id == expected
            for tool in build_tools(context)
        )

    def _preparatory(self, turn_id: UUID) -> tuple[UUID, ...]:
        assert self.sessions is not None
        evidence = self.sessions.repository.turn_evidence(turn_id) or {}
        return tuple(
            UUID(str(call["capability"]["publication_id"]))
            for call in evidence.get("calls", ())
            if call.get("kind") == "Query"
        )

    def _classify_session(
        self,
        run: AgentRoutingEvaluationRun,
        index: int,
        ids: dict[str, UUID],
        conversation_id: UUID,
        turn_id: UUID,
        key: str,
    ) -> dict[str, object]:
        assert self.sessions is not None
        subject = Subject(run.actor_id, SubjectKind.HUMAN)
        turns = self.base.turns
        recorded = self.sessions.repository.agent_model_policy(run.agent_version_id)
        expected = run.model_evidence.policy
        if recorded != {"resource_id": str(expected.resource_id), "version": expected.version}:
            raise AgentError("routing_evaluation_model_mismatch")
        self.sessions.run(turn_id)
        case = run.cases[index]
        skip_queries = self._expects_action(
            run, conversation_id, case.utterance, case.expected_publication_id
        )
        outcome, selected, call_id, selected_data_qa = self._session_outcome(
            turn_id, run, skip_queries
        )
        preparatory = self._preparatory(turn_id) if skip_queries else ()
        verdict: str = routing_verdict(
            case.expected_publication_id,
            outcome,  # type: ignore[arg-type]
            selected,
            getattr(case, "expected_data_qa_model_id", None),
            selected_data_qa,
        )
        result: dict[str, object] = {
            "verdict": verdict,
            "outcome": outcome,
            "selected_publication_ids": selected,
            **({"selected_data_qa_model_ids": selected_data_qa} if selected_data_qa else {}),
            # A 问数 call lives in the session attachment-call ledger, not in `session_tool_calls`,
            # which the result's tool_call_id references: keep its id in the payload instead.
            **(
                {"data_qa_call_id": call_id}
                if call_id and selected_data_qa
                else {"tool_call_id": call_id}
                if call_id
                else {}
            ),
            **({"preparatory_publication_ids": preparatory} if preparatory else {}),
            **ids,
        }
        expected_id = case.expected_publication_id
        # Follow-up rounds only exist for business targets; a 问数 target or selection ends here.
        if expected_id is None or selected or selected_data_qa:
            return result
        sent: list[tuple[FollowUpKind, str]] = []
        current, current_text = turn_id, case.utterance
        last: tuple[UUID, str, tuple[UUID, ...], UUID | None] | None = None
        while len(sent) < MAX_FOLLOW_UP_ROUNDS:
            reply = self.sessions.repository.turn_reply_text(current)
            message = next_message(
                reply,
                self._responder_tools(run, conversation_id, current_text, subject),
                expected_id,
                case.follow_up,
                sent,
                run.field_values,
            )
            if message is None:
                break
            kind, text = message
            with (
                event_context(actor_id=run.actor_id, actor_kind="human", trace_id=run.trace_id),
                self.repository.transaction(),
            ):
                conversation = turns.conversations.get(
                    conversation_id, subject=subject, trace_id=run.trace_id
                )
                follow = turns.send(
                    conversation_id,
                    MessageRequest(
                        expected_conversation_revision=conversation.revision,
                        idempotency_key=f"{key}:follow-up:{len(sent) + 1}",
                        text=text,
                    ),
                    subject=subject,
                    trace_id=run.trace_id,
                )
            self.sessions.run(follow.id)
            sent.append(message)
            self._record_follow_up(run, index, conversation_id, len(sent), follow.id, kind, text)
            second, second_selected, second_call, _ = self._session_outcome(
                follow.id, run, skip_queries
            )
            last = (follow.id, second, second_selected, second_call)
            current, current_text = follow.id, text
            if second_selected:
                break
        if last is None:
            return result
        last_turn, second, second_selected, second_call = last
        if not second_selected:
            second = "clarification_required"
        result |= {
            "verdict": follow_up_verdict(expected_id, second, second_selected),  # type: ignore[arg-type]
            "follow_up_turn_id": last_turn,
            "follow_up_outcome": second,
            "follow_up_selected_publication_ids": second_selected,
            **({"follow_up_tool_call_id": second_call} if second_call else {}),
        }
        if not second_selected:
            result["outcome"] = "clarification_required"
        return result

    def _responder_tools(
        self, run: AgentRoutingEvaluationRun, conversation_id: UUID, text: str, subject: Subject
    ) -> list[ResponderTool]:
        """The capabilities of this conversation with the exact target labels offered to it."""
        assert self.sessions is not None
        context = self.sessions.routing._context_under_shared_latch(  # noqa: SLF001
            conversation_id, text, subject, run.trace_id, cached=True
        )
        runtime = context.layers[3].items
        fields: dict[UUID, tuple[ResponderField, ...]] = {}
        for tool in build_tools(context):
            schema: Any = tool.parameters.get("properties", {})
            properties = schema.get("fields", {}).get("properties", {}) if schema else {}
            fields[tool.capability.reference.publication_id] = tuple(
                ResponderField(str(key), str(value.get("description", "")))
                for key, value in properties.items()
            )
        tools = []
        for item in context.layers[2].items:
            publication = item.reference.publication_id
            labels = tuple(label for _id, label in target_options(runtime, publication))
            step, action = _step_and_action(item.name)
            tools.append(
                ResponderTool(publication, labels, fields.get(publication, ()), step, action)
            )
        return tools

    def _record_follow_up(
        self,
        run: AgentRoutingEvaluationRun,
        index: int,
        conversation_id: UUID,
        number: int,
        turn_id: UUID,
        kind: FollowUpKind,
        text: str,
    ) -> None:
        body: dict[str, object] = {
            "id": uuid4(),
            "run_id": run.id,
            "case_index": index,
            "conversation_id": conversation_id,
            "round": number,
            "turn_id": turn_id,
            "kind": kind,
            "text": text,
            "created_at": datetime.now(UTC),
            "integrity_hash": "0" * 64,
        }
        item = AgentRoutingEvaluationFollowUp.model_validate(body)
        item = item.model_copy(
            update={"integrity_hash": snapshot_hash(item.model_dump(mode="json"))}
        )
        with (
            event_context(actor_id=run.actor_id, actor_kind="human", trace_id=run.trace_id),
            self.repository.transaction(),
        ):
            self.repository.add_follow_up(item)

    def _routing(self, run: AgentRoutingEvaluationRun) -> ConversationRouting:
        model = self.evaluations.model_policies.resolve(
            run.model_evidence.policy,
            pool="agent_runtime",
            task="intent_classification",
            environment="TEST",
        )
        if model.evidence != run.model_evidence:
            raise AgentError("routing_evaluation_source_mismatch")
        return ConversationRouting(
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

    def run_chat(self, identifier: UUID) -> None:
        """Routes one pending extra chat turn of a case conversation (intent only)."""
        require_standalone_dispatch()
        link = next(
            (item for item in self.repository.pending_chat_turns() if item.id == identifier), None
        )
        if link is None:
            return
        run = self.repository.run(link.run_id)
        self.capability_cache = None
        try:
            if self.sessions is not None:
                self.sessions.run(link.turn_id)
                return
            self._routing(run).run(link.turn_id)
        except Exception:  # noqa: BLE001 -- the turn is marked failed by routing; no provider text kept
            return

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
