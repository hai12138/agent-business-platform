"""Read-only instance integration status; no provider output or dispatch authority."""

from typing import Protocol
from uuid import UUID

from agent_platform_api.runtime.domain import BusinessInstance
from agent_platform_api.runtime.queries import IntegrationStatus

from .errors import CapabilityConflict
from .invocation import Invocation
from .workflow_types import WorkflowCapabilityOccurrence


class OccurrenceReader(Protocol):
    def list(self, instance_id: UUID) -> tuple[WorkflowCapabilityOccurrence, ...]: ...


class InvocationReader(Protocol):
    def get(self, invocation_id: UUID) -> Invocation: ...


class WorkflowIntegrationStatus:
    def __init__(self, occurrences: OccurrenceReader, invocations: InvocationReader) -> None:
        self.occurrences, self.invocations = occurrences, invocations

    def __call__(self, instance: BusinessInstance) -> IntegrationStatus:
        states: set[IntegrationStatus] = {instance.integration_status}
        for link in self.occurrences.list(instance.id):
            value = self.invocations.get(link.invocation_id)
            command = value.command
            if (
                link.instance_id,
                command.instance_id,
                command.business_id,
                command.business_version_id,
                command.deployment_id,
                command.node_id,
            ) != (
                instance.id,
                instance.id,
                instance.business_id,
                instance.version_id,
                instance.deployment_id,
                link.node_id,
            ):
                raise CapabilityConflict("workflow_invocation_association")
            if value.state == "result_unknown" or link.state == "unknown":
                states.add("outcome_unknown")
            elif value.state in ("failed", "rejected"):
                states.add("failed")
            elif value.state != "verified" or link.state != "resumed":
                states.add("pending")
        # An earlier successful exchange cannot hide another unresolved branch.
        return next(
            state
            for state in ("outcome_unknown", "failed", "pending", "succeeded")
            if state in states
        )
