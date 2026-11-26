import json
from typing import Any, Protocol
from uuid import UUID

from .domain import (
    AuthorizationContext,
    DataScope,
    EngineVerdict,
    PermissionDomain,
    PermissionPolicy,
    SubjectKind,
)


class AuthorizationEnginePort(Protocol):
    def evaluate(
        self, context: AuthorizationContext, policies: tuple[PermissionPolicy, ...]
    ) -> EngineVerdict: ...


def policy_matches(context: AuthorizationContext, policy: PermissionPolicy) -> bool:
    return policy_boundaries_match(context, policy) and scope_matches(context, policy) is True


def subject_policy_matches(context: AuthorizationContext, raw: dict[str, Any] | str) -> bool:
    """person and org_unit subjects; unit_leader needs instance context and never matches here."""
    subject: dict[str, Any] = json.loads(raw) if isinstance(raw, str) else raw
    principal, now = context.principal, context.evaluated_at
    if subject.get("kind") == "person":
        return str(principal.subject.id) in {str(value) for value in subject.get("user_ids", ())}
    if subject.get("kind") == "org_unit":
        wanted = {str(value) for value in subject.get("unit_ids", ())}
        return any(
            membership.active
            and membership.enabled
            and (
                membership.effective_from is None
                or now is None
                or membership.effective_from <= now
            )
            and (membership.effective_to is None or now is None or now < membership.effective_to)
            and (
                str(membership.unit_id) in wanted
                or (
                    bool(subject.get("include_descendants"))
                    and bool(wanted & {str(a) for a in membership.ancestor_ids})
                )
            )
            for membership in principal.memberships
        )
    return False


def policy_boundaries_match(context: AuthorizationContext, policy: PermissionPolicy) -> bool:
    resource = context.resource
    roles = (
        context.principal.platform_roles
        if resource.domain is PermissionDomain.PLATFORM
        else context.principal.business_roles
    )
    return (
        policy.enabled
        and (
            policy.role_id in roles
            or (
                policy.subject is not None
                and resource.domain is PermissionDomain.BUSINESS
                and subject_policy_matches(context, policy.subject)
            )
        )
        and policy.domain is resource.domain
        and policy.resource_type == resource.resource_type
        and policy.action == context.action
        and policy.environment == resource.environment
        and policy.business_id == resource.business_id
        and policy.business_version_id == resource.business_version_id
    )


class ScopeConstraint(Protocol):
    @property
    def scope(self) -> DataScope: ...

    @property
    def resource_ids(self) -> tuple[UUID, ...]: ...


def scope_matches(context: AuthorizationContext, policy: ScopeConstraint) -> bool | None:
    """None means required facts are unknown, never a nonmatching deny to ignore."""
    resource, principal = context.resource, context.principal
    if getattr(policy, "participant_only", False) and (
        principal.subject.id not in resource.participant_ids
    ):
        return False
    if policy.scope is DataScope.ALL:
        return True
    if policy.scope is DataScope.SELF_OWNED:
        return None if resource.owner is None else resource.owner == principal.subject
    if policy.scope is DataScope.EXPLICIT_RESOURCES:
        return None if resource.id is None else resource.id in policy.resource_ids
    if policy.scope in (
        DataScope.ORGANIZATION,
        DataScope.ORGANIZATION_UNIT,
        DataScope.ORGANIZATION_SUBTREE,
    ):
        if principal.subject.kind is SubjectKind.SERVICE:
            return False
        if resource.organization_id is None:
            return None
        if policy.scope is not DataScope.ORGANIZATION and resource.unit_id is None:
            return None
        now = context.evaluated_at
        if now is None or now.tzinfo is None:
            return None
        memberships = tuple(
            membership
            for membership in principal.memberships
            if membership.active
            and membership.enabled
            and (
                membership.effective_from is None
                or (
                    membership.effective_from.tzinfo is not None
                    and membership.effective_from <= now
                )
            )
            and (
                membership.effective_to is None
                or (membership.effective_to.tzinfo is not None and now < membership.effective_to)
            )
            and membership.organization_id == resource.organization_id
            and (
                context.organization_id is None
                or membership.organization_id == context.organization_id
            )
        )
        if policy.scope is DataScope.ORGANIZATION:
            return bool(memberships)
        if policy.scope is DataScope.ORGANIZATION_UNIT:
            return any(m.unit_id == resource.unit_id for m in memberships)
        return any(m.unit_id in resource.ancestor_ids for m in memberships)
    return None
