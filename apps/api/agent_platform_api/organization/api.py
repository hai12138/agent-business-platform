from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal, cast
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field

from .domain import (
    ExternalOrganizationBinding,
    Organization,
    OrganizationMembership,
    OrganizationStatus,
    OrganizationUnit,
)
from .service import OrganizationService

router = APIRouter(prefix="/v1", tags=["organization"])


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class OrganizationCreate(StrictModel):
    name: str = Field(min_length=1)
    code: str = Field(min_length=1)


class OrganizationResponse(StrictModel):
    id: UUID
    name: str
    code: str
    status: OrganizationStatus
    created_at: datetime
    updated_at: datetime


class OrganizationLifecycleChange(StrictModel):
    status: OrganizationStatus


class OrganizationUnitCreate(StrictModel):
    parent_id: UUID | None = None
    name: str = Field(min_length=1)
    code: str = Field(min_length=1)
    sort_order: int = 0


class OrganizationUnitMove(StrictModel):
    parent_id: UUID | None


class OrganizationUnitResponse(StrictModel):
    id: UUID
    organization_id: UUID
    parent_id: UUID | None
    name: str
    code: str
    status: OrganizationStatus
    sort_order: int
    created_at: datetime
    updated_at: datetime
    leader_user_id: UUID | None = None


class OrganizationMembershipCreate(StrictModel):
    platform_user_id: UUID
    organization_unit_id: UUID
    membership_type: str = Field(min_length=1)
    is_primary: bool = False


class OrganizationMembershipEnd(StrictModel):
    pass


class OrganizationMembershipTransfer(StrictModel):
    organization_unit_id: UUID


class OrganizationMembershipPrimary(StrictModel):
    replaces_primary_membership_id: UUID | None


class OrganizationMembershipResponse(StrictModel):
    id: UUID
    platform_user_id: UUID
    organization_unit_id: UUID
    membership_type: str
    status: str
    is_primary: bool
    effective_from: datetime
    effective_to: datetime | None
    created_at: datetime
    updated_at: datetime


class ExternalOrganizationBindingCreate(StrictModel):
    source: str = Field(min_length=1)
    external_id: str = Field(min_length=1)
    organization_id: UUID | None = None
    organization_unit_id: UUID | None = None


class ExternalOrganizationBindingResponse(StrictModel):
    id: UUID
    source: str
    external_id: str
    organization_id: UUID | None
    organization_unit_id: UUID | None
    created_at: datetime


def get_organization_service(request: Request) -> OrganizationService:
    organization_service = getattr(request.app.state, "organization_service", None)
    if not isinstance(organization_service, OrganizationService):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="organization service is not configured",
        )
    return organization_service


OrganizationServiceDependency = Annotated[
    OrganizationService,
    Depends(get_organization_service),
]


