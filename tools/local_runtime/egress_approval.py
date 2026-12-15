# ruff: noqa: E501
"""The analyst's per-conversation selection check (CR-EGRESS-BUSINESS-OPTIONAL-20261215).

CR-PLATFORM-SIMPLIFY-001 3b-3a made this write one Public-data Business egress rule per destination;
that rule conflicted with every second model of a Business. A missing Business rule now means
"inherit the platform rule", so this keeps only the checks: the requester is a human who may
propose on the Business, and the selected model allows the business analyst.
"""

from agent_platform_api.authorization.domain import AuthorizationContext, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.provider_execution.domain import ExecutionError


def approval(probe):
    def selected(business_id, conversation_id, actor, trace, registry_id):
        if actor.kind is not SubjectKind.HUMAN:
            raise AccessDeniedError()
        with platform_connection(probe.dsn):
            policy = probe.policy(registry_id)
            if policy is None or not policy.allow_analyst:
                raise ExecutionError("provider_business_unapproved")
            principal = probe.access.directory.principal(actor)
            resource = probe.access.directory.resource("business_definition", business_id, "TEST")
            snapshot = probe.access.repository.policy_snapshot()
            if not snapshot.initialized:
                raise AccessDeniedError()
            decision = probe.access.authorization.authorize(
                AuthorizationContext(principal, "propose", resource),
                snapshot.policies,
                policy_version=snapshot.version,
                trace_id=str(trace),
            )
            probe.access.repository.append_audit(decision)
            if not decision.allowed:
                raise AccessDeniedError(decision)
            # Egress is decided at preflight and run time from the platform rule (a Business rule only
            # tightens when someone made one); nothing is written here any more.

    return selected
