import json
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from functools import lru_cache
from typing import Any
from uuid import UUID, uuid4

from .catalog import is_known_action
from .development import PlatformAccessMode, development_verdict
from .domain import (
    AuthorizationContext,
    AuthorizationDecision,
    DataScope,
    DecisionEffect,
    EngineVerdict,
    PermissionDomain,
    PermissionPolicy,
    PrincipalFacts,
    ResourceFacts,
    SubjectKind,
    TaskActorRelation,
)
from .engine import AuthorizationEnginePort, policy_boundaries_match, scope_matches
from .errors import InvalidPolicyRowError
from .menus import (
    INSTALLATION_ADMIN,
    MENU_ACTIONS,
    MODEL_MENU,
    capability_context,
    installation_admin_verdict,
    menu_verdict,
)
from .tenancy import READ_ACTIONS, STRUCTURE_WRITE_TYPES, UNRESOLVED, TenantResolver


class AuthorizationService:
    """Consumes current authoritative facts and returns a safe audit-ready decision."""

    def __init__(
        self,
        engine: AuthorizationEnginePort,
        *,
        clock: Callable[[], datetime] | None = None,
        platform_access_mode: PlatformAccessMode = PlatformAccessMode.ENFORCED,
        tenants: TenantResolver | None = None,
    ) -> None:
        if not isinstance(platform_access_mode, PlatformAccessMode):
            raise ValueError("invalid_platform_access_mode")
        self._engine = engine
        self._clock = clock or (lambda: datetime.now(UTC))
        self._platform_access_mode = platform_access_mode
        self._tenants = tenants

    def person_in_view(self, user_id: UUID, tenants: frozenset[UUID] | None) -> bool:
        """People list narrowing: members of a viewed tenant; None = unfiltered (all see all)."""
        if tenants is None or self._tenants is None:
            return True
        return bool(set(self._tenants.person_tenants(user_id)) & tenants)

    @property
    def tenants_enforced(self) -> bool:
        return self._tenants is not None

    def holds_all_tenants(
        self,
        principal: PrincipalFacts,
        policies: tuple[PermissionPolicy, ...],
        environment: str,
    ) -> bool:
        context = AuthorizationContext(
            principal,
            "access",
            ResourceFacts(INSTALLATION_ADMIN, PermissionDomain.PLATFORM, environment=environment),
            evaluated_at=self._clock(),
        )
        return self._installation_admin(context, policies)

    def _installation_admin(
        self, context: AuthorizationContext, policies: tuple[PermissionPolicy, ...]
    ) -> bool:
        principal = context.principal
        if principal.all_tenants:
            return True
        if principal.subject.kind is not SubjectKind.HUMAN:
            return False
        try:
            for policy in policies:
                _validated(policy)
        except ValueError:
            return False
        result = self._engine.evaluate(capability_context(context, INSTALLATION_ADMIN), policies)
        return result.decision is DecisionEffect.ALLOW

    def _tenant_denial(
        self, context: AuthorizationContext, policies: tuple[PermissionPolicy, ...]
    ) -> tuple[str | None, bool]:
        """Central tenant comparison; returns (denial code, principal holds all tenants)."""
        assert self._tenants is not None
        resource, principal = context.resource, context.principal
        everything = self._installation_admin(context, policies)
        if everything:
            return self._unresolved_denial(resource), True
        if resource.resource_type == "platform_user" and resource.id is not None:
            if context.action in READ_ACTIONS and resource.id != principal.subject.id and not (
                set(self._tenants.person_tenants(resource.id)) & set(principal.tenant_ids)
            ):
                return "tenant_mismatch", False
            return None, False
        owner = self._tenants.tenant_of(resource)
        if owner is None:
            return None, False
        if owner == UNRESOLVED:
            return "tenant_unresolved", False
        if owner not in principal.tenant_ids:
            return "tenant_mismatch", False
        return None, False

    def _unresolved_denial(self, resource: ResourceFacts) -> str | None:
        assert self._tenants is not None
        return "tenant_unresolved" if self._tenants.tenant_of(resource) == UNRESOLVED else None

    @property
    def platform_access_mode(self) -> PlatformAccessMode:
        return self._platform_access_mode

    def authorize(
        self,
        context: AuthorizationContext,
        policies: tuple[PermissionPolicy, ...],
        *,
        policy_version: int,
        trace_id: str | None = None,
    ) -> AuthorizationDecision:
        evaluated_at = self._clock()
        context = replace(context, evaluated_at=evaluated_at)
        denial = _invariant_denial(context, policy_version)
        all_tenants = False
        if denial is None and self._tenants is not None:
            denial, all_tenants = self._tenant_denial(context, policies)
        independent = context.resource.resource_type == "business_policy_management"
        development = (
            development_verdict(context, self._platform_access_mode)
            if not denial and not independent
            else None
        )
        if denial is None and development is None:
            try:
                for policy in policies:
                    _validated(policy)
            except ValueError:
                denial = "invalid_policy"
        if (
            denial is None
            and development is None
            and any(
                policy_boundaries_match(context, policy) and scope_matches(context, policy) is None
                for policy in policies
            )
        ):
            denial = "facts_unavailable"
        verdict = (
            EngineVerdict(DecisionEffect.DENY, denial)
            if denial
            else development or self._engine.evaluate(context, policies)
        )
        if denial is None and development is None:
            if independent:
                verdict = installation_admin_verdict(self._engine, context, policies, verdict)
            else:
                verdict = menu_verdict(self._engine, context, policies, verdict)
        if (
            self._tenants is not None
            and denial is None
            and verdict.decision is DecisionEffect.DENY
            and verdict.decision_code != "explicit_deny"
            and _tenant_member_grant(context, all_tenants)
        ):
            verdict = EngineVerdict(DecisionEffect.ALLOW, "tenant_member")
        elif (
            self._tenants is not None
            and denial is None
            and verdict.decision is DecisionEffect.DENY
            and verdict.decision_code != "explicit_deny"
        ):
            code = _participation_grant(context, all_tenants)
            if code is not None:
                verdict = EngineVerdict(DecisionEffect.ALLOW, code)
        return AuthorizationDecision(
            subject_id=context.principal.subject.id,
            subject_type=context.principal.subject.kind,
            action=context.action,
            resource_type=context.resource.resource_type,
            resource_id=context.resource.id,
            decision=verdict.decision,
            decision_code=verdict.decision_code,
            reason="Access allowed." if verdict.decision.value == "allow" else "Access denied.",
            policy_version=policy_version,
            trace_id=trace_id or str(uuid4()),
            timestamp=evaluated_at,
        )


