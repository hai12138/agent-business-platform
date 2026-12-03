"""S4 control-plane authority using current S1 facts, independent of runtime grants."""

from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid4

from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import (
    AuthorizationContext,
    AuthorizationDecision,
    DataScope,
    DecisionEffect,
    PermissionDomain,
    ResourceFacts,
    SubjectKind,
)
from agent_platform_api.authorization.engine import policy_boundaries_match
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.service import validate_policy

ManagementResource = Literal[
    "data_source", "enterprise_capability", "data_egress_policy", "dataset"
]


class ManagementAuthorization:
    def __init__(self, access: AccessApplication) -> None:
        self.access = access

    def decision(
        self,
        action: str,
        resource_type: ManagementResource,
        resource_id: UUID | None,
    ) -> AuthorizationDecision:
        subject = self.access.current_subject()
        snapshot = self.access.repository.policy_snapshot()
        if not snapshot.initialized or subject.kind is not SubjectKind.HUMAN:
            raise AccessDeniedError()
        decision = self.access.authorization.authorize(
            AuthorizationContext(
                self.access.directory.principal(subject),
                action,
                ResourceFacts(
                    resource_type, PermissionDomain.PLATFORM, resource_id, environment="TEST"
                ),
            ),
            snapshot.policies,
            policy_version=snapshot.version,
            trace_id=str(uuid4()),
        )
        self.access.repository.append_audit(decision)
        return decision

    def require(
        self,
        action: str,
        resource_type: ManagementResource,
        resource_id: UUID | None,
    ) -> None:
        decision = self.decision(action, resource_type, resource_id)
        if not decision.allowed:
            raise AccessDeniedError(decision)

    def require_query(self, resource_type: ManagementResource) -> None:
        """Admit a filtered collection; this is not permission to return any individual row."""
        subject = self.access.current_subject()
        snapshot = self.access.repository.policy_snapshot()
        principal = self.access.directory.principal(subject)
        context = AuthorizationContext(
            principal,
            "read",
            ResourceFacts(
                resource_type,
                PermissionDomain.PLATFORM,
                environment="TEST",
            ),
        )
        try:
            for policy in snapshot.policies:
                validate_policy(policy)
        except ValueError:
            self.require("read", resource_type, None)
        if (
            not snapshot.initialized
            or subject.kind is not SubjectKind.HUMAN
            or not principal.enabled
            or not principal.facts_complete
        ):
            self.require("read", resource_type, None)
        candidates = tuple(p for p in snapshot.policies if policy_boundaries_match(context, p))
        if not any(p.effect is DecisionEffect.ALLOW for p in candidates) or any(
            p.effect is DecisionEffect.DENY and p.scope is DataScope.ALL for p in candidates
        ):
            self.require("read", resource_type, None)
        self.access.repository.append_audit(
            AuthorizationDecision(
                subject.id,
                subject.kind,
                "read",
                resource_type,
                None,
                DecisionEffect.ALLOW,
                "filtered_query",
                "Per-resource checks required.",
                snapshot.version,
                str(uuid4()),
                datetime.now(UTC),
            )
        )
