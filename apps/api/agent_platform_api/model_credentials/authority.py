"""Current platform authorization for the bounded TEST credential child resource."""

from typing import Literal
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

_ACTIONS = {
    "model_registry": frozenset(("read", "update", "test_connection")),
    "model_credential": frozenset(("read", "provision", "use", "revoke")),
}


class PlatformCredentialAuthority:
    """Use the existing policy engine; never add grants or trust caller role claims.

    The service/repository transaction owns the existing security latch. Callers pass
    the persisted credential custodian, or None before initial provisioning; the
    custodian is a storage fact only and never an authorization input (A9). Resource
    identity is always the parent registry, including credential child checks. Registry
    facts retain the existing model-governance semantics: there is no Registry owner.
    """

    def __init__(self, access: AccessApplication) -> None:
        self.access = access

    def require(
        self,
        subject: Subject,
        resource: Literal["model_registry", "model_credential"],
        action: str,
        registry_id: UUID,
        owner_id: UUID | None,
        trace: UUID,
        *,
        initial_provision: bool = False,
    ) -> None:
        prospective_use = (
            initial_provision
            and resource == "model_credential"
            and action == "use"
            and owner_id is None
        )
        if (
            (initial_provision and not prospective_use)
            or subject.kind is not SubjectKind.HUMAN
            or resource not in _ACTIONS
            or action not in _ACTIONS[resource]
            or (
                resource == "model_credential"
                and owner_id is None
                and action not in ("read", "provision")
                and not prospective_use
            )
        ):
            raise AccessDeniedError()
        snapshot = self.access.repository.policy_snapshot()
        if not snapshot.initialized:
            raise AccessDeniedError()
        decision = self.access.authorization.authorize(
            AuthorizationContext(
                self.access.directory.principal(subject),
                action,
                ResourceFacts(
                    resource,
                    PermissionDomain.PLATFORM,
                    registry_id,
                    environment="TEST",
                    owner=None,
                ),
            ),
            snapshot.policies,
            policy_version=snapshot.version,
            trace_id=str(trace),
        )
        self.access.repository.append_audit(decision)
        if not decision.allowed:
            raise AccessDeniedError(decision)