def _tenant_member_grant(context: AuthorizationContext, all_tenants: bool) -> bool:
    principal, resource = context.principal, context.resource
    return (
        resource.domain is PermissionDomain.PLATFORM
        and principal.subject.kind is SubjectKind.HUMAN
        and bool(principal.tenant_ids or all_tenants or principal.all_tenants)
        and resource.resource_type not in (INSTALLATION_ADMIN, "business_policy_management")
        and not (
            resource.resource_type in STRUCTURE_WRITE_TYPES
            and context.action not in READ_ACTIONS
        )
    )


def _participation_grant(context: AuthorizationContext, all_tenants: bool) -> str | None:
    """Default process participation for members of the business tenant (tenant check passed)."""
    principal, resource = context.principal, context.resource
    if (
        resource.domain is not PermissionDomain.BUSINESS
        or principal.subject.kind is not SubjectKind.HUMAN
        or not (principal.tenant_ids or all_tenants or principal.all_tenants)
    ):
        return None
    if resource.resource_type == "human_task":
        return "task_participant"
    if resource.resource_type == "business_capability":
        return "tenant_capability"
    if resource.resource_type == "business_attachment":
        related = (
            resource.owner == principal.subject or principal.subject.id in resource.participant_ids
        )
        return "process_participant" if related else None
    if resource.resource_type != "business_resource":
        return None
    if context.action == "read" and (
        resource.owner == principal.subject or principal.subject.id in resource.participant_ids
    ):
        return "process_participant"
    if context.action == "execute" and resource.initiator_allowed is not False:
        return "process_initiator"
    return None


def _invariant_denial(context: AuthorizationContext, policy_version: int) -> str | None:
    principal, resource = context.principal, context.resource
    if context.evaluated_at is None or context.evaluated_at.tzinfo is None:
        return "invalid_context"
    if not principal.facts_complete or not resource.facts_complete:
        return "facts_unavailable"
    if not principal.enabled:
        return "principal_disabled"
    if not isinstance(principal.subject.kind, SubjectKind) or policy_version < 0:
        return "invalid_context"
    if not isinstance(resource.domain, PermissionDomain) or not resource.environment.strip():
        return "invalid_context"
    if not is_known_action(resource.domain, resource.resource_type, context.action):
        return "unknown_action"
    if resource.resource_type == "business_policy_management" and (
        principal.subject.kind is not SubjectKind.HUMAN
        or resource.environment != "TEST"
        or not isinstance(resource.id, UUID)
    ):
        return "invalid_context"
    if resource.domain is PermissionDomain.PLATFORM:
        if resource.business_id is not None or resource.business_version_id is not None:
            return "invalid_context"
    elif resource.business_id is None or resource.business_version_id is None:
        return "invalid_context"
    if resource.organization_id is not None or resource.unit_id is not None:
        if resource.organization_enabled is None:
            return "organization_unavailable"
        administrative_inspection = (
            resource.domain is PermissionDomain.PLATFORM
            and resource.administrative_lifecycle
            and context.action in ("read", "update")
        )
        if resource.organization_enabled is not True and not administrative_inspection:
            return "organization_unavailable"
        if resource.unit_id is not None and (
            resource.organization_id is None
            or not resource.ancestor_ids
            or resource.ancestor_ids[-1] != resource.unit_id
            or len(set(resource.ancestor_ids)) != len(resource.ancestor_ids)
        ):
            return "facts_unavailable"
    if context.organization_id is not None and resource.organization_id != context.organization_id:
        return "organization_context_mismatch"
    if (
        resource.resource_type == "model_credential"
        and resource.owner is not None
        and resource.owner != principal.subject
    ):
        return "credential_owner_mismatch"
    if resource.resource_type == "human_task":
        return _human_task_denial(context)
    return None


