"""One selected Query TEST scenario through actual Gateway delivery; never auto-deploy."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.dsh.profile import DshGatewayProfile, forwarding_payload
from agent_platform_api.events.context import event_context
from agent_platform_api.persistence.connection import require_standalone_dispatch

from .agent_session_worker import DshAgentSessionWorker
from .conversation_domain import ConversationRequest
from .errors import AgentError
from .invocation_dispatch import AgentInvocationDispatcher
from .invocation_domain import QueryInvocationRequest
from .invocations import AgentInvocationService
from .router import AgentRouter
from .routing import ConversationRouting
from .runtime_evidence import AgentRuntimeTesting
from .runtime_evidence_domain import (
    AgentRuntimeQueryCoverage,
    AgentRuntimeTestAttempt,
    AgentRuntimeTestClaim,
    AgentRuntimeTestDispatch,
    AgentRuntimeTestResult,
)
from .turn_domain import MessageRequest


class AgentRuntimeTestWorker:
    """Operator composition owns the endpoint/key; run accepts only a persisted claim ID."""

    def __init__(
        self,
        testing: AgentRuntimeTesting,
        invocations: AgentInvocationService,
        gateway_endpoint: str,
        context_key: bytes,
        *,
        profile: DshGatewayProfile = DshGatewayProfile.PLATFORM_FORWARDING,
        sessions: DshAgentSessionWorker | None = None,
    ) -> None:
        self.sessions = sessions
        self.testing, self.invocations = testing, invocations
        self.repository = testing.repository
        self._gateway_payload = forwarding_payload(profile)
        self.dispatcher = AgentInvocationDispatcher(
            invocations, gateway_endpoint, context_key, profile=profile
        )

    def run(self, identifier: UUID) -> AgentRuntimeTestResult:
        require_standalone_dispatch()
        with self.repository.transaction():
            claim = self.testing.admit(identifier)
            previous = self.repository.result(identifier)
            if previous is not None:
                self._visible_result(claim, previous)
                return previous
            attempt = self._attempt(claim)
        if self.sessions is not None:
            return self._run_session(identifier, claim, attempt)
        model = self.testing.model_policies.resolve(
            claim.model_evidence.policy,
            pool="agent_runtime",
            task="intent_classification",
            environment="TEST",
        )
        if model.evidence != claim.model_evidence:
            raise AgentError("agent_runtime_test_source_mismatch")
        base = self.invocations.routing
        # Do not trust arbitrary intent output or metadata from the injected callback service.
        # The worker owns actual classification through the current exact resolved binding.
        routing = ConversationRouting(
            base.repository,
            base.turns,
            AgentRouter(
                base.router.conversations,
                base.router.queries,
                model,
                actions=base.router.actions,
                knowledge=self.testing.knowledge,
            ),
            model_evidence=model.evidence.evidence_kind,
        )
        response = routing.run(attempt.turn_id)
        if (
            response.decision.outcome != "single_match"
            or len(response.decision.choices) != 1
            or response.decision.choices[0].kind != "Query"
        ):
            raise AgentError("agent_runtime_test_query_selection_required")
        selected = response.decision.choices[0].reference
        subject = Subject(claim.actor_id, SubjectKind.HUMAN)
        with (
            event_context(actor_id=claim.actor_id, actor_kind="human", trace_id=claim.trace_id),
            self.repository.transaction(),
        ):
            self.testing.admit(identifier)
            invocation = self.invocations.prepare_query(
                attempt.conversation_id,
                attempt.turn_id,
                QueryInvocationRequest(
                    publication_id=selected.publication_id,
                    idempotency_key=f"agent-test:{claim.id}",
                ),
                subject=subject,
                trace_id=claim.trace_id,
            )
            dispatch = self.repository.dispatch(identifier)
            if dispatch is None:
                dispatch = AgentRuntimeTestDispatch(
                    claim_id=claim.id,
                    attempt_id=attempt.id,
                    invocation_id=invocation.id,
                    invocation_hash=invocation.integrity_hash,
                    actor_id=claim.actor_id,
                    trace_id=claim.trace_id,
                    created_at=datetime.now(UTC),
                    integrity_hash="0" * 64,
                )
                dispatch = dispatch.model_copy(
                    update={"integrity_hash": snapshot_hash(dispatch.model_dump(mode="json"))}
                )
                self.repository.add_dispatch(dispatch)
            elif (dispatch.attempt_id, dispatch.invocation_id, dispatch.invocation_hash) != (
                attempt.id,
                invocation.id,
                invocation.integrity_hash,
            ):
                raise AgentError("agent_runtime_test_source_mismatch")
        # Both durable claim and its own invocation association committed before real network IO.
        delivered = self.dispatcher.dispatch(invocation.id)
        if delivered.status != "success" or delivered.code is not None or delivered.outcome_unknown:
            raise AgentError("agent_runtime_test_delivery_unproven")
        with (
            event_context(actor_id=claim.actor_id, actor_kind="human", trace_id=claim.trace_id),
            self.repository.transaction(),
        ):
            self.testing.admit(identifier)
            receipt = self.invocations.receipt(
                invocation.id, subject=subject, trace_id=claim.trace_id
            )
            if (
                self.repository.attempt(identifier) != attempt
                or self.repository.dispatch(identifier) != dispatch
                or self.invocations.repository.get(invocation.id) != invocation
                or delivered.data != receipt.model_dump(mode="json")
                or (delivered.execution_id, delivered.trace_id)
                != (invocation.execution_id, invocation.trace_id)
            ):
                raise AgentError("agent_runtime_test_source_mismatch")
            previous = self.repository.result(identifier)
            if previous is not None:
                self._visible_result(claim, previous)
                return previous
            if invocation.response_id is None or invocation.response_hash is None:
                raise AgentError("agent_runtime_test_session_source_unsupported")
            result = AgentRuntimeTestResult(
                id=uuid4(),
                claim_id=claim.id,
                claim_hash=claim.integrity_hash,
                attempt_id=attempt.id,
                conversation_id=attempt.conversation_id,
                turn_id=attempt.turn_id,
                response_id=invocation.response_id,
                response_hash=invocation.response_hash,
                invocation_id=invocation.id,
                invocation_hash=invocation.integrity_hash,
                execution_id=invocation.execution_id,
                receipt_ref=receipt.result_ref,
                receipt_hash=snapshot_hash(receipt.model_dump(mode="json")),
                model_evidence_hash=claim.model_evidence_hash,
                gateway_payload_sha256=self._gateway_payload,
                gateway_result_hash=snapshot_hash(delivered.model_dump(mode="json")),
                coverage=AgentRuntimeQueryCoverage(capability=selected, channel=claim.channel),
                actor_id=claim.actor_id,
                trace_id=claim.trace_id,
                created_at=datetime.now(UTC),
                integrity_hash="0" * 64,
            )
            result = result.model_copy(
                update={"integrity_hash": snapshot_hash(result.model_dump(mode="json"))}
            )
            self.repository.add_result(result)
            return result

    def _run_session(
        self, identifier: UUID, claim: AgentRuntimeTestClaim, attempt: AgentRuntimeTestAttempt
    ) -> AgentRuntimeTestResult:
        """Evidence is a successful Query tool call of one session turn for a claimed capability."""
        assert self.sessions is not None
        subject = Subject(claim.actor_id, SubjectKind.HUMAN)
        evidence = self.sessions.repository.turn_evidence(attempt.turn_id)
        if evidence is None:
            self.sessions.run(attempt.turn_id)
            evidence = self.sessions.repository.turn_evidence(attempt.turn_id)
        if evidence is None or evidence["ending"] != "completed":
            raise AgentError("agent_runtime_test_session_not_completed")
        allowed = [item.model_dump(mode="json") for item in claim.capabilities]
        call = next(
            (
                item
                for item in evidence["calls"]
                if item["kind"] == "Query"
                and item["status"] == "ok"
                and item["invocation_id"] is not None
                and item["capability"] in allowed
            ),
            None,
        )
        if call is None:
            raise AgentError("agent_runtime_test_query_selection_required")
        with (
            event_context(actor_id=claim.actor_id, actor_kind="human", trace_id=claim.trace_id),
            self.repository.transaction(),
        ):
            self.testing.admit(identifier)
            invocation = self.invocations.repository.get(call["invocation_id"])
            if invocation.tool_call_id != call["id"] or invocation.owner_id != claim.actor_id:
                raise AgentError("agent_runtime_test_source_mismatch")
            receipt = self.invocations.receipt(
                invocation.id, subject=subject, trace_id=claim.trace_id
            )
            dispatch = self.repository.dispatch(identifier)
            if dispatch is None:
                dispatch = AgentRuntimeTestDispatch(
                    claim_id=claim.id,
                    attempt_id=attempt.id,
                    invocation_id=invocation.id,
                    invocation_hash=invocation.integrity_hash,
                    actor_id=claim.actor_id,
                    trace_id=claim.trace_id,
                    created_at=datetime.now(UTC),
                    integrity_hash="0" * 64,
                )
                dispatch = dispatch.model_copy(
                    update={"integrity_hash": snapshot_hash(dispatch.model_dump(mode="json"))}
                )
                self.repository.add_dispatch(dispatch)
            previous = self.repository.result(identifier)
            if previous is not None:
                self._visible_result(claim, previous)
                return previous
            result = AgentRuntimeTestResult(
                id=uuid4(),
                claim_id=claim.id,
                claim_hash=claim.integrity_hash,
                attempt_id=attempt.id,
                conversation_id=attempt.conversation_id,
                turn_id=attempt.turn_id,
                tool_call_id=call["id"],
                invocation_id=invocation.id,
                invocation_hash=invocation.integrity_hash,
                execution_id=invocation.execution_id,
                receipt_ref=receipt.result_ref,
                receipt_hash=snapshot_hash(receipt.model_dump(mode="json")),
                model_evidence_hash=claim.model_evidence_hash,
                gateway_payload_sha256=self._gateway_payload,
                gateway_result_hash=snapshot_hash(receipt.model_dump(mode="json")),
                coverage=AgentRuntimeQueryCoverage(
                    capability=invocation.capability, channel=claim.channel
                ),
                actor_id=claim.actor_id,
                trace_id=claim.trace_id,
                created_at=datetime.now(UTC),
                integrity_hash="0" * 64,
            )
            result = result.model_copy(
                update={"integrity_hash": snapshot_hash(result.model_dump(mode="json"))}
            )
            self.repository.add_result(result)
            return result

    def _attempt(self, claim: AgentRuntimeTestClaim) -> AgentRuntimeTestAttempt:
        previous = self.repository.attempt(claim.id)
        if previous is not None:
            if previous.claim_hash != claim.integrity_hash:
                raise AgentError("agent_runtime_test_source_mismatch")
            return previous
        subject = Subject(claim.actor_id, SubjectKind.HUMAN)
        turns = self.invocations.routing.turns
        conversation = turns.conversations.create_test(
            ConversationRequest(
                configuration_id=claim.configuration_id,
                channel=claim.channel,
                title="Agent TEST Query scenario",
                idempotency_key=f"agent-test:{claim.id}",
            ),
            subject=subject,
            trace_id=claim.trace_id,
        )
        turn = turns.send(
            conversation.id,
            MessageRequest(
                expected_conversation_revision=conversation.revision,
                idempotency_key=f"agent-test:{claim.id}",
                text=claim.user_input,
            ),
            subject=subject,
            trace_id=claim.trace_id,
        )
        attempt = AgentRuntimeTestAttempt(
            id=uuid4(),
            claim_id=claim.id,
            claim_hash=claim.integrity_hash,
            conversation_id=conversation.id,
            turn_id=turn.id,
            actor_id=claim.actor_id,
            trace_id=claim.trace_id,
            created_at=datetime.now(UTC),
            integrity_hash="0" * 64,
        )
        attempt = attempt.model_copy(
            update={"integrity_hash": snapshot_hash(attempt.model_dump(mode="json"))}
        )
        self.repository.add_attempt(attempt)
        return attempt

    def _visible_result(self, claim: AgentRuntimeTestClaim, result: AgentRuntimeTestResult) -> None:
        receipt = self.invocations.receipt(
            result.invocation_id,
            subject=Subject(claim.actor_id, SubjectKind.HUMAN),
            trace_id=claim.trace_id,
        )
        if (
            result.claim_hash != claim.integrity_hash
            or result.model_evidence_hash != claim.model_evidence_hash
            or result.receipt_hash != snapshot_hash(receipt.model_dump(mode="json"))
        ):
            raise AgentError("agent_runtime_test_source_mismatch")
