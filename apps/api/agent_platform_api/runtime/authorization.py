from uuid import UUID

from agent_platform_api.authorization.domain import (
    AuthorizationContext,
    AuthorizationDecision,
    HumanTaskFacts,
    PermissionDomain,
    ResourceFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.repository import AccessRepository, PrincipalDirectory
from agent_platform_api.authorization.service import AuthorizationService

from .domain import BusinessInstance, RuntimeConflict, WorkflowDeployment
from .environment import WorkflowEnvironment, WorkflowExecutionBinding
from .repository import RuntimeRepository


class RuntimeAuthorization:
    """Current S1 facts and policies; trusted stored IDs, never client role claims."""

    def __init__(
        self,
        repository: AccessRepository,
        directory: PrincipalDirectory,
        authorization: AuthorizationService,
        *,
        runtime: RuntimeRepository | None = None,
        environment: WorkflowEnvironment = "TEST",
    ) -> None:
        self.repository, self.directory, self.authorization = repository, directory, authorization
        self.runtime, self.binding = runtime, WorkflowExecutionBinding(environment)

    def for_runtime(
        self, runtime: RuntimeRepository, environment: WorkflowEnvironment
    ) -> "RuntimeAuthorization":
        if self.runtime is not None and (
            self.runtime is not runtime or self.binding.environment != environment
        ):
            raise ValueError("workflow_authorization_binding_mismatch")
        return RuntimeAuthorization(
            self.repository,
            self.directory,
            self.authorization,
            runtime=runtime,
            environment=environment,
        )

    def instance_environment(self, instance: BusinessInstance) -> WorkflowEnvironment:
        if self.runtime is None:
            raise RuntimeConflict("workflow_environment_binding_required")
        return self.binding.instance(instance, self.runtime).environment

    def task_decision(
        self,
        subject: Subject,
        instance: BusinessInstance,
        task_id: UUID,
        action: str,
        facts: HumanTaskFacts,
        *,
        owner: Subject | None,
        trace_id: UUID,
    ) -> AuthorizationDecision:
        with self.repository.transaction():
            environment = self.instance_environment(instance)
            snapshot = self.repository.policy_snapshot()
            if not snapshot.initialized:
                raise AccessDeniedError()
            context = AuthorizationContext(
                self.directory.principal(subject),
                action,
                ResourceFacts(
                    "human_task",
                    PermissionDomain.BUSINESS,
                    task_id,
                    environment=environment,
                    business_id=instance.business_id,
                    business_version_id=instance.version_id,
                    owner=owner,
                    human_task=facts,
                ),
            )
            decision = self.authorization.authorize(
                context, snapshot.policies, policy_version=snapshot.version, trace_id=str(trace_id)
            )
            self.repository.append_audit(decision)
            return decision

    def require_deployment(
        self,
        subject: Subject,
        business_id: UUID,
        trace_id: UUID,
        *,
        environment: WorkflowEnvironment = "TEST",
    ) -> None:
        with self.repository.transaction():
            snapshot = self.repository.policy_snapshot()
            if not snapshot.initialized or subject.kind is not SubjectKind.HUMAN:
                raise AccessDeniedError()
            context = AuthorizationContext(
                self.directory.principal(subject),
                "deploy",
                ResourceFacts(
                    "workflow_deployment",
                    PermissionDomain.PLATFORM,
                    business_id,
                    environment=environment,
                ),
            )
            decision = self.authorization.authorize(
                context, snapshot.policies, policy_version=snapshot.version, trace_id=str(trace_id)
            )
            self.repository.append_audit(decision)
            if not decision.allowed:
                raise AccessDeniedError(decision)

    def require_start(
        self, subject: Subject, deployment: WorkflowDeployment, trace_id: UUID
    ) -> None:
        with self.repository.transaction():
            snapshot = self.repository.policy_snapshot()
            if not snapshot.initialized or subject.kind is not SubjectKind.HUMAN:
                raise AccessDeniedError()
            context = AuthorizationContext(
                self.directory.principal(subject),
                "execute",
                ResourceFacts(
                    "business_resource",
                    PermissionDomain.BUSINESS,
                    deployment.id,
                    environment=deployment.environment,
                    business_id=deployment.business_id,
                    business_version_id=deployment.version_id,
                    owner=subject,
                ),
            )
            decision = self.authorization.authorize(
                context, snapshot.policies, policy_version=snapshot.version, trace_id=str(trace_id)
            )
            self.repository.append_audit(decision)
            if not decision.allowed:
                raise AccessDeniedError(decision)

    def require_instance_read(
        self, subject: Subject, instance: BusinessInstance, trace_id: UUID
    ) -> None:
        with self.repository.transaction():
            environment = self.instance_environment(instance)
            snapshot = self.repository.policy_snapshot()
            if not snapshot.initialized:
                raise AccessDeniedError()
            context = AuthorizationContext(
                self.directory.principal(subject),
                "read",
                ResourceFacts(
                    "business_resource",
                    PermissionDomain.BUSINESS,
                    instance.id,
                    environment=environment,
                    business_id=instance.business_id,
                    business_version_id=instance.version_id,
                    owner=Subject(instance.applicant_id, SubjectKind.HUMAN),
                ),
            )
            decision = self.authorization.authorize(
                context, snapshot.policies, policy_version=snapshot.version, trace_id=str(trace_id)
            )
            self.repository.append_audit(decision)
            if not decision.allowed:
                raise AccessDeniedError(decision)
