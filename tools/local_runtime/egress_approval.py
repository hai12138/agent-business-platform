# ruff: noqa: E501
"""One task-scoped Public-data egress approval, through the existing durable boundary.

CR-PLATFORM-SIMPLIFY-001 3b-3a: keyed on the approval's destination so a changed
endpoint host yields a new deterministic row instead of conflicting with the
retired policy.id key. Any TEST business the requester may modify is eligible;
the propose authorization below is the modify check.
"""

from uuid import NAMESPACE_URL, uuid5

from agent_platform_api.authorization.domain import AuthorizationContext, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.capability.egress import (
    AnalystEgressRequest,
    EgressPolicy,
    decide_analyst_egress,
)
from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository
from agent_platform_api.provider_execution.domain import ExecutionError
from agent_platform_api.provider_execution.service import egress_denied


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
            repository = PostgresEgressRepository(probe.dsn)
            destination = policy.destination.resource_id
            desired = EgressPolicy(
                id=uuid5(NAMESPACE_URL, f"s6-dsh-core:{destination}:{business_id}"),
                revision=1,
                scope="business",
                business_id=business_id,
                environment="TEST",
                destinations=(destination,),
                classifications=("Public",),
                effect="allow",
                enabled=True,
            )
            current = repository.policies()
            previous = next((p for p in current if p.id == desired.id), None)
            if previous is not None and previous != desired:
                # Never override a later disable/tightening decision or silently re-enable.
                raise egress_denied("business_policy_changed")
            candidate = current if previous is not None else current + (desired,)
            decision = decide_analyst_egress(
                AnalystEgressRequest(
                    business_id=business_id, destination_id=destination, classifications=("Public",)
                ),
                candidate,
            )
            if not decision.allowed:
                raise egress_denied(decision.code)
            if previous is None:
                repository.save(desired, expected=None, actor_id=actor.id, trace_id=trace)

    return selected
