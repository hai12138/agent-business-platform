from dataclasses import replace
from datetime import UTC, datetime

import casbin  # type: ignore[import-untyped]

from .domain import AuthorizationContext, DecisionEffect, EngineVerdict, PermissionPolicy
from .engine import policy_matches

_MODEL = """
[request_definition]
r = subject
[policy_definition]
p = subject, eft
[policy_effect]
e = some(where (p.eft == allow)) && !some(where (p.eft == deny))
[matchers]
m = r.subject == p.subject
"""


class CasbinAuthorizationEngine:
    """Replaceable adapter; no engine-owned identity, roles or persistent policy store."""

    def evaluate(
        self, context: AuthorizationContext, policies: tuple[PermissionPolicy, ...]
    ) -> EngineVerdict:
        if context.evaluated_at is None:
            context = replace(context, evaluated_at=datetime.now(UTC))
        model = casbin.Model()
        model.load_model_from_text(_MODEL)
        enforcer = casbin.Enforcer(model)
        subject = f"{context.principal.subject.kind}:{context.principal.subject.id}"
        explicit_deny = False
        for policy in policies:
            if policy_matches(context, policy):
                enforcer.add_policy(subject, policy.effect.value)
                explicit_deny = explicit_deny or policy.effect is DecisionEffect.DENY
        allowed = bool(enforcer.enforce(subject))
        return EngineVerdict(
            DecisionEffect.ALLOW if allowed else DecisionEffect.DENY,
            "allowed" if allowed else ("explicit_deny" if explicit_deny else "no_matching_allow"),
        )
