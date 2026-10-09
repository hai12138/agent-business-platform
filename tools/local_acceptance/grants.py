"""Finite TEST grant plan; no bootstrap modification or automatic application."""

from dataclasses import asdict
from uuid import UUID, uuid4

from agent_platform_api.authorization.domain import (
    DataScope,
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.authorization.service import validate_policy


def tester_policies(
    role: UUID, registry: UUID, policy: UUID
) -> tuple[PermissionPolicy, ...]:
    result = []
    for resource, actions, scope, identifiers in (
        (
            "model_registry",
            ("read", "update", "test_connection"),
            DataScope.EXPLICIT_RESOURCES,
            (registry,),
        ),
        (
            "model_credential",
            ("read", "provision", "use", "revoke"),
            DataScope.EXPLICIT_RESOURCES,
            (registry,),
        ),
        ("model_policy", ("read",), DataScope.EXPLICIT_RESOURCES, (policy,)),
        ("business_definition", ("create",), DataScope.ALL, ()),
        ("business_definition", ("read", "propose"), DataScope.SELF_OWNED, ()),
    ):
        for action in actions:
            value = PermissionPolicy(
                uuid4(),
                role,
                PermissionDomain.PLATFORM,
                action,
                resource,
                DecisionEffect.ALLOW,
                scope,
                "TEST",
                identifiers,
            )
            validate_policy(value)
            result.append(value)
    return tuple(result)


def public_plan(
    role: UUID, registry: UUID, policy: UUID
) -> tuple[dict[str, object], ...]:
    """Review exactly these actions/scopes before using the existing policy API."""
    return tuple(asdict(value) for value in tester_policies(role, registry, policy))
