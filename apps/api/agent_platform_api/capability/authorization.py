from typing import Protocol
from uuid import UUID, uuid5

from agent_platform_api.authorization.domain import (
    AuthorizationContext,
    PermissionDomain,
    ResourceFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.repository import AccessRepository, PrincipalDirectory
from agent_platform_api.authorization.service import AuthorizationService

from .contracts import CapabilityReference
from .egress import EgressDecision, EgressPolicy, EgressRequest, EgressService
from .invocation import InvocationCommand


def capability_resource_id(reference: CapabilityReference) -> UUID:
    """Stable platform resource ID for one exact Enterprise Capability version."""
    return uuid5(reference.capability_id, f"enterprise-capability-version:{reference.version}")


class EgressPolicyReader(Protocol):
    def policies(self) -> tuple[EgressPolicy, ...]: ...


class CapabilityAuthorization:
    def __init__(
        self,
        repository: AccessRepository,
        directory: PrincipalDirectory,
        authorization: AuthorizationService,
        egress: EgressPolicyReader,
    ) -> None:
        self.repository, self.directory = repository, directory
        self.authorization, self.egress = authorization, egress

    def require_execution(self, command: InvocationCommand) -> EgressDecision:
        command = InvocationCommand.model_validate(command.model_dump(mode="json"))
        result = EgressDecision(allowed=False, code="access_denied")
        with self.repository.transaction():
            snapshot = self.repository.policy_snapshot()
            if not snapshot.initialized:
                raise AccessDeniedError()
            context = AuthorizationContext(
                self.directory.principal(Subject(command.service_identity_id, SubjectKind.SERVICE)),
                command.contract.authorization_action,
                ResourceFacts(
                    "enterprise_capability",
                    PermissionDomain.BUSINESS,
                    capability_resource_id(command.capability),
                    environment=command.contract.environment,
                    business_id=command.business_id,
                    business_version_id=command.business_version_id,
                ),
            )
            decision = self.authorization.authorize(
                context,
                snapshot.policies,
                policy_version=snapshot.version,
                trace_id=str(command.trace_id),
            )
            self.repository.append_audit(decision)
            if decision.allowed:
                result = EgressService().decide(
                    EgressRequest(
                        business_id=command.business_id,
                        deployment_id=command.deployment_id,
                        destination_id=command.contract.provider.source_id,
                        environment=command.contract.environment,
                        classifications=tuple(
                            set((*command.classifications, command.contract.classification))
                        ),
                    ),
                    self.egress.policies(),
                )
        if not result.allowed:
            raise AccessDeniedError()
        return result
