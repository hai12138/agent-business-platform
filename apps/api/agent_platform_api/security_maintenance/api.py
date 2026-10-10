from collections.abc import Callable
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from agent_platform_api.organization.api import OrganizationResponse, OrganizationUnitResponse

from .domain import (
    HumanProfile,
    MaintenanceConflictError,
    MaintenanceNotFoundError,
    MaintenanceValidationError,
    OrganizationMetadata,
    ProfileRecord,
    UnitMetadata,
)
from .http import MetadataRoute
from .service import SecurityMaintenance

router = APIRouter(prefix="/v1", tags=["security-metadata"], route_class=MetadataRoute)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class ProfileFields(StrictModel):
    name: str = Field(min_length=1, max_length=256)
    username: str = Field(min_length=1, max_length=256)
    phone: str = Field(min_length=1, max_length=64)
    email: str | None = Field(max_length=512)


class ProfilePut(StrictModel):
    expected_revision: int = Field(ge=0, lt=1_000_000_000)
    profile: ProfileFields


class ProfileResponse(StrictModel):
    platform_user_id: UUID
    revision: int
    profile: ProfileFields | None
    updated_at: datetime | None


class OrganizationPut(StrictModel):
    expected_revision: int = Field(ge=1, lt=1_000_000_000)
    name: str = Field(min_length=1, max_length=256)
    code: str = Field(min_length=1, max_length=256)


class UnitPut(OrganizationPut):
    sort_order: int = Field(ge=-(2**31), lt=2**31)


class OrganizationMetadataResponse(OrganizationResponse):
    revision: int


class UnitMetadataResponse(OrganizationUnitResponse):
    revision: int


def get_security_maintenance(request: Request) -> SecurityMaintenance:
    service = getattr(request.app.state, "security_maintenance", None)
    if not isinstance(service, SecurityMaintenance):
        raise HTTPException(503, "Security metadata is unavailable.")
    return service


Service = Annotated[SecurityMaintenance, Depends(get_security_maintenance)]


def _command[Result](operation: Callable[[], Result]) -> Result:
    try:
        return operation()
    except MaintenanceValidationError:
        raise HTTPException(422, "Invalid metadata.") from None
    except MaintenanceConflictError:
        raise HTTPException(409, "Metadata conflict. Read the current record.") from None
    except MaintenanceNotFoundError:
        raise HTTPException(404, "Metadata target is unavailable.") from None


def _profile(record: ProfileRecord) -> ProfileResponse:
    return ProfileResponse(
        platform_user_id=record.platform_user_id,
        revision=record.revision,
        profile=(
            ProfileFields.model_validate(record.profile, from_attributes=True)
            if record.profile is not None
            else None
        ),
        updated_at=record.updated_at,
    )


def _organization(record: OrganizationMetadata) -> OrganizationMetadataResponse:
    row = OrganizationResponse.model_validate(record.record, from_attributes=True)
    return OrganizationMetadataResponse(**row.model_dump(), revision=record.revision)


def _unit(record: UnitMetadata) -> UnitMetadataResponse:
    row = OrganizationUnitResponse.model_validate(record.record, from_attributes=True)
    return UnitMetadataResponse(**row.model_dump(), revision=record.revision)


@router.get("/platform-users/{user_id}/profile", response_model=ProfileResponse)
def get_profile(user_id: UUID, service: Service) -> ProfileResponse:
    return _profile(_command(lambda: service.profile(user_id)))


@router.put("/platform-users/{user_id}/profile", response_model=ProfileResponse)
def put_profile(user_id: UUID, request: ProfilePut, service: Service) -> ProfileResponse:
    profile = HumanProfile(**request.profile.model_dump())
    return _profile(
        _command(lambda: service.put_profile(user_id, request.expected_revision, profile))
    )


@router.get(
    "/organizations/{organization_id}/metadata", response_model=OrganizationMetadataResponse
)
def get_organization(organization_id: UUID, service: Service) -> OrganizationMetadataResponse:
    return _organization(_command(lambda: service.organization(organization_id)))


@router.put(
    "/organizations/{organization_id}/metadata", response_model=OrganizationMetadataResponse
)
def put_organization(
    organization_id: UUID, request: OrganizationPut, service: Service
) -> OrganizationMetadataResponse:
    return _organization(
        _command(
            lambda: service.put_organization(
                organization_id, request.expected_revision, request.name, request.code
            )
        )
    )


@router.get("/organization-units/{unit_id}/metadata", response_model=UnitMetadataResponse)
def get_unit(unit_id: UUID, service: Service) -> UnitMetadataResponse:
    return _unit(_command(lambda: service.unit(unit_id)))


@router.put("/organization-units/{unit_id}/metadata", response_model=UnitMetadataResponse)
def put_unit(unit_id: UUID, request: UnitPut, service: Service) -> UnitMetadataResponse:
    return _unit(
        _command(
            lambda: service.put_unit(
                unit_id, request.expected_revision, request.name, request.code, request.sort_order
            )
        )
    )
