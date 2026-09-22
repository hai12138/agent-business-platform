from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from agent_platform_api.identity.domain import BindingStatus
from agent_platform_api.role.domain import AssignmentStatus

from .machine import MachineAdministration

router = APIRouter(prefix="/v1/service-identities", tags=["service-identity-administration"])


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)


class ServiceBindingCreate(StrictModel):
    issuer: str = Field(min_length=1, max_length=2048)
    subject: str = Field(min_length=1, max_length=4096)


class ServiceRoleAssignmentCreate(StrictModel):
    role_id: UUID


class ServiceBindingResponse(StrictModel):
    id: UUID
    service_identity_id: UUID
    identity_provider_id: UUID
    subject: str
    status: BindingStatus
    created_at: datetime
    unbound_at: datetime | None


class ServiceAssignmentResponse(StrictModel):
    id: UUID
    service_identity_id: UUID
    role_id: UUID
    status: AssignmentStatus
    created_at: datetime
    revoked_at: datetime | None


def get_machine_administration(request: Request) -> MachineAdministration:
    administration = getattr(request.app.state, "machine_administration", None)
    if not isinstance(administration, MachineAdministration):
        raise HTTPException(503, "machine administration is not configured")
    administration.access.current_subject()
    return administration


MachineDependency = Annotated[MachineAdministration, Depends(get_machine_administration)]


@router.get("/{service_identity_id}/identity-bindings", response_model=list[ServiceBindingResponse])
def list_service_bindings(
    service_identity_id: UUID, administration: MachineDependency
) -> list[ServiceBindingResponse]:
    return [
        ServiceBindingResponse.model_validate(binding)
        for binding in administration.list_bindings(service_identity_id)
    ]


@router.post(
    "/{service_identity_id}/identity-bindings",
    response_model=ServiceBindingResponse,
    status_code=201,
)
def bind_service_identity(
    service_identity_id: UUID, request: ServiceBindingCreate, administration: MachineDependency
) -> ServiceBindingResponse:
    return ServiceBindingResponse.model_validate(
        administration.bind(service_identity_id, request.issuer, request.subject)
    )


@router.delete(
    "/{service_identity_id}/identity-bindings/{binding_id}", response_model=ServiceBindingResponse
)
def unbind_service_identity(
    service_identity_id: UUID, binding_id: UUID, administration: MachineDependency
) -> ServiceBindingResponse:
    return ServiceBindingResponse.model_validate(
        administration.unbind(service_identity_id, binding_id)
    )


@router.get(
    "/{service_identity_id}/business-role-assignments",
    response_model=list[ServiceAssignmentResponse],
)
def list_service_assignments(
    service_identity_id: UUID, administration: MachineDependency
) -> list[ServiceAssignmentResponse]:
    return [
        ServiceAssignmentResponse.model_validate(assignment)
        for assignment in administration.list_assignments(service_identity_id)
    ]


@router.post(
    "/{service_identity_id}/business-role-assignments",
    response_model=ServiceAssignmentResponse,
    status_code=201,
)
def assign_service_role(
    service_identity_id: UUID,
    request: ServiceRoleAssignmentCreate,
    administration: MachineDependency,
) -> ServiceAssignmentResponse:
    return ServiceAssignmentResponse.model_validate(
        administration.assign_role(service_identity_id, request.role_id)
    )


@router.delete(
    "/{service_identity_id}/business-role-assignments/{assignment_id}",
    response_model=ServiceAssignmentResponse,
)
def revoke_service_assignment(
    service_identity_id: UUID, assignment_id: UUID, administration: MachineDependency
) -> ServiceAssignmentResponse:
    return ServiceAssignmentResponse.model_validate(
        administration.revoke_assignment(service_identity_id, assignment_id)
    )
