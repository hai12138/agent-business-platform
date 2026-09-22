from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from agent_platform_api.identity.domain import BindingStatus
from agent_platform_api.role.domain import AssignmentStatus

from .application import AccessApplication, Operation
from .errors import AccessDeniedError


@dataclass(frozen=True, slots=True)
class ServiceBinding:
    id: UUID
    service_identity_id: UUID
    identity_provider_id: UUID
    subject: str
    status: BindingStatus
    created_at: datetime
    unbound_at: datetime | None


@dataclass(frozen=True, slots=True)
class ServiceAssignment:
    id: UUID
    service_identity_id: UUID
    role_id: UUID
    status: AssignmentStatus
    created_at: datetime
    revoked_at: datetime | None


class MachineRepository(Protocol):
    def bind(
        self, service_identity_id: UUID, issuer: str, subject: str, actor_id: UUID
    ) -> ServiceBinding: ...

    def list_bindings(self, service_id: UUID) -> tuple[ServiceBinding, ...]: ...

    def unbind(self, binding_id: UUID, actor_id: UUID) -> ServiceBinding: ...

    def assign_role(
        self, service_identity_id: UUID, role_id: UUID, actor_id: UUID
    ) -> ServiceAssignment: ...

    def list_assignments(self, service_id: UUID) -> tuple[ServiceAssignment, ...]: ...

    def revoke_assignment(self, assignment_id: UUID, actor_id: UUID) -> ServiceAssignment: ...


class MachineAdministration:
    """Authenticated machine administration; external identities never become Human facts."""

    def __init__(self, access: AccessApplication, repository: MachineRepository) -> None:
        self.access = access
        self.repository = repository

    def list_bindings(self, service_identity_id: UUID) -> tuple[ServiceBinding, ...]:
        self.access.require(Operation("read", "service_identity_binding", service_identity_id))
        bindings = self.repository.list_bindings(service_identity_id)
        if any(binding.service_identity_id != service_identity_id for binding in bindings):
            raise AccessDeniedError()
        return bindings

    def bind(self, service_identity_id: UUID, issuer: str, subject: str) -> ServiceBinding:
        self.access.require(Operation("create", "service_identity_binding", service_identity_id))
        return self.repository.bind(
            service_identity_id, issuer, subject, self.access.current_subject().id
        )

    def unbind(self, service_identity_id: UUID, binding_id: UUID) -> ServiceBinding:
        self.access.require(Operation("delete", "service_identity_binding", service_identity_id))
        if not any(
            binding.id == binding_id and binding.service_identity_id == service_identity_id
            for binding in self.repository.list_bindings(service_identity_id)
        ):
            raise AccessDeniedError()
        return self.repository.unbind(binding_id, self.access.current_subject().id)

    def list_assignments(self, service_identity_id: UUID) -> tuple[ServiceAssignment, ...]:
        self.access.require(Operation("read", "service_role_assignment", service_identity_id))
        assignments = self.repository.list_assignments(service_identity_id)
        if any(item.service_identity_id != service_identity_id for item in assignments):
            raise AccessDeniedError()
        return assignments

    def assign_role(self, service_identity_id: UUID, role_id: UUID) -> ServiceAssignment:
        self.access.require(Operation("assign", "service_role_assignment", service_identity_id))
        return self.repository.assign_role(
            service_identity_id, role_id, self.access.current_subject().id
        )

    def revoke_assignment(
        self, service_identity_id: UUID, assignment_id: UUID
    ) -> ServiceAssignment:
        self.access.require(Operation("revoke", "service_role_assignment", service_identity_id))
        if not any(
            item.id == assignment_id and item.service_identity_id == service_identity_id
            for item in self.repository.list_assignments(service_identity_id)
        ):
            raise AccessDeniedError()
        return self.repository.revoke_assignment(assignment_id, self.access.current_subject().id)