@router.post(
    "/organizations",
    response_model=OrganizationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_organization(
    request: OrganizationCreate,
    organizations: OrganizationServiceDependency,
) -> OrganizationResponse:
    return _organization_response(
        organizations.create_organization(name=request.name, code=request.code)
    )


@router.patch("/organizations/{organization_id}", response_model=OrganizationResponse)
def set_organization_lifecycle(
    organization_id: UUID,
    request: OrganizationLifecycleChange,
    organizations: OrganizationServiceDependency,
) -> OrganizationResponse:
    return _organization_response(
        organizations.set_organization_status(organization_id, request.status)
    )


@router.post(
    "/organizations/{organization_id}/units",
    response_model=OrganizationUnitResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_organization_unit(
    organization_id: UUID,
    request: OrganizationUnitCreate,
    organizations: OrganizationServiceDependency,
) -> OrganizationUnitResponse:
    return _unit_response(
        organizations.create_organization_unit(
            organization_id=organization_id,
            parent_id=request.parent_id,
            name=request.name,
            code=request.code,
            sort_order=request.sort_order,
        )
    )


@router.patch(
    "/organization-units/{unit_id}/parent",
    response_model=OrganizationUnitResponse,
)
def move_organization_unit(
    unit_id: UUID,
    request: OrganizationUnitMove,
    organizations: OrganizationServiceDependency,
) -> OrganizationUnitResponse:
    return _unit_response(organizations.move_organization_unit(unit_id, request.parent_id))


@router.patch(
    "/organization-units/{unit_id}/lifecycle",
    response_model=OrganizationUnitResponse,
)
def set_organization_unit_lifecycle(
    unit_id: UUID,
    request: OrganizationLifecycleChange,
    organizations: OrganizationServiceDependency,
) -> OrganizationUnitResponse:
    return _unit_response(organizations.set_organization_unit_status(unit_id, request.status))


class OrganizationUnitLeader(StrictModel):
    user_id: UUID | None


@router.put(
    "/organization-units/{unit_id}/leader",
    response_model=OrganizationUnitResponse,
)
def set_organization_unit_leader(
    unit_id: UUID,
    request: OrganizationUnitLeader,
    organizations: OrganizationServiceDependency,
) -> OrganizationUnitResponse:
    return _unit_response(organizations.set_unit_leader(unit_id, request.user_id))


@router.get(
    "/organization-units/{unit_id}/path",
    response_model=list[OrganizationUnitResponse],
)
def get_organization_unit_path(
    unit_id: UUID,
    organizations: OrganizationServiceDependency,
) -> list[OrganizationUnitResponse]:
    return [_unit_response(unit) for unit in organizations.get_unit_path(unit_id)]


@router.get(
    "/organization-units/{unit_id}/ancestors",
    response_model=list[OrganizationUnitResponse],
)
def list_organization_unit_ancestors(
    unit_id: UUID,
    organizations: OrganizationServiceDependency,
) -> list[OrganizationUnitResponse]:
    return [_unit_response(unit) for unit in organizations.list_ancestors(unit_id)]


@router.get(
    "/organization-units/{unit_id}/descendants",
    response_model=list[OrganizationUnitResponse],
)
def list_organization_unit_descendants(
    unit_id: UUID,
    organizations: OrganizationServiceDependency,
) -> list[OrganizationUnitResponse]:
    return [_unit_response(unit) for unit in organizations.list_descendants(unit_id)]


@router.delete(
    "/organization-units/{unit_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_organization_unit(
    unit_id: UUID,
    organizations: OrganizationServiceDependency,
) -> Response:
    organizations.delete_organization_unit(unit_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/organization-memberships",
    response_model=OrganizationMembershipResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_organization_membership(
    request: OrganizationMembershipCreate,
    organizations: OrganizationServiceDependency,
) -> OrganizationMembershipResponse:
    return _membership_response(
        organizations.add_membership(
            platform_user_id=request.platform_user_id,
            organization_unit_id=request.organization_unit_id,
            membership_type=request.membership_type,
            is_primary=request.is_primary,
        )
    )


@router.post(
    "/organization-memberships/{membership_id}/end",
    response_model=OrganizationMembershipResponse,
)
def end_organization_membership(
    membership_id: UUID,
    _request: OrganizationMembershipEnd,
    organizations: OrganizationServiceDependency,
) -> OrganizationMembershipResponse:
    return _membership_response(organizations.end_membership(membership_id))


@router.post(
    "/organization-memberships/{membership_id}/transfer",
    response_model=OrganizationMembershipResponse,
    status_code=status.HTTP_201_CREATED,
)
def transfer_organization_membership(
    membership_id: UUID,
    request: OrganizationMembershipTransfer,
    organizations: OrganizationServiceDependency,
) -> OrganizationMembershipResponse:
    return _membership_response(
        organizations.transfer_membership(membership_id, request.organization_unit_id)
    )


@router.post(
    "/organization-memberships/{membership_id}/primary",
    response_model=OrganizationMembershipResponse,
)
def set_primary_organization_membership(
    membership_id: UUID,
    request: OrganizationMembershipPrimary,
    organizations: OrganizationServiceDependency,
) -> OrganizationMembershipResponse:
    return _membership_response(
        organizations.set_primary_membership(membership_id, request.replaces_primary_membership_id)
    )


class OrganizationRemoval(StrictModel):
    outcome: Literal["deleted", "archived"]


@router.post("/organization-units/{unit_id}/remove", response_model=OrganizationRemoval)
def remove_organization_unit(
    unit_id: UUID, organizations: OrganizationServiceDependency
) -> OrganizationRemoval:
    return OrganizationRemoval(
        outcome=cast(
            Literal["deleted", "archived"], organizations.remove_organization_unit(unit_id)
        )
    )


@router.post("/organizations/{organization_id}/remove", response_model=OrganizationRemoval)
def remove_organization(
    organization_id: UUID, organizations: OrganizationServiceDependency
) -> OrganizationRemoval:
    return OrganizationRemoval(
        outcome=cast(
            Literal["deleted", "archived"], organizations.remove_organization(organization_id)
        )
    )


@router.get(
    "/platform-users/{platform_user_id}/organization-memberships",
    response_model=list[OrganizationMembershipResponse],
)
def list_platform_user_memberships(
    platform_user_id: UUID,
    organizations: OrganizationServiceDependency,
) -> list[OrganizationMembershipResponse]:
    return [
        _membership_response(membership)
        for membership in organizations.list_memberships(platform_user_id)
    ]


@router.post(
    "/external-organization-bindings",
    response_model=ExternalOrganizationBindingResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_external_organization_binding(
    request: ExternalOrganizationBindingCreate,
    organizations: OrganizationServiceDependency,
) -> ExternalOrganizationBindingResponse:
    return _external_binding_response(
        organizations.bind_external_reference(
            source=request.source,
            external_id=request.external_id,
            organization_id=request.organization_id,
            organization_unit_id=request.organization_unit_id,
        )
    )


def _organization_response(organization: Organization) -> OrganizationResponse:
    return OrganizationResponse(
        id=organization.id,
        name=organization.name,
        code=organization.code,
        status=organization.status,
        created_at=organization.created_at,
        updated_at=organization.updated_at,
    )


def _unit_response(unit: OrganizationUnit) -> OrganizationUnitResponse:
    return OrganizationUnitResponse(
        id=unit.id,
        organization_id=unit.organization_id,
        parent_id=unit.parent_id,
        name=unit.name,
        code=unit.code,
        status=unit.status,
        sort_order=unit.sort_order,
        created_at=unit.created_at,
        updated_at=unit.updated_at,
        leader_user_id=unit.leader_user_id,
    )


def _membership_response(
    membership: OrganizationMembership,
) -> OrganizationMembershipResponse:
    return OrganizationMembershipResponse(
        id=membership.id,
        platform_user_id=membership.platform_user_id,
        organization_unit_id=membership.organization_unit_id,
        membership_type=membership.membership_type,
        status=membership.status.value,
        is_primary=membership.is_primary,
        effective_from=membership.effective_from,
        effective_to=membership.effective_to,
        created_at=membership.created_at,
        updated_at=membership.updated_at,
    )


def _external_binding_response(
    binding: ExternalOrganizationBinding,
) -> ExternalOrganizationBindingResponse:
    return ExternalOrganizationBindingResponse(
        id=binding.id,
        source=binding.source,
        external_id=binding.external_id,
        organization_id=binding.organization_id,
        organization_unit_id=binding.organization_unit_id,
        created_at=binding.created_at,
    )
