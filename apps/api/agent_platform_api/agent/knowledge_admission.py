"""Call-local proof of current platform knowledge validation, never persisted or sent."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from uuid import UUID

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.business.domain import ResourceReference

from .errors import AgentError
from .knowledge import AgentKnowledge

_validated: ContextVar[tuple[ResourceReference, ...]] = ContextVar(
    "agent_knowledge_validated", default=()
)


def require_validated_knowledge(references: tuple[ResourceReference, ...]) -> None:
    if references and references != _validated.get():
        raise AgentError("agent_knowledge_policy_unresolved")


@contextmanager
def validated_knowledge(
    knowledge: AgentKnowledge | None,
    references: tuple[ResourceReference, ...],
    *,
    subject: Subject,
    trace_id: UUID,
) -> Iterator[None]:
    if references:
        if knowledge is None:
            raise AgentError("agent_knowledge_policy_unresolved")
        knowledge.validate(references, subject=subject, trace_id=trace_id)
    token = _validated.set(references)
    try:
        yield
    finally:
        _validated.reset(token)
