from datetime import UTC, datetime
from uuid import UUID

from agent_platform_api.authorization.domain import (
    AuthorizationContext,
    AuthorizationDecision,
    HumanTaskFacts,
    PermissionDomain,
    PrincipalFacts,
    ResourceFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.repository import (
    AccessRepository,
    PolicySnapshot,
    PrincipalDirectory,
)
from agent_platform_api.authorization.service import AuthorizationService

from .assignment import subject_matches
from .decision_batch import active_batch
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

    def _snapshot(self) -> PolicySnapshot:
        batch = active_batch()
        if batch is not None:
            if batch.policies is None:
                batch.policies = self.repository.policy_snapshot()
            return batch.policies
        return self.repository.policy_snapshot()

    def _principal(self, subject: Subject) -> PrincipalFacts:
        batch = active_batch()
        if batch is not None:
            if subject not in batch.principals:
                batch.principals[subject] = self.directory.principal(subject)
            return batch.principals[subject]
        return self.directory.principal(subject)

    def _deployment(self, instance: BusinessInstance) -> WorkflowDeployment:
        if self.runtime is None:
            raise RuntimeConflict("workflow_environment_binding_required")
        batch = active_batch()
        key = (instance.id, instance.deployment_id)
        if batch is not None and key in batch.deployments:
            return batch.deployments[key]
        deployment = self.binding.instance(instance, self.runtime)
        if batch is not None:
            batch.deployments[key] = deployment
        return deployment

    def _audit(self, decision: AuthorizationDecision) -> None:
        batch = active_batch()
        if batch is not None:
            batch.audits.append(decision)
        else:
            self.repository.append_audit(decision)

    def instance_environment(self, instance: BusinessInstance) -> WorkflowEnvironment:
        return self._deployment(instance).environment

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
            snapshot = self._snapshot()
            if not snapshot.initialized:
                raise AccessDeniedError()
            context = AuthorizationContext(
                self._principal(subject),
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
            self._audit(decision)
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
            snapshot = self._snapshot()
            if not snapshot.initialized or subject.kind is not SubjectKind.HUMAN:
                raise AccessDeniedError()
            context = AuthorizationContext(
                self._principal(subject),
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
            self._audit(decision)
            if not decision.allowed:
                raise AccessDeniedError(decision)

    def require_start(
        self, subject: Subject, deployment: WorkflowDeployment, trace_id: UUID
    ) -> None:
        with self.repository.transaction():
            snapshot = self._snapshot()
            if not snapshot.initialized or subject.kind is not SubjectKind.HUMAN:
                raise AccessDeniedError()
            principal = self._principal(subject)
            context = AuthorizationContext(
                principal,
                "execute",
                ResourceFacts(
                    "business_resource",
                    PermissionDomain.BUSINESS,
                    deployment.id,
                    environment=deployment.environment,
                    business_id=deployment.business_id,
                    business_version_id=deployment.version_id,
                    owner=subject,
                    initiator_allowed=self._initiator_allowed(principal, deployment),
                ),
            )
            decision = self.authorization.authorize(
                context, snapshot.policies, policy_version=snapshot.version, trace_id=str(trace_id)
            )
            self._audit(decision)
            if not decision.allowed:
                raise AccessDeniedError(decision)

    def holds_all_tenants(self, subject: Subject) -> bool:
        with self.repository.transaction():
            snapshot = self._snapshot()
            return self.authorization.holds_all_tenants(
                self._principal(subject), snapshot.policies, self.binding.environment
            )

    def _initiator_allowed(
        self, principal: PrincipalFacts, deployment: WorkflowDeployment
    ) -> bool | None:
        """None when the Business declares no start scope (every tenant member may start)."""
        lookup = getattr(self.runtime, "start_scope", None)
        scope = lookup(deployment.business_id, deployment.version_id) if lookup else ()
        if not scope:
            return None
        now = datetime.now(UTC)
        return any(subject_matches(principal, subject, now, None) for subject in scope)

    def require_instance_read(
        self, subject: Subject, instance: BusinessInstance, trace_id: UUID
    ) -> None:
        with self.repository.transaction():
            environment = self.instance_environment(instance)
            snapshot = self._snapshot()
            if not snapshot.initialized:
                raise AccessDeniedError()
            lookup = getattr(self.runtime, "instance_participants", None)
            participants = tuple(lookup(instance.id)) if lookup is not None else ()
            candidates_of = getattr(self.runtime, "instance_open_candidates", None)
            candidates = tuple(candidates_of(instance.id)) if candidates_of is not None else ()
            participants = tuple(sorted(set(participants) | set(candidates)))
            context = AuthorizationContext(
                self._principal(subject),
                "read",
                ResourceFacts(
                    "business_resource",
                    PermissionDomain.BUSINESS,
                    instance.id,
                    environment=environment,
                    business_id=instance.business_id,
                    business_version_id=instance.version_id,
                    owner=Subject(instance.applicant_id, SubjectKind.HUMAN),
                    participant_ids=participants,
                ),
            )
            decision = self.authorization.authorize(
                context, snapshot.policies, policy_version=snapshot.version, trace_id=str(trace_id)
            )
            self._audit(decision)
            if not decision.allowed:
                raise AccessDeniedError(decision)
