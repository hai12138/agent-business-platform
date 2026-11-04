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

from .domain import AuthorityTarget


class ReleaseAuthority:
    def __init__(self, access: AccessApplication) -> None:
        self.access = access

    def require(self, target: AuthorityTarget, subject: Subject, trace: UUID) -> None:
        snapshot = self.access.repository.policy_snapshot()
        if subject.kind != SubjectKind.HUMAN or not snapshot.initialized:
            raise AccessDeniedError()
        decision = self.access.authorization.authorize(
            AuthorizationContext(
                self.access.directory.principal(subject),
                target.action,
                ResourceFacts(
                    target.resource,
                    PermissionDomain.PLATFORM,
                    target.id,
                    environment=target.environment,
                    owner=Subject(target.owner_id, SubjectKind.HUMAN) if target.owner_id else None,
                ),
            ),
            snapshot.policies,
            policy_version=snapshot.version,
            trace_id=str(trace),
        )
        self.access.repository.append_audit(decision)
        if not decision.allowed:
            raise AccessDeniedError(decision)
