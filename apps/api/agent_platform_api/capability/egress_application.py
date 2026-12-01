from typing import Protocol, runtime_checkable
from uuid import UUID, uuid4

from agent_platform_api.authorization.application import AccessApplication

from .egress import EgressPolicy
from .errors import CapabilityConflict, CapabilityNotFound
from .management import ManagementAuthorization


@runtime_checkable
class EgressPolicyRepository(Protocol):
    def policies(self) -> tuple[EgressPolicy, ...]: ...
    def visible_policies(self) -> tuple[EgressPolicy, ...]: ...
    def save(
        self, policy: EgressPolicy, *, expected: int | None, actor_id: UUID, trace_id: UUID
    ) -> EgressPolicy: ...


class EgressApplication:
    def __init__(self, access: AccessApplication, repository: EgressPolicyRepository) -> None:
        self.access, self.repository = access, repository
        self.authority = ManagementAuthorization(access)

    def get(self, identifier: UUID) -> EgressPolicy:
        self.authority.require("read", "data_egress_policy", identifier)
        for policy in self.repository.policies():
            if policy.id == identifier and policy.environment == "TEST":
                return policy
        raise CapabilityNotFound("egress_policy_not_found")

    def list(self, limit: int, offset: int) -> tuple[EgressPolicy, ...]:
        self.authority.require_query("data_egress_policy")
        policies = tuple(
            policy
            for policy in self.repository.visible_policies()
            if policy.environment == "TEST"
            and self.authority.decision("read", "data_egress_policy", policy.id).allowed
        )
        return policies[offset : offset + limit]

    def save(self, identifier: UUID, policy: EgressPolicy, expected: int | None) -> EgressPolicy:
        self.authority.require("update", "data_egress_policy", identifier)
        if policy.id != identifier or policy.environment != "TEST":
            raise CapabilityConflict("egress_policy_boundary_mismatch")
        return self.repository.save(
            policy, expected=expected, actor_id=self.access.current_subject().id, trace_id=uuid4()
        )
