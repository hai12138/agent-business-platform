"""Confirmed conversation writes: dispatch outside any transaction, then verify once."""

from uuid import UUID

from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.capability.errors import CapabilityError
from agent_platform_api.persistence.invocation_repository import PostgresInvocationRepository

from .action_execution import ConversationActionExecution


class EnterpriseActionWorker:
    """Bounded and idempotent: the ledger dispatches a queued call once; verification is single."""

    def __init__(
        self, execution: ConversationActionExecution, invocations: PostgresInvocationRepository
    ) -> None:
        self.execution, self.invocations = execution, invocations

    def run_once(self, limit: int = 20) -> tuple[UUID, ...]:
        done = []
        for identity in self.invocations.pending_conversation_actions(limit):
            if self.run(identity):
                done.append(identity)
        return tuple(done)

    def run(self, invocation_id: UUID) -> bool:
        """Returns True when this call dispatched or verified the invocation."""
        runtime = self.execution.enterprise.capabilities if self.execution.enterprise else None
        value = self.invocations.get(invocation_id)
        if runtime is None or value.command.origin != "conversation_action":
            return False
        try:
            if value.state == "queued":
                runtime.dispatch(invocation_id, context_guard=self.execution.guard_enterprise)
                if self.invocations.get(invocation_id).state == "result_unknown":
                    runtime.verify_once(invocation_id, trace_id=value.command.trace_id)
            elif value.state == "result_unknown":
                runtime.verify_once(invocation_id, trace_id=value.command.trace_id)
            else:
                return False
        except (CapabilityError, AccessDeniedError):
            return False
        return True
