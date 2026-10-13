"""Explicit temporary local-development policy; never selected by environment or HTTP."""

from enum import Enum

from .domain import (
    AuthorizationContext,
    DecisionEffect,
    EngineVerdict,
    PermissionDomain,
    SubjectKind,
)


class PlatformAccessMode(Enum):
    ENFORCED = "enforced"
    DEVELOPMENT = "development_platform_access"


def development_verdict(
    context: AuthorizationContext, mode: PlatformAccessMode
) -> EngineVerdict | None:
    """Called only after authoritative identity/resource invariants have passed.

    Platform RBAC (including explicit role/menu DENY) is temporarily suspended.
    Business Runtime, Service principals and actual PROD resources are not widened.
    The installation's environment is retained; menus are not necessarily TEST-only.
    """
    if mode is not PlatformAccessMode.DEVELOPMENT:
        return None
    if context.resource.environment.upper() == "PROD":
        return EngineVerdict(DecisionEffect.DENY, "development_prod_forbidden")
    if (
        context.principal.subject.kind is SubjectKind.HUMAN
        and context.resource.domain is PermissionDomain.PLATFORM
    ):
        return EngineVerdict(DecisionEffect.ALLOW, "development_platform_access")
    return None
