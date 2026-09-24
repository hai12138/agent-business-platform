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
from agent_platform_api.authorization.engine import scope_matches
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.repository import AccessRepository, PrincipalDirectory
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.business.domain import CapabilityDeclarationV4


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
        if resource not in ("business_publication", "agent_definition", "agent_test_runtime"):
            raise AccessDeniedError()
        with self.repository.transaction():
            snapshot = self.repository.policy_snapshot()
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
    ) -> None:
        self.repository, self.directory, self.authorization = repository, directory, authorization

    def require(
        self,
        subject: Subject,
        declaration: CapabilityDeclarationV4,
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
                if not roles.intersection(principal.business_roles) or scoped is not True:
                    decision = replace(
                        decision,
                        decision=DecisionEffect.DENY,
                        decision_code="capability_requirement_denied",
                        reason="Access denied.",
                    )
            self.repository.append_audit(decision)
        if not decision.allowed:
            raise AccessDeniedError(decision)
        return decision
