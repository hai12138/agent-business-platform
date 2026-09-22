from uuid import UUID, uuid4

from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.errors import AccessDeniedError

from .authorization import RuntimeAuthorization
from .domain import CommandReceipt, WorkflowDeployment
from .service import RuntimeService


class RuntimeApplication:
    """HTTP receives only server-verified actors and commits intents, never engine writes."""

    def __init__(self, access: AccessApplication, service: RuntimeService) -> None:
        self.access, self.service = access, service
        self.authorization = RuntimeAuthorization(
            access.repository, access.directory, access.authorization
        )

    def deploy(self, business_id: UUID, version_id: UUID, key: str) -> CommandReceipt:
        subject, trace = self.access.current_subject(), uuid4()
        self.authorization.require_deployment(subject, business_id, trace)
        return self.service.deploy(
            business_id, version_id, actor_id=subject.id, key=key, trace_id=trace
        )

    def receipt(self, command_id: UUID) -> CommandReceipt:
        receipt = self.service.repository.receipt(command_id)
        subject = self.access.current_subject()
        self.authorization.require_deployment(subject, receipt.business_id, uuid4())
        if subject.id != receipt.actor_id:
            raise AccessDeniedError()
        return receipt

    def deployment(self, deployment_id: UUID) -> WorkflowDeployment:
        deployment = self.service.repository.deployment(deployment_id)
        self.authorization.require_deployment(
            self.access.current_subject(), deployment.business_id, uuid4()
        )
        return deployment
