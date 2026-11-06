from uuid import UUID, uuid4

from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError

from .authorization import RuntimeAuthorization
from .domain import BusinessInstance, BusinessStart, CommandReceipt, WorkflowDeployment
from .service import RuntimeService
from .task_action_service import TaskActionService


class RuntimeApplication:
    """HTTP receives only server-verified actors and commits intents, never engine writes."""

    def __init__(
        self,
        access: AccessApplication,
        service: RuntimeService,
        tasks: TaskActionService | None = None,
    ) -> None:
        self.access, self.service = access, service
        self.tasks = tasks
        self.authorization = RuntimeAuthorization(
            access.repository,
            access.directory,
            access.authorization,
            runtime=service.repository,
            environment=service.binding.environment,
        )

    def deploy(self, business_id: UUID, version_id: UUID, key: str) -> CommandReceipt:
        subject, trace = self.access.current_subject(), uuid4()
        self.authorization.require_deployment(
            subject, business_id, trace, environment=self.service.binding.environment
        )
        return self.service.deploy(
            business_id, version_id, actor_id=subject.id, key=key, trace_id=trace
        )

    def receipt(self, command_id: UUID) -> CommandReceipt:
        receipt = self.service.repository.receipt(command_id)
        subject = self.access.current_subject()
        if subject.kind is not SubjectKind.HUMAN or subject.id != receipt.actor_id:
            raise AccessDeniedError()
        if receipt.kind == "task":
            if self.tasks is None:
                raise AccessDeniedError()
            return self.tasks.receipt(command_id, subject=subject, trace_id=uuid4())
        if receipt.kind == "deploy":
            deployment = self.service.binding.command(receipt, self.service.repository)
            self.authorization.require_deployment(
                subject, deployment.business_id, uuid4(), environment=deployment.environment
            )
        else:
            self.authorization.require_instance_read(
                subject, self.service.repository.instance(receipt.target_id), uuid4()
            )
        return receipt

    def start(self, request: BusinessStart) -> CommandReceipt:
        subject, trace = self.access.current_subject(), uuid4()
        deployment = self.service.repository.deployment(request.deployment_id)
        self.service.binding.require_deployment(deployment)
        self.authorization.require_start(subject, deployment, trace)
        return self.service.start(request, actor_id=subject.id, trace_id=trace)

    def instance(self, instance_id: UUID) -> BusinessInstance:
        instance = self.service.repository.instance(instance_id)
        self.authorization.require_instance_read(self.access.current_subject(), instance, uuid4())
        return instance

    def deployment(self, deployment_id: UUID) -> WorkflowDeployment:
        deployment = self.service.repository.deployment(deployment_id)
        self.service.binding.require_deployment(deployment)
        self.authorization.require_deployment(
            self.access.current_subject(),
            deployment.business_id,
            uuid4(),
            environment=deployment.environment,
        )
        return deployment
