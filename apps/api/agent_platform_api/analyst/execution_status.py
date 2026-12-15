"""Read-only projection of an authorized Analyst Turn and its exact provider ledger."""

from hashlib import sha256
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, Field

from agent_platform_api.business.domain import Definition
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.provider_boundary import ANALYST_CHAT_ROUTE_EXECUTION_PROFILE
from agent_platform_api.provider_execution.domain import ExecutionError
from agent_platform_api.provider_execution.repository import ProviderExecutionRepository

from .domain import ProviderAnalystTurn, StoredAnalystTurn

ExecutionState = Literal[
    "not_started", "pending", "unknown", "blocked", "result_pending", "completed"
]


class AnalystExecutionStatus(Definition):
    conversation_id: UUID
    turn_id: UUID
    turn_revision: int = Field(strict=True, ge=1)
    execution_state: ExecutionState
    diagnostic_code: Literal["invalid_key", "timeout", "provider_rejected", "unknown"] | None
    completed_at: AwareDatetime | None
    # Why a provider call did not pass: the gateway's code and the vendor's own (sanitized) message.
    failure_code: str | None = Field(
        default=None, pattern=r"^[a-z][a-z0-9_]{2,79}$", exclude_if=lambda value: value is None
    )
    failure_detail: str | None = Field(
        default=None, max_length=300, exclude_if=lambda value: value is None
    )
    # The light routing call before the analysis is the turn's current job.
    phase: Literal["routing"] | None = Field(default=None, exclude_if=lambda value: value is None)


class ExecutionStatusConflict(ExecutionError):
    """Missing/mismatched retained associations, never an inferred pending state."""


class ExecutionStatusUnavailable(ExecutionError):
    """The existing read-only provider repository has not been configured."""


def execution_status(
    turn: StoredAnalystTurn, ledger: ProviderExecutionRepository | None
) -> AnalystExecutionStatus:
    # Caller must first authorize this exact Turn through AnalystApplication.get_turn.
    if not isinstance(turn, ProviderAnalystTurn):
        if turn.status == "accepted" and turn.job is None:
            state: Literal["not_started", "completed"] = "not_started"
        elif turn.status in {"questions", "proposal", "cancelled", "failed"}:
            state = "completed"
        else:
            raise ExecutionStatusConflict("analyst_execution_status_not_ready")
        return AnalystExecutionStatus(
            conversation_id=turn.conversation_id,
            turn_id=turn.id,
            turn_revision=turn.revision,
            execution_state=state,
            diagnostic_code=None,
            completed_at=None,
        )

    if ledger is None:
        raise ExecutionStatusUnavailable("analyst_execution_status_unavailable")
    job, context = turn.job, turn.job.context
    message = context.message
    if (
        job.turn_id != turn.id
        or context.business_id != turn.business_id
        or context.business_revision != turn.request.expected_business_revision
        or job.context_hash != snapshot_hash(context.model_dump(mode="json"))
        or message.id != turn.message_id
        or message.turn_id != turn.id
        or message.conversation_id != turn.conversation_id
        or message.owner_id != turn.owner_id
        or message.role != "user"
        or message.text != turn.request.text
        or not context.conversation_history
        or context.conversation_history[-1] != message
        or any(
            item.conversation_id != turn.conversation_id or item.owner_id != turn.owner_id
            for item in context.conversation_history
        )
    ):
        raise ExecutionStatusConflict("analyst_execution_status_not_ready")
    with ledger.transaction():
        admission = ledger.admission(job.provider_admission_id)
        claim = ledger.claim(job.id)
        if (
            admission is None
            or claim is None
            or admission.id != job.provider_admission_id
            or admission.business_id != turn.business_id
            or admission.business_revision != context.business_revision
            or admission.approved_context_hash != job.context_hash
            or claim.id != job.id
            or claim.source_id != job.id
            or claim.source != "analyst_job"
            or claim.admission_id != admission.id
            or claim.owner_id != admission.owner_id
            or (claim.requested_by or claim.owner_id) != turn.owner_id
            or claim.business_id != turn.business_id
            or claim.context_hash != job.context_hash
            or claim.evidence_hash
            != snapshot_hash(admission.configuration.evidence.model_dump(mode="json"))
        ):
            raise ExecutionStatusConflict("analyst_execution_status_not_ready")
        completion = ledger.completion(claim.id)
        if completion is not None and completion.claim_id != claim.id:
            raise ExecutionStatusConflict("analyst_execution_status_not_ready")
        if turn.status in {"questions", "proposal"}:
            result = turn.provider_result
            if (
                result is None
                or completion is None
                or completion.status != "passed"
                or result.receipt.claim_id != claim.id
                or result.job_id != job.id
                or result.turn_id != turn.id
                or result.context_hash != job.context_hash
                or completion.evidence_kind != result.receipt.evidence_kind
                or completion.output_hash != sha256(result.output_canonical.encode()).hexdigest()
            ):
                raise ExecutionStatusConflict("analyst_execution_status_not_ready")

    terminal = turn.status in {"questions", "proposal", "cancelled", "failed"}
    routing = (
        turn.status == "generating"
        and admission.configuration.execution_profile == ANALYST_CHAT_ROUTE_EXECUTION_PROFILE
    )
    outcome: ExecutionState
    if routing:
        # A routing call never ends the turn: the analysis follows whatever it answered.
        outcome = "pending"
    elif completion is not None and completion.status in {"unknown", "blocked"}:
        # Closed failure accounting takes priority over a later failed/cancelled Turn.
        outcome = completion.status
    elif terminal:
        outcome = "completed"
    else:
        outcome = "result_pending" if completion is not None else "pending"
    return AnalystExecutionStatus(
        conversation_id=turn.conversation_id,
        turn_id=turn.id,
        turn_revision=turn.revision,
        execution_state=outcome,
        diagnostic_code=completion.diagnostic_code
        if completion is not None and not routing
        else None,
        completed_at=completion.completed_at if completion is not None and not routing else None,
        failure_code=completion.failure_code if completion is not None and not routing else None,
        failure_detail=(
            completion.failure_detail if completion is not None and not routing else None
        ),
        phase="routing" if routing else None,
    )
