"""Exact-source TEST routing evaluations; intent classification only, never invokes a capability."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.events.context import event_context

from .conversation_domain import ConversationRequest  # noqa: F401
from .domain import AssembledCapability
from .entry import AgentEntryService
from .errors import AgentError
from .knowledge import AgentKnowledge
from .model_policy import AgentTestModelPolicies
from .model_selection import agent_policy_reference
from .publication import BusinessPublicationService
from .routing_carry import routing_run
from .routing_domain import RoutingRepository
from .routing_evaluation_domain import (
    AgentRoutingEvaluationCaseConversation,
    AgentRoutingEvaluationChatTurn,
    AgentRoutingEvaluationListItem,
    AgentRoutingEvaluationOverride,
    AgentRoutingEvaluationReadback,
    AgentRoutingEvaluationRepository,
    AgentRoutingEvaluationRequest,
    AgentRoutingEvaluationResult,
    AgentRoutingEvaluationResultView,
    AgentRoutingEvaluationRun,
    CaseConversationItem,
    CaseMessageRequest,
    CaseOverrideRequest,
    RepairSource,
    RoutingGateReadback,
    active_overrides,
    effective_verdict,
    evaluation_state,
    result_category,
    routing_gate,
    summarize,
)
from .turn import ConversationTurns
from .turn_domain import MessageRequest


class AgentRoutingEvaluations:
    def __init__(
        self,
        repository: AgentRoutingEvaluationRepository,
        entry: AgentEntryService,
        publications: BusinessPublicationService,
        model_policies: AgentTestModelPolicies,
        *,
        knowledge: AgentKnowledge | None = None,
        routing: RoutingRepository | None = None,
        turns: ConversationTurns | None = None,
        session_view: Callable[[UUID], dict[str, Any] | None] | None = None,
    ) -> None:
        self.session_view = session_view
        self.repository, self.entry = repository, entry
        self.routing, self.turns = routing, turns
        self.publications = publications
        self.knowledge = knowledge
        self.model_policies = model_policies.with_knowledge(knowledge)

    def request(
        self,
        configuration_id: UUID,
        request: AgentRoutingEvaluationRequest,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> AgentRoutingEvaluationRun:
        request = AgentRoutingEvaluationRequest.model_validate(request.model_dump(mode="json"))
        # A retest repeats each failed case of its source run (twice), so its utterances repeat and
        # it may hold only negative cases; both rules are for an ordinary test set.
        retest = request.purpose == "retest"
        if not retest and len({item.utterance for item in request.cases}) != len(request.cases):
            raise AgentError("routing_evaluation_duplicate_utterance")
        if not retest and all(
            item.expected_publication_id is None and item.expected_data_qa_model_id is None
            for item in request.cases
        ):
            raise AgentError("routing_evaluation_positive_case_required")
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.repository.transaction(),
        ):
            admitted = self.entry.require_test_entry(
                configuration_id, request.channel, subject=subject, trace_id=trace_id
            )
            configuration, version = admitted.configuration, admitted.version
            if request.expected_configuration_revision != configuration.revision:
                raise AgentError("agent_runtime_revision_conflict")
            if version.configuration.extra_knowledge:
                if self.knowledge is None:
                    raise AgentError("agent_knowledge_policy_unresolved")
                self.knowledge.validate(
                    version.configuration.extra_knowledge, subject=subject, trace_id=trace_id
                )
            model = self.model_policies.resolve(
                agent_policy_reference(version.configuration),
                pool="agent_runtime",
                task="intent_classification",
                environment=configuration.environment,
            )
            data_qa_models = tuple(version.configuration.data_qa_models)
            if (not version.capabilities and not data_qa_models) or tuple(
                item.publication_id for item in version.capabilities
            ) != version.configuration.publication_ids:
                raise AgentError("routing_evaluation_source_mismatch")
            allowed = set(version.configuration.publication_ids)
            if any(
                item.expected_publication_id is not None
                and item.expected_publication_id not in allowed
                for item in request.cases
            ) or any(
                item.expected_data_qa_model_id is not None
                and item.expected_data_qa_model_id not in data_qa_models
                for item in request.cases
            ):
                raise AgentError("routing_evaluation_expected_capability_invalid")
            for reference in version.capabilities:
                candidate = self.publications.resolve_available(reference.publication_id)
                mapping = candidate.mapping
                current = AssembledCapability(
                    publication_id=reference.publication_id,
                    candidate_id=candidate.id,
                    digest=candidate.digest,
                    business_id=mapping.business_id,
                    business_version_id=mapping.business_version_id,
                    business_hash=candidate.business_hash,
                    capability_id=mapping.capability_id,
                    capability_version=candidate.declaration.version,
                )
                if current != reference:
                    raise AgentError("routing_evaluation_source_mismatch")
            evidence = model.evidence
            previous = self.repository.existing(
                configuration_id, subject.id, request.idempotency_key
            )
            if previous is not None:
                if (
                    previous.configuration_revision != configuration.revision
                    or previous.configuration_digest != configuration.digest
                    or previous.agent_version_id != version.id
                    or previous.agent_hash != version.integrity_hash
                    or previous.capabilities != version.capabilities
                    or previous.data_qa_models != data_qa_models
                    or previous.model_evidence != evidence
                    or previous.channel != request.channel
                    or previous.cases != request.cases
                    or previous.field_values != request.field_values
                    or previous.purpose != request.purpose
                    or previous.retest_of != request.retest_of
                    or previous.repair != request.repair
                ):
                    raise AgentError("routing_evaluation_idempotency_conflict")
                return previous
            if request.retest_of is not None:
                source = self.repository.run(request.retest_of)
                if (
                    source.actor_id != subject.id
                    or source.configuration_id != configuration.id
                    or source.agent_version_id != version.id
                    or source.purpose is not None
                    or any(
                        item.source_case_index is None
                        or item.source_case_index >= len(source.cases)
                        for item in request.cases
                    )
                ):
                    raise AgentError("routing_retest_source_invalid")
            if request.repair is not None:
                lineage = request.repair
                base = self.repository.run(lineage.base_run_id)
                diagnosed = self.repository.diagnosis_source(lineage.diagnosis_id)
                if (
                    base.actor_id != subject.id
                    or base.agent_id != version.agent_id
                    or base.agent_version_id != lineage.base_agent_version_id
                    or base.agent_version_id == version.id
                    or base.purpose is not None
                    or diagnosed != (base.id, subject.id)
                ):
                    raise AgentError("routing_repair_lineage_invalid")
            if self.repository.has_incomplete(configuration.id, subject.id):
                raise AgentError("routing_evaluation_in_progress")
            run = AgentRoutingEvaluationRun(
                id=uuid4(),
                configuration_id=configuration.id,
                configuration_revision=configuration.revision,
                configuration_digest=configuration.digest,
                agent_id=version.agent_id,
                agent_version_id=version.id,
                agent_hash=version.integrity_hash,
                capabilities=version.capabilities,
                data_qa_models=data_qa_models,
                model_evidence=evidence,
                model_evidence_hash=snapshot_hash(evidence.model_dump(mode="json")),
                channel=request.channel,
                cases=request.cases,
                idempotency_key=request.idempotency_key,
                field_values=request.field_values,
                purpose=request.purpose,
                retest_of=request.retest_of,
                repair=request.repair,
                actor_id=subject.id,
                trace_id=trace_id,
                created_at=datetime.now(UTC),
                integrity_hash="0" * 64,
            )
            run = run.model_copy(
                update={"integrity_hash": snapshot_hash(run.model_dump(mode="json"))}
            )
            self.repository.add_run(run)
            return run

    def read(
        self, identifier: UUID, *, subject: Subject, trace_id: UUID
    ) -> AgentRoutingEvaluationReadback:
        with self.repository.transaction():
            run = self._owned(identifier, subject=subject, trace_id=trace_id)
            results = self.repository.results(run.id)
            overrides = self.repository.overrides(run.id)
            return AgentRoutingEvaluationReadback(
                run=run,
                results=self.analysed(run, results, overrides),
                summary=summarize(run, results, overrides),
                state=evaluation_state(run, results),
                overrides=tuple(active_overrides(overrides).values()),
                follow_ups=self.repository.follow_ups(run.id),
                gate=routing_gate(run, results, overrides),
            )

    def analysed(
        self,
        run: AgentRoutingEvaluationRun,
        results: tuple[AgentRoutingEvaluationResult, ...],
        overrides: tuple[AgentRoutingEvaluationOverride, ...] = (),
    ) -> tuple[AgentRoutingEvaluationResultView, ...]:
        active = active_overrides(overrides)
        session_turns = [
            turn
            for result in results
            if result.response_id is None and result.turn_id is not None
            for turn in (result.turn_id, result.follow_up_turn_id)
            if turn is not None
        ]
        offers = self.repository.session_offers(session_turns) if session_turns else {}
        views = []
        for result in results:
            claim = (
                self.routing.claim_for_turn(result.turn_id)
                if self.routing is not None and result.turn_id is not None
                else None
            )
            presented = tuple(item.publication_id for item in claim.allowed) if claim else ()
            if claim is None and result.response_id is None and result.turn_id is not None:
                # Session turns have no routing claim: what the turns (the case and its follow-up)
                # really offered the model; an older run without that record keeps the run's own
                # capabilities as the approximation.
                recorded = [
                    offers[turn]
                    for turn in (result.turn_id, result.follow_up_turn_id)
                    if turn is not None and turn in offers
                ]
                if recorded:
                    presented = tuple(sorted(frozenset().union(*recorded), key=str))
                else:
                    presented = (
                        *(item.publication_id for item in run.capabilities),
                        *getattr(run, "data_qa_models", ()),
                    )
            case = run.cases[result.case_index]
            expected = case.expected_publication_id or getattr(
                case, "expected_data_qa_model_id", None
            )
            views.append(
                AgentRoutingEvaluationResultView(
                    **result.model_dump(),
                    presented_publication_ids=presented,
                    category=result_category(
                        expected,
                        result,
                        presented,
                        getattr(case, "expected_data_qa_model_id", None) is not None,
                    ),
                    verdict_effective=effective_verdict(
                        result.verdict, active.get(result.case_index)
                    ),
                    override=active.get(result.case_index),
                )
            )
        return tuple(views)

    def release_gate(
        self,
        configuration_id: UUID,
        assembly: Any,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> RoutingGateReadback | None:
        """The routing gate the release pre-check applies to this configuration's version: its own
        latest completed test, else the one it may carry over. Same read authority as the list."""
        with self.repository.transaction():
            configuration = self.entry.administration.read(
                configuration_id, subject=subject, trace_id=trace_id
            )
            self.entry.administration.authority.require_platform(
                subject, "agent_test_runtime", "read", configuration.agent_version_id, trace_id
            )
            version = assembly.version(
                configuration.agent_id,
                configuration.agent_version_id,
                subject=subject,
                trace_id=trace_id,
            )
            found = routing_run(
                self.repository, version, lambda: assembly.repository.versions(version.agent_id)
            )
            if found is None:
                return None
            gate = routing_gate(
                found.run,
                self.repository.results(found.run.id),
                self.repository.overrides(found.run.id),
            )
            return RoutingGateReadback(
                run_id=found.run.id,
                version_id=found.version.id,
                revision=found.version.revision,
                created_at=found.run.created_at,
                carried=found.carried,
                gate=gate,
            )

    def list(
        self,
        configuration_id: UUID,
        *,
        subject: Subject,
        trace_id: UUID,
        limit: int,
        offset: int,
    ) -> tuple[AgentRoutingEvaluationListItem, ...]:
        with self.repository.transaction():
            configuration = self.entry.administration.read(
                configuration_id, subject=subject, trace_id=trace_id
            )
            self.entry.administration.authority.require_platform(
                subject, "agent_test_runtime", "read", configuration.agent_version_id, trace_id
            )
            items = []
            for run in self.repository.runs(configuration_id, subject.id, limit, offset):
                results = self.repository.results(run.id)
                listed_overrides = self.repository.overrides(run.id)
                items.append(
                    AgentRoutingEvaluationListItem(
                        run=run,
                        summary=summarize(run, results, listed_overrides),
                        state=evaluation_state(run, results),
                        gate=routing_gate(run, results, listed_overrides),
                    )
                )
            return tuple(items)

    def admit(self, identifier: UUID) -> AgentRoutingEvaluationRun:
        """Trusted worker replay admission derives the Human from the retained request."""
        with self.repository.transaction():
            run = self.repository.run(identifier)
            current = self.request(
                run.configuration_id,
                AgentRoutingEvaluationRequest(
                    expected_configuration_revision=run.configuration_revision,
                    channel=run.channel,
                    cases=run.cases,
                    idempotency_key=run.idempotency_key,
                    field_values=run.field_values,
                    purpose=run.purpose,
                    retest_of=run.retest_of,
                    repair=run.repair,
                ),
                subject=Subject(run.actor_id, SubjectKind.HUMAN),
                trace_id=run.trace_id,
            )
            if current != run:
                raise AgentError("routing_evaluation_source_mismatch")
            return run

    def repair_source(self, identifier: UUID, *, subject: Subject, trace_id: UUID) -> RepairSource:
        """The recorded repair of a run, or for a run recorded before lineage existed the latest
        completed diagnosis of the same agent and person before it (only for the first run of
        a newer agent version)."""
        with self.repository.transaction():
            run = self._owned(identifier, subject=subject, trace_id=trace_id)
            if run.repair is not None:
                return RepairSource(**run.repair.model_dump(), inferred=False)
            found = self.repository.inferred_repair(run)
            if found is None:
                raise AgentError("repair_source_not_found")
            diagnosis_id, base_run_id, base_version = found
            return RepairSource(
                diagnosis_id=diagnosis_id,
                base_run_id=base_run_id,
                base_agent_version_id=base_version,
                inferred=True,
            )

    def _owned(
        self, identifier: UUID, *, subject: Subject, trace_id: UUID
    ) -> AgentRoutingEvaluationRun:
        run = self.repository.run(identifier)
        self.entry.administration.authority.require_platform(
            subject, "agent_test_runtime", "read", run.agent_version_id, trace_id
        )
        if run.actor_id != subject.id:
            raise AccessDeniedError()
        return run

    def _completed_case(
        self, identifier: UUID, index: int, *, subject: Subject, trace_id: UUID
    ) -> tuple[AgentRoutingEvaluationRun, AgentRoutingEvaluationResult]:
        run = self._owned(identifier, subject=subject, trace_id=trace_id)
        results = self.repository.results(run.id)
        if evaluation_state(run, results) != "completed":
            raise AgentError("routing_evaluation_run_incomplete")
        result = next((item for item in results if item.case_index == index), None)
        if result is None or not 0 <= index < len(run.cases):
            raise AgentError("routing_evaluation_case_not_found")
        return run, result

    def _finished_case(
        self, identifier: UUID, index: int, *, subject: Subject, trace_id: UUID
    ) -> tuple[AgentRoutingEvaluationRun, AgentRoutingEvaluationResult]:
        run = self._owned(identifier, subject=subject, trace_id=trace_id)
        result = next(
            (item for item in self.repository.results(run.id) if item.case_index == index), None
        )
        if result is None and 0 <= index < len(run.cases):
            raise AgentError("routing_evaluation_run_incomplete")
        if result is None:
            raise AgentError("routing_evaluation_case_not_found")
        return run, result

    def case_conversation(
        self, identifier: UUID, index: int, *, subject: Subject, trace_id: UUID
    ) -> AgentRoutingEvaluationCaseConversation:
        with self.repository.transaction():
            run, result = self._finished_case(identifier, index, subject=subject, trace_id=trace_id)
            if self.turns is None or self.routing is None or result.conversation_id is None:
                return AgentRoutingEvaluationCaseConversation(
                    run_id=run.id, case_index=index, items=()
                )
            messages = {
                item.turn_id: item
                for item in self.turns.messages(
                    result.conversation_id, subject=subject, trace_id=trace_id
                )
            }
            order: list[tuple[UUID, str]] = []
            if result.turn_id is not None:
                order.append((result.turn_id, "initial"))
            rounds = [
                item for item in self.repository.follow_ups(run.id) if item.case_index == index
            ]
            if rounds:
                order.extend((item.turn_id, "follow_up") for item in rounds)
            elif result.follow_up_turn_id is not None:
                order.append((result.follow_up_turn_id, "follow_up"))
            order.extend(
                (link.turn_id, "chat") for link in self.repository.chat_turns(run.id, index)
            )
            items = []
            for turn_id, kind in order:
                message = messages.get(turn_id)
                turn = self.turns.repository.get(turn_id)
                session = self.session_view(turn_id) if self.session_view else None
                if session is not None:
                    texts = [i["text"] for i in session["items"] if i["kind"] == "text"]
                    tools = [
                        i.get("capability_name") or "业务能力"
                        for i in session["items"]
                        if i["kind"] == "tool"
                    ]
                    items.append(
                        CaseConversationItem(
                            turn_id=turn_id,
                            kind=kind,  # type: ignore[arg-type]
                            user_text=message.text if message else "",
                            state="completed"
                            if session["run_status"] == "completed"
                            else turn.status
                            if turn.status in ("failed", "cancelled")
                            else "pending",
                            response_text="\n".join(texts) or None,
                            outcome="single_match" if tools else "no_match",
                            selected_names=tuple(tools[:1]),
                            clarification=None,
                        )
                    )
                    continue
                response = self.routing.response(turn_id)
                items.append(
                    CaseConversationItem(
                        turn_id=turn_id,
                        kind=kind,  # type: ignore[arg-type]
                        user_text=message.text if message else "",
                        state="completed"
                        if response
                        else turn.status
                        if turn.status in ("failed", "cancelled")
                        else "pending",
                        response_text=response.text if response else None,
                        outcome=response.decision.outcome if response else None,
                        selected_names=tuple(c.name for c in response.decision.choices)
                        if response
                        else (),
                        clarification=response.decision.clarification if response else None,
                    )
                )
            return AgentRoutingEvaluationCaseConversation(
                run_id=run.id, case_index=index, items=tuple(items)
            )

    def post_message(
        self,
        identifier: UUID,
        index: int,
        request: CaseMessageRequest,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> AgentRoutingEvaluationChatTurn:
        request = CaseMessageRequest.model_validate(request.model_dump(mode="json"))
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.repository.transaction(),
        ):
            run, result = self._completed_case(
                identifier, index, subject=subject, trace_id=trace_id
            )
            if self.turns is None or result.conversation_id is None:
                raise AgentError("routing_evaluation_case_has_no_conversation")
            key = f"routing-eval-chat:{run.id}:{index}:{request.idempotency_key}"
            conversation = self.turns.conversations.get(
                result.conversation_id, subject=subject, trace_id=trace_id
            )
            existing = self.turns.repository.existing(conversation.id, key)
            if existing is None and self.repository_pending(run.id, index):
                raise AgentError("routing_evaluation_chat_pending")
            turn = self.turns.send(
                conversation.id,
                MessageRequest(
                    expected_conversation_revision=conversation.revision,
                    idempotency_key=key,
                    text=request.text,
                ),
                subject=subject,
                trace_id=trace_id,
            )
            known = next(
                (
                    item
                    for item in self.repository.chat_turns(run.id, index)
                    if item.turn_id == turn.id
                ),
                None,
            )
            if known is not None:
                return known
            link = AgentRoutingEvaluationChatTurn(
                id=uuid4(),
                run_id=run.id,
                case_index=index,
                conversation_id=conversation.id,
                turn_id=turn.id,
                actor_id=subject.id,
                trace_id=trace_id,
                created_at=datetime.now(UTC),
            )
            self.repository.add_chat_turn(link)
            return link

    def repository_pending(self, run_id: UUID, index: int) -> bool:
        assert self.turns is not None
        return any(
            self.turns.repository.get(link.turn_id).status in ("accepted", "routing")
            for link in self.repository.chat_turns(run_id, index)
        )

    def override(
        self,
        identifier: UUID,
        index: int,
        request: CaseOverrideRequest,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> AgentRoutingEvaluationOverride:
        request = CaseOverrideRequest.model_validate(request.model_dump(mode="json"))
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.repository.transaction(),
        ):
            run, result = self._completed_case(
                identifier, index, subject=subject, trace_id=trace_id
            )
            previous = self.repository.existing_override(
                run.id, subject.id, request.idempotency_key
            )
            if previous is not None:
                if (previous.case_index, previous.action, previous.reason) != (
                    index,
                    request.action,
                    request.reason,
                ):
                    raise AgentError("routing_evaluation_override_idempotency_conflict")
                return previous
            active = active_overrides(self.repository.overrides(run.id))
            if request.action == "pass" and (
                result.verdict not in ("failed", "error") or index in active
            ):
                raise AgentError("routing_evaluation_override_not_allowed")
            if request.action == "revoke" and index not in active:
                raise AgentError("routing_evaluation_override_not_allowed")
            item = AgentRoutingEvaluationOverride(
                id=uuid4(),
                run_id=run.id,
                run_hash=run.integrity_hash,
                case_index=index,
                action=request.action,
                reason=request.reason,
                idempotency_key=request.idempotency_key,
                actor_id=subject.id,
                trace_id=trace_id,
                created_at=datetime.now(UTC),
                integrity_hash="0" * 64,
            )
            item = item.model_copy(
                update={"integrity_hash": snapshot_hash(item.model_dump(mode="json"))}
            )
            self.repository.add_override(item)
            return item
