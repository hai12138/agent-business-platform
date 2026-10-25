from typing import Protocol
from uuid import UUID

from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import Definition
from agent_platform_api.business.policy_audit import policy_admission

from .domain import CommandReceipt, WorkflowDeployment


class DispatchAdmission(Definition):
    authority: str
    reference_id: UUID


class DispatchAdmissionPort(Protocol):
    def require(self, admission: DispatchAdmission, receipt: CommandReceipt) -> None: ...


def require_admission(
    admission: DispatchAdmission | None,
    receipt: CommandReceipt,
    port: DispatchAdmissionPort | None,
) -> None:
    """Additional current-authority gate; never substitutes for the owning S3 checks."""
    if admission is not None:
        if port is None:
            raise AccessDeniedError()
        with policy_admission(receipt.id, receipt.state):
            port.require(admission, receipt)


class PluginRuntimeAdmission(Protocol):
    def admit(self, deployment: WorkflowDeployment, *, start: bool) -> None: ...
