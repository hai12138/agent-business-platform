"""Owner administration projection of retained TEST facts; never runs or retries a worker."""

from collections.abc import Callable
from typing import Any, Literal
from uuid import UUID

from pydantic import Field

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.business.domain import Definition
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.events.context import event_context

from .errors import AgentError
from .invocation_domain import AgentInvocation
from .invocations import AgentInvocationService
from .runtime_evidence import AgentRuntimeTesting
from .runtime_evidence_domain import (
    AgentRuntimeTestAttempt,
    AgentRuntimeTestClaim,
    AgentRuntimeTestDispatch,
    AgentRuntimeTestResult,
)
from .turn import ConversationTurns


class AgentRuntimeTestReadback(Definition):
    claim: AgentRuntimeTestClaim
    attempt: AgentRuntimeTestAttempt | None
    dispatch: AgentRuntimeTestDispatch | None
    result: AgentRuntimeTestResult | None
    # A view of existing records, not a new durable TEST state machine.
    state: Literal[
        "requested",
        "accepted",
        "routing",
        "failed",
        "cancelled",
        "routing_completed",
        "outcome_unproven",
        "passed",
    ]
    source_matches_current_configuration: bool
    session: dict[str, Any] | None = Field(default=None, exclude_if=lambda value: value is None)


class AgentRuntimeTestReadbackService:
    def __init__(
        self,
        testing: AgentRuntimeTesting,
        turns: ConversationTurns,
        invocations: AgentInvocationService,
        session_view: Callable[[UUID], dict[str, Any] | None] | None = None,
    ) -> None:
        self.testing, self.turns, self.invocations = testing, turns, invocations
        self.session_view = session_view

    def read(
        self, identifier: UUID, *, subject: Subject, trace_id: UUID
    ) -> AgentRuntimeTestReadback:
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.testing.repository.transaction(),
        ):
            claim = self.testing.read(identifier, subject=subject, trace_id=trace_id)
            configuration = self.testing.entry.administration.read(
                claim.configuration_id, subject=subject, trace_id=trace_id
            )
            matches = (
                configuration.revision,
                configuration.digest,
                configuration.agent_id,
                configuration.agent_version_id,
                configuration.agent_hash,
            ) == (
                claim.configuration_revision,
                claim.configuration_digest,
                claim.agent_id,
                claim.agent_version_id,
                claim.agent_hash,
            )
            repository = self.testing.repository
            invocation: AgentInvocation | None = None
            attempt, dispatch, result = (
                repository.attempt(identifier),
                repository.dispatch(identifier),
                repository.result(identifier),
            )
            state: Literal[
                "requested",
                "accepted",
                "routing",
                "failed",
                "cancelled",
                "routing_completed",
                "outcome_unproven",
                "passed",
            ] = "requested"
            if attempt is None:
                if dispatch is not None or result is not None:
                    raise AgentError("agent_runtime_test_source_mismatch")
            else:
                if (attempt.claim_id, attempt.claim_hash, attempt.actor_id, attempt.trace_id) != (
                    claim.id,
                    claim.integrity_hash,
                    claim.actor_id,
                    claim.trace_id,
                ):
                    raise AgentError("agent_runtime_test_source_mismatch")
                turn = self.turns.get(
                    attempt.conversation_id, attempt.turn_id, subject=subject, trace_id=trace_id
                )
                if (turn.agent_version_id, turn.agent_hash) != (
                    claim.agent_version_id,
                    claim.agent_hash,
                ):
                    raise AgentError("agent_runtime_test_source_mismatch")
                state = "routing_completed" if turn.status == "completed" else turn.status
                if dispatch is not None:
                    if (
                        dispatch.claim_id,
                        dispatch.attempt_id,
                        dispatch.actor_id,
                        dispatch.trace_id,
                    ) != (claim.id, attempt.id, claim.actor_id, claim.trace_id):
                        raise AgentError("agent_runtime_test_source_mismatch")
                    invocation = self.invocations.repository.get(dispatch.invocation_id)
                    if (
                        invocation.integrity_hash != dispatch.invocation_hash
                        or (invocation.conversation_id, invocation.turn_id, invocation.owner_id)
                        != (attempt.conversation_id, attempt.turn_id, claim.actor_id)
                        or (invocation.agent_version_id, invocation.agent_hash, invocation.trace_id)
                        != (claim.agent_version_id, claim.agent_hash, claim.trace_id)
                        or invocation.capability not in claim.capabilities
                    ):
                        raise AgentError("agent_runtime_test_source_mismatch")
                    if result is None and turn.status == "completed":
                        # A prepared dispatch cannot prove Gateway delivery or a trusted result.
                        state = "outcome_unproven"
                if result is not None:
                    if dispatch is None or invocation is None or turn.status != "completed":
                        raise AgentError("agent_runtime_test_source_mismatch")
                    receipt = self.invocations.receipt(
                        dispatch.invocation_id, subject=subject, trace_id=trace_id
                    )
                    if (
                        (result.claim_id, result.claim_hash, result.attempt_id)
                        != (claim.id, claim.integrity_hash, attempt.id)
                        or (result.conversation_id, result.turn_id)
                        != (attempt.conversation_id, attempt.turn_id)
                        or (result.invocation_id, result.invocation_hash)
                        != (dispatch.invocation_id, dispatch.invocation_hash)
                        or (result.response_id, result.response_hash)
                        != (invocation.response_id, invocation.response_hash)
                        or (result.actor_id, result.trace_id, result.model_evidence_hash)
                        != (claim.actor_id, claim.trace_id, claim.model_evidence_hash)
                        or (result.execution_id, result.receipt_ref, result.receipt_hash)
                        != (
                            receipt.execution_id,
                            receipt.result_ref,
                            snapshot_hash(receipt.model_dump(mode="json")),
                        )
                        or result.coverage.channel != claim.channel
                        or result.coverage.capability != invocation.capability
                    ):
                        raise AgentError("agent_runtime_test_source_mismatch")
                    state = "passed"
            session = None
            if attempt is not None and self.session_view is not None:
                view = self.session_view(attempt.turn_id)
                if view is not None:
                    texts = [i["text"] for i in view["items"] if i["kind"] == "text"]
                    reason = None
                    if result is None and view["run_status"] == "completed":
                        called = any(
                            i["kind"] == "tool" and i["tool_kind"] == "Query" for i in view["items"]
                        )
                        reason = "query_error" if called else "no_query_call"
                    session = {
                        "run_status": view["run_status"],
                        "reply": "\n".join(texts) or None,
                        "reason": reason,
                        "items": view["items"],
                    }
            return AgentRuntimeTestReadback(
                claim=claim,
                attempt=attempt,
                dispatch=dispatch,
                result=result,
                state=state,
                source_matches_current_configuration=matches,
                session=session,
            )
