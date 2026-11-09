"""Finite V1 menu mapping. Installation authority never manufactures resource facts."""

from dataclasses import replace

from .domain import (
    AuthorizationContext,
    DecisionEffect,
    EngineVerdict,
    PermissionDomain,
    PermissionPolicy,
    ResourceFacts,
    SubjectKind,
)
from .engine import AuthorizationEnginePort

MODEL_MENU = "menu_models"
INSTALLATION_ADMIN = "installation_admin"
MENU_ACTIONS = ((MODEL_MENU, "access"), (INSTALLATION_ADMIN, "access"))
MODEL_OPERATIONS = {
    "model_registry": frozenset(
        ("read", "create", "update", "disable", "enable", "test_connection")
    ),
    "model_credential": frozenset(("read", "provision", "use", "revoke")),
    "model_policy": frozenset(("read",)),
}


def capability_context(context: AuthorizationContext, resource_type: str) -> AuthorizationContext:
    return replace(
        context,
        action="access",
        resource=ResourceFacts(
            resource_type, PermissionDomain.PLATFORM, environment=context.resource.environment
        ),
        organization_id=None,
    )


def menu_verdict(
    engine: AuthorizationEnginePort,
    context: AuthorizationContext,
    policies: tuple[PermissionPolicy, ...],
    original: EngineVerdict,
) -> EngineVerdict:
    # Caller has already validated all current facts, action catalog and scope boundaries.
    if (
        context.principal.subject.kind is not SubjectKind.HUMAN
        or original.decision_code == "explicit_deny"
    ):
        return original
    if not any(
        p.enabled
        and p.role_id in context.principal.platform_roles
        and p.resource_type in (MODEL_MENU, INSTALLATION_ADMIN)
        and p.environment == context.resource.environment
        for p in policies
    ):
        return original
    menu = context.action in MODEL_OPERATIONS.get(context.resource.resource_type, ())
    menu_result = (
        engine.evaluate(capability_context(context, MODEL_MENU), policies) if menu else None
    )
    admin_result = engine.evaluate(capability_context(context, INSTALLATION_ADMIN), policies)
    # Explicit menu/system DENY remains stronger than any legacy or administrator ALLOW.
    if admin_result.decision_code == "explicit_deny" or (
        menu_result and menu_result.decision_code == "explicit_deny"
    ):
        return EngineVerdict(DecisionEffect.DENY, "explicit_deny")
    if admin_result.decision is DecisionEffect.ALLOW:
        return EngineVerdict(DecisionEffect.ALLOW, "allowed")
    if menu_result and menu_result.decision is DecisionEffect.ALLOW:
        return EngineVerdict(DecisionEffect.ALLOW, "allowed")
    # Existing roles retain their frozen authority until explicitly migrated.
    return original


def installation_admin_verdict(
    engine: AuthorizationEnginePort,
    context: AuthorizationContext,
    policies: tuple[PermissionPolicy, ...],
    original: EngineVerdict,
) -> EngineVerdict:
    # CR-PLATFORM-SIMPLIFY-001 A7: installation administration alone qualifies the
    # independent business_policy_management resource; menu grants never do.
    if (
        context.principal.subject.kind is not SubjectKind.HUMAN
        or original.decision_code == "explicit_deny"
    ):
        return original
    admin_result = engine.evaluate(capability_context(context, INSTALLATION_ADMIN), policies)
    if admin_result.decision_code == "explicit_deny":
        return EngineVerdict(DecisionEffect.DENY, "explicit_deny")
    if admin_result.decision is DecisionEffect.ALLOW:
        return EngineVerdict(DecisionEffect.ALLOW, "allowed")
    return original
