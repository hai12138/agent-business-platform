"""Inert platform attempt governance; no engine, scheduler or admission implementation."""

from datetime import datetime, timedelta
from typing import Literal, Self
from uuid import UUID, uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

Status = Literal[
    "blocked", "queued", "dispatching", "pending_verification", "failed", "complete", "cancelled"
]
Action = Literal["queue", "claim", "expire", "cancel", "observe", "reconcile"]
Outcome = Literal["unknown", "running", "complete", "no_effect"]


class ProcessingConflict(Exception):
    """Finite local diagnostics, never an external provider error."""


class Closed(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Observation(Closed):
    generation_id: UUID
    attempt_id: UUID
    fence: UUID
    outcome: Outcome


class ProcessingState(Closed):
    intent_id: UUID
    generation_id: UUID
    asset_id: UUID
    source_revision: int = Field(ge=1, strict=True)
    state_revision: int = Field(default=1, ge=1, strict=True)
    state: Status = "blocked"
    attempt: int = Field(default=0, ge=0, strict=True)
    attempt_id: UUID | None = None
    fence: UUID | None = None
    lease_until: AwareDatetime | None = None
    cancel_requested: bool = False

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if (self.attempt == 0) != (self.attempt_id is None and self.fence is None):
            raise ValueError("invalid_attempt_identity")
        if self.attempt > 0 and (self.attempt_id is None or self.fence is None):
            raise ValueError("incomplete_attempt_identity")
        if self.state == "dispatching" and self.lease_until is None:
            raise ValueError("dispatch_requires_lease")
        if self.state in ("dispatching", "pending_verification", "failed", "complete"):
            if self.attempt == 0:
                raise ValueError("state_requires_attempt")
        if self.state == "blocked" and self.attempt != 0:
            raise ValueError("blocked_capture_has_no_attempt")
        if self.state == "cancelled" and not self.cancel_requested:
            raise ValueError("cancelled_requires_request")
        return self


def transition(
    state: ProcessingState,
    action: Action,
    now: datetime,
    *,
    lease_seconds: int = 60,
    observation: Observation | None = None,
) -> tuple[ProcessingState, Literal["applied", "stale"]]:
    """Trusted kernel only. Queue is NOT admission; no public production caller exists."""
    if now.tzinfo is None or now.utcoffset() is None:
        raise ProcessingConflict("timezone_required")
    values = state.model_dump()
    values["state_revision"] += 1
    disposition: Literal["applied", "stale"] = "applied"
    if action == "queue":
        if state.state not in ("blocked", "failed") or state.cancel_requested:
            raise ProcessingConflict("retry_requires_verified_no_effect")
        values.update(state="queued", lease_until=None)
    elif action == "claim":
        if state.state != "queued" or state.cancel_requested:
            raise ProcessingConflict("not_claimable")
        if type(lease_seconds) is not int or not 1 <= lease_seconds <= 300:
            raise ProcessingConflict("invalid_lease")
        values.update(
            state="dispatching",
            attempt=state.attempt + 1,
            attempt_id=uuid4(),
            fence=uuid4(),
            lease_until=now + timedelta(seconds=lease_seconds),
        )
    elif action == "expire":
        if state.state != "dispatching" or state.lease_until is None or now < state.lease_until:
            raise ProcessingConflict("lease_not_expired")
        values.update(state="pending_verification")
    elif action == "cancel":
        if state.state in ("complete", "cancelled"):
            raise ProcessingConflict("terminal_state")
        values.update(cancel_requested=True)
        values["state"] = (
            "cancelled"
            if state.state in ("blocked", "queued", "failed")
            else "pending_verification"
        )
    elif action in ("observe", "reconcile"):
        if observation is None or observation.generation_id != state.generation_id:
            raise ProcessingConflict("foreign_generation")
        exact = (observation.attempt_id, observation.fence) == (state.attempt_id, state.fence)
        active = (
            (
                state.state == "dispatching"
                and state.lease_until is not None
                and now < state.lease_until
            )
            if action == "observe"
            else state.state == "pending_verification"
        )
        if not exact or not active:
            disposition = "stale"
        else:
            values["state"] = {
                "unknown": "pending_verification",
                "running": "pending_verification",
                "complete": "complete",
                "no_effect": "cancelled" if state.cancel_requested else "failed",
            }[observation.outcome]
    else:
        raise ProcessingConflict("unsupported_action")
    return ProcessingState.model_validate(values), disposition
