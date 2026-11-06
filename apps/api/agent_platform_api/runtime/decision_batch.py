"""Per-request memoization for list projections inside one owner platform transaction.

The security latch already freezes policies, principals and deployment facts for the
owning transaction, so reusing them within that exact connection is equivalent to
re-reading. The memo never crosses a connection boundary and audits are buffered until
the outermost scope exits normally, then written as one batch inside the same transaction.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from uuid import UUID

from agent_platform_api.authorization.domain import (
    AuthorizationDecision,
    PrincipalFacts,
    Subject,
)
from agent_platform_api.authorization.repository import (
    AccessRepository,
    PolicySnapshot,
)
from agent_platform_api.persistence.connection import _active

from .domain import BusinessInstance, WorkflowDeployment
from .tasks import HumanTask


@dataclass
class RuntimeDecisionBatch:
    """Memo tables and the audit buffer bound to one owner platform connection."""

    connection: object
    repository: AccessRepository
    audits: list[AuthorizationDecision] = field(default_factory=list)
    policies: PolicySnapshot | None = None
    principals: dict[Subject, PrincipalFacts] = field(default_factory=dict)
    deployments: dict[tuple[UUID, UUID], WorkflowDeployment] = field(default_factory=dict)
    instances: dict[UUID, BusinessInstance] = field(default_factory=dict)
    tasks: dict[UUID, HumanTask] = field(default_factory=dict)


_batch: ContextVar[RuntimeDecisionBatch | None] = ContextVar(
    "runtime_decision_batch", default=None
)


def active_batch() -> RuntimeDecisionBatch | None:
    """The open batch only while the same owner connection still holds the latch."""
    batch = _batch.get()
    if batch is None:
        return None
    current = _active.get()
    if current is None or current[1] is not batch.connection:
        return None
    return batch


@contextmanager
def runtime_decision_batch(
    repository: AccessRepository,
) -> Iterator[RuntimeDecisionBatch]:
    """Memoize authority reads and buffer audits for one owner platform transaction.

    Nested scopes reuse the outermost batch and only the outermost exit flushes audits.
    An exception drops the buffer; the owning transaction rolls back as before.
    """
    current = _active.get()
    if current is None:
        raise RuntimeError("runtime_decision_batch_requires_transaction")
    existing = _batch.get()
    if existing is not None and existing.connection is current[1]:
        yield existing
        return
    batch = RuntimeDecisionBatch(current[1], repository)
    token = _batch.set(batch)
    try:
        try:
            yield batch
        except BaseException:
            batch.audits.clear()
            raise
        if batch.audits:
            batch.repository.append_audits(batch.audits)
    finally:
        _batch.reset(token)
