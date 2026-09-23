from typing import Literal, Protocol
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

from .contracts import CapabilityContract, CapabilityReference
from .egress import (
    Classification,
    EgressDecision,
    EgressPolicy,
    EgressRequest,
    EgressService,
    TestEgressRequest,
)
from .invocation import Invocation, InvocationCommand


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

    def require_catalog(
        self,
        reference: CapabilityReference,
        actor: Subject,
        action: Literal[
            "read", "create", "update", "review", "test", "publish", "disable", "deprecate"
        ],
        environment: str,
        trace_id: UUID,
    ) -> None:
        with self.repository.transaction():
            snapshot = self.repository.policy_snapshot()
            if not snapshot.initialized:
                raise AccessDeniedError()
            decision = self.authorization.authorize(
                AuthorizationContext(
                    self.directory.principal(actor),
                    action,
                    ResourceFacts(
                        "enterprise_capability",
                        PermissionDomain.PLATFORM,
                        capability_resource_id(reference),
                        environment=environment,
                    ),
                ),
                snapshot.policies,
                policy_version=snapshot.version,
                trace_id=str(trace_id),
            )
            self.repository.append_audit(decision)
        if not decision.allowed:
            raise AccessDeniedError(decision)

    def require_test_egress(
        self,
        contract: CapabilityContract,
        *,
        additional_classifications: tuple[Classification, ...] = (),
    ) -> EgressDecision:
        decision = EgressService().decide_test(
            TestEgressRequest(
                destination_id=contract.provider.source_id,
                classifications=tuple(
                    dict.fromkeys((contract.classification, *additional_classifications))
                ),
            ),
            self.egress.policies(),
        )
        if contract.environment != "TEST" or not decision.allowed:
            raise AccessDeniedError()
        return decision

    def require_operation(
        self,
        invocation: Invocation,
        actor: Subject,
        action: Literal["read", "reconcile", "compensate", "receive_event"],
        trace_id: UUID,
    ) -> None:
        """Actor is resolved by the application, never accepted as an HTTP body grant."""
        with self.repository.transaction():
            snapshot = self.repository.policy_snapshot()
            if not snapshot.initialized:
                raise AccessDeniedError()
            command = invocation.command
            decision = self.authorization.authorize(
                AuthorizationContext(
                    self.directory.principal(actor),
                    action,
                    ResourceFacts(
                        "capability_invocation",
                        PermissionDomain.BUSINESS,
                        invocation.id,
                        environment=command.contract.environment,
                        business_id=command.business_id,
                        business_version_id=command.business_version_id,
                        owner=Subject(command.initiated_by, SubjectKind.HUMAN),
                    ),
                ),
                snapshot.policies,
                policy_version=snapshot.version,
                trace_id=str(trace_id),
            )
            self.repository.append_audit(decision)
        if not decision.allowed:
            raise AccessDeniedError(decision)

    def require_test_source(self, service_identity_id: UUID) -> None:
        """Candidate specimen identity, not permission to receive a runtime event."""
        subject = Subject(service_identity_id, SubjectKind.SERVICE)
        facts = self.directory.principal(subject)
        if not facts.enabled or not facts.facts_complete or facts.subject != subject:
            raise AccessDeniedError()

    def require_discovery(self, source_id: UUID, actor: Subject, trace_id: UUID) -> None:
        """Current human source/creation grants for controlled metadata, never row-data access."""
        for action, resource_type, identifier in (
            ("discover", "data_source", source_id),
            ("create", "enterprise_capability", None),
        ):
            with self.repository.transaction():
                snapshot = self.repository.policy_snapshot()
                if not snapshot.initialized or actor.kind is not SubjectKind.HUMAN:
                    raise AccessDeniedError()
                decision = self.authorization.authorize(
                    AuthorizationContext(
                        self.directory.principal(actor),
                        action,
                        ResourceFacts(
                            resource_type, PermissionDomain.PLATFORM, identifier, environment="TEST"
                        ),
                    ),
                    snapshot.policies,
                    policy_version=snapshot.version,
                    trace_id=str(trace_id),
                )
                self.repository.append_audit(decision)
            if not decision.allowed:
                raise AccessDeniedError(decision)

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
