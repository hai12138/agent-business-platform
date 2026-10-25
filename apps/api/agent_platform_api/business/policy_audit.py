"""Internal runtime decision facts; no policy contents or public management endpoint."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime
from typing import Literal
from uuid import UUID

from .domain import Definition

AuditPhase = Literal[
    "capability", "pending", "dispatching", "outcome_unknown", "succeeded", "failed"
]


class PolicyRuntimeAudit(Definition):
    id: UUID
    actor_id: UUID
    business_id: UUID
    business_version_id: UUID
    capability_id: UUID
    policy_id: UUID
    requested_version: str
    definition_version: int | None
    head_etag: int | None
    authority_version: int
    command_id: UUID | None
    phase: AuditPhase
    decision: Literal["allow", "deny"]
    decision_code: str
    trace_id: UUID
    observed_at: datetime
    transaction_rolled_back: bool = False


_context: ContextVar[tuple[UUID | None, AuditPhase]] = ContextVar(
    "policy_admission_context", default=(None, "capability")
)


def current_policy_admission() -> tuple[UUID | None, AuditPhase]:
    return _context.get()


@contextmanager
def policy_admission(command_id: UUID, phase: AuditPhase) -> Iterator[None]:
    token = _context.set((command_id, phase))
    try:
        yield
    finally:
        _context.reset(token)