def _human_task_denial(context: AuthorizationContext) -> str | None:
    principal, resource = context.principal, context.resource
    if principal.subject.kind is not SubjectKind.HUMAN:
        return "human_required"
    task = resource.human_task
    if task is None or not task.facts_complete:
        return "facts_unavailable"
    if context.action == "approve":
        if task.forbid_self_approval is None:
            return "facts_unavailable"
        if task.forbid_self_approval:
            if task.applicant is None:
                return "facts_unavailable"
            if task.applicant == principal.subject:
                return "self_approval_denied"
    related = (
        (
            TaskActorRelation.ASSIGNEE in task.allowed_relations
            and task.assignee == principal.subject
        )
        or (
            TaskActorRelation.OWNER in task.allowed_relations
            and resource.owner == principal.subject
        )
        or (
            TaskActorRelation.CANDIDATE_ROLE in task.allowed_relations
            and bool(set(task.candidate_role_ids) & set(principal.business_roles))
        )
        or (
            TaskActorRelation.CANDIDATE_USER in task.allowed_relations
            and principal.subject.id in task.candidate_user_ids
        )
        or (
            TaskActorRelation.PARTICIPANT in task.allowed_relations
            and principal.subject.id in task.participant_ids
        )
        or (
            TaskActorRelation.DELEGATE in task.allowed_relations
            and task.delegate == principal.subject
        )
        or (
            TaskActorRelation.APPLICANT in task.allowed_relations
            and task.applicant == principal.subject
        )
    )
    return None if related else "task_relationship_denied"


@lru_cache(maxsize=16384)
def _validated(policy: PermissionPolicy) -> None:
    """Pure check of an immutable policy; failures raise and are never cached."""
    validate_policy(policy)


def validate_policy(policy: PermissionPolicy) -> None:
    """Validate the finite platform policy contract before persistence or evaluation."""
    if (
        not isinstance(policy.id, UUID)
        or not isinstance(policy.role_id, UUID)
        or not isinstance(policy.domain, PermissionDomain)
        or not isinstance(policy.effect, DecisionEffect)
        or not isinstance(policy.scope, DataScope)
        or not isinstance(policy.enabled, bool)
        or not is_known_action(policy.domain, policy.resource_type, policy.action)
        or not policy.environment.strip()
        or policy.environment != policy.environment.strip()
        or len(policy.environment) > 64
        or "\x00" in policy.environment
    ):
        raise ValueError("invalid permission policy")
    if (policy.resource_type, policy.action) in MENU_ACTIONS and (
        policy.domain is not PermissionDomain.PLATFORM
        or policy.scope is not DataScope.ALL
        or (policy.resource_type == MODEL_MENU and policy.environment != "TEST")
    ):
        raise ValueError("menu authority requires the installation/environment boundary")
    if policy.resource_type == "business_policy_management" and (
        policy.scope is not DataScope.EXPLICIT_RESOURCES or policy.environment != "TEST"
    ):
        raise ValueError("policy management requires explicit TEST Business targets")
    if policy.domain is PermissionDomain.PLATFORM:
        if policy.business_id is not None or policy.business_version_id is not None:
            raise ValueError("platform policy cannot carry business context")
    elif not isinstance(policy.business_id, UUID) or not isinstance(
        policy.business_version_id, UUID
    ):
        raise ValueError("business policy requires exact business and version")
    if policy.scope is DataScope.EXPLICIT_RESOURCES:
        if (
            not policy.resource_ids
            or any(not isinstance(value, UUID) for value in policy.resource_ids)
            or len(set(policy.resource_ids)) != len(policy.resource_ids)
        ):
            raise ValueError("explicit resources require unique stable IDs")
    elif policy.resource_ids:
        raise ValueError("resource IDs require explicit resource scope")


def validate_subject_rows(business_id: UUID, rows: tuple[dict[str, Any], ...]) -> None:
    """Reject every row the snapshot loader would turn into an invalid policy, before any write."""
    for row in rows:
        try:
            scope = row.get("data_scope", "all")
            validate_policy(
                PermissionPolicy(
                    id=uuid4(),
                    role_id=uuid4(),
                    domain=PermissionDomain.BUSINESS,
                    action=row["action"],
                    resource_type=row["resource_type"],
                    effect=DecisionEffect(row["effect"]),
                    scope=DataScope.ALL
                    if scope == "instance_participant"
                    else DataScope(scope),
                    participant_only=scope == "instance_participant",
                    resource_ids=tuple(UUID(str(v)) for v in row.get("resource_ids", ())),
                    environment=row.get("environment", "TEST"),
                    business_id=business_id,
                    business_version_id=row.get("business_version_id"),
                    subject=json.dumps(row.get("subject"), sort_keys=True),
                    field_scope=row.get("field_scope"),
                )
            )
        except (KeyError, TypeError, ValueError) as error:
            raise InvalidPolicyRowError("invalid_policy_row") from error
