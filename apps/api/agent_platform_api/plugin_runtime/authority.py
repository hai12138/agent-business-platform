"""Reuse current independent Business permissions and original instance/task reads."""

from uuid import UUID

from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import (
    AuthorizationContext,
    PermissionDomain,
    ResourceFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.runtime.domain import WorkflowDeployment
from agent_platform_api.runtime.task_action_service import TaskActionService


class NotificationAuthority:
    def __init__(self, access: AccessApplication, tasks: TaskActionService) -> None:
        self.access, self.tasks = access, tasks

    def require(
        self,
        actor: Subject,
        action: str,
        deployment: WorkflowDeployment,
        trace: UUID,
        *,
        resource: str = "plugin_runtime",
        identity: UUID | None = None,
        owner: UUID | None = None,
    ) -> None:
        expected = SubjectKind.SERVICE if action == "reconcile" else SubjectKind.HUMAN
        if actor.kind != expected:
            raise AccessDeniedError()
        snapshot = self.access.repository.policy_snapshot()
        if not snapshot.initialized or deployment.environment != "TEST":
            raise AccessDeniedError()
        decision = self.access.authorization.authorize(
            AuthorizationContext(
                self.access.directory.principal(actor),
                action,
                ResourceFacts(
                    resource,
                    PermissionDomain.BUSINESS,
                    identity or deployment.id,
                    environment="TEST",
                    business_id=deployment.business_id,
                    business_version_id=deployment.version_id,
                    owner=Subject(owner, SubjectKind.HUMAN) if owner else None,
                ),
            ),
            snapshot.policies,
            policy_version=snapshot.version,
            trace_id=str(trace),
        )
        self.access.repository.append_audit(decision)
        if not decision.allowed:
            raise AccessDeniedError(decision)

    def recipient(self, actor: Subject, task_id: UUID, trace: UUID) -> None:
        task = self.tasks.read(task_id, subject=actor, trace_id=trace)
        instance = self.tasks.human.runtime.instance(task.instance_id)
        self.tasks.human.authorization.require_instance_read(actor, instance, trace)
