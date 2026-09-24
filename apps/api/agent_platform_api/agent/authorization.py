from uuid import UUID

from agent_platform_api.authorization.domain import (
    AuthorizationContext,
    AuthorizationDecision,
    PermissionDomain,
    ResourceFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.repository import AccessRepository, PrincipalDirectory
from agent_platform_api.authorization.service import AuthorizationService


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
