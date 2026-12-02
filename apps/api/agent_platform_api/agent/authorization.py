from dataclasses import replace
from uuid import UUID

from agent_platform_api.authorization.domain import (
    AuthorizationContext,
    AuthorizationDecision,
    DecisionEffect,
    PermissionDomain,
    ResourceFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.engine import scope_matches, subject_policy_matches
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.repository import AccessRepository, PrincipalDirectory
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.business.domain import CapabilityDeclaration, CapabilityDeclarationV4
from agent_platform_api.business.policy_resolution import BusinessPolicyResolution
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.request_scope import memoized


class AgentAuthorization:
    """Current S1 decisions for trusted stored targets; never model-supplied authority."""

    def __init__(
        self,
        repository: AccessRepository,
        directory: PrincipalDirectory,
        authorization: AuthorizationService,
    ) -> None:
        self.repository, self.directory, self.authorization = repository, directory, authorization

    def require_platform(
        self, subject: Subject, resource: str, action: str, target: UUID | None, trace: UUID
    ) -> AuthorizationDecision:
        if resource not in (
            "business_publication",
            "agent_definition",
            "agent_test_runtime",
            "runtime_test_instance",
        ):
            raise AccessDeniedError()
        with self.repository.transaction():
            snapshot = memoized(
                ("policy_snapshot", id(self.repository)), self.repository.policy_snapshot
            )
            if not snapshot.initialized or subject.kind is not SubjectKind.HUMAN:
                raise AccessDeniedError()
            decision = self.authorization.authorize(
                AuthorizationContext(
                    self.directory.principal(subject),
                    action,
                    ResourceFacts(resource, PermissionDomain.PLATFORM, target, environment="TEST"),
                ),
                snapshot.policies,
                policy_version=snapshot.version,
                trace_id=str(trace),
            )
            self.repository.append_audit(decision)
        if not decision.allowed:
            raise AccessDeniedError(decision)
        return decision


class BusinessCapabilityAuthorization:
    """Trusted pinned declaration/resolved target only; never caller-supplied authority.

    This seam does not resolve publication, instances or tasks. The owning runtime must do
    so before calling it, and must still invoke current S3/S4 checks before any effect.
    A requirement is evaluated only as a constraint, never converted into a grant.
    """

    def __init__(
        self,
        repository: AccessRepository,
        directory: PrincipalDirectory,
        authorization: AuthorizationService,
        policies: BusinessPolicyResolution | None = None,
    ) -> None:
        self.repository, self.directory, self.authorization = repository, directory, authorization
        self.policies = policies
        if policies is not None and (
            getattr(repository, "_dsn", None) != policies._dsn
            or getattr(directory, "_dsn", None) != policies._dsn
        ):
            raise ValueError("Policy runtime requires one authenticated database graph")

    def require(
        self,
        subject: Subject,
        declaration: CapabilityDeclaration | CapabilityDeclarationV4,
        resource: ResourceFacts,
        trace: UUID,
    ) -> AuthorizationDecision:
        if (
            subject.kind is not SubjectKind.HUMAN
            or resource.domain is not PermissionDomain.BUSINESS
            or resource.resource_type != "business_capability"
            or resource.id != declaration.id
            or resource.environment != "TEST"
        ):
            raise AccessDeniedError()
        with self.repository.transaction():
            snapshot = self.repository.policy_snapshot()
            if not snapshot.initialized:
                raise AccessDeniedError()
            version = None
            if isinstance(declaration, CapabilityDeclaration):
                if (
                    self.policies is None
                    or resource.business_id is None
                    or resource.business_version_id is None
                ):
                    raise AccessDeniedError()
                version = PostgresBusinessRepository(self.policies._dsn).version(
                    resource.business_id, resource.business_version_id
                )
                try:
                    requirement = self.policies.requirement(version, declaration)
                except ValueError as error:
                    self.policies.audit(
                        version,
                        declaration,
                        actor_id=subject.id,
                        trace_id=trace,
                        allowed=False,
                        code="policy_dependency_denied",
                    )
                    raise AccessDeniedError() from error
            else:
                requirement = declaration.authorization_requirement
            principal = self.directory.principal(subject)
            context = AuthorizationContext(principal, requirement.action, resource)
            decision = self.authorization.authorize(
                context,
                snapshot.policies,
                policy_version=snapshot.version,
                trace_id=str(trace),
            )
            if decision.allowed:
                roles = {role.resource_id for role in requirement.any_of_roles}
                scoped = scope_matches(
                    replace(context, evaluated_at=decision.timestamp), requirement
                )
                timed = replace(context, evaluated_at=decision.timestamp)
                eligible = (not roles and not requirement.any_of_subjects) or (
                    bool(roles.intersection(principal.business_roles))
                    or any(
                        subject_policy_matches(timed, item.model_dump(mode="json"))
                        for item in requirement.any_of_subjects
                    )
                )
                if not eligible or scoped is not True:
                    decision = replace(
                        decision,
                        decision=DecisionEffect.DENY,
                        decision_code="capability_requirement_denied",
                        reason="Access denied.",
                    )
            self.repository.append_audit(decision)
            if (
                version is not None
                and self.policies is not None
                and isinstance(declaration, CapabilityDeclaration)
            ):
                self.policies.audit(
                    version,
                    declaration,
                    actor_id=subject.id,
                    trace_id=trace,
                    allowed=decision.allowed,
                    code=decision.decision_code,
                )
        if not decision.allowed:
            raise AccessDeniedError(decision)
        return decision
