from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field

from agent_platform_api.accounts.errors import AccountTypeError

from .domain import (
    IdentityBinding,
    IdentityProvider,
    LifecycleStatus,
    PlatformUser,
    ServiceIdentity,
)
from .service import IdentityService

router = APIRouter(prefix="/v1", tags=["identity"])


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class IdentityProviderCreate(StrictModel):
    name: str = Field(min_length=1)
    issuer: str = Field(min_length=1)


class IdentityProviderResponse(StrictModel):
    id: UUID
    name: str
    issuer: str
    status: LifecycleStatus
    created_at: datetime
    updated_at: datetime


class PlatformUserResponse(StrictModel):
    id: UUID
    status: LifecycleStatus
    principal_kind: Literal["human"] = "human"
    created_at: datetime
    updated_at: datetime


class ServiceIdentityCreate(StrictModel):
    name: str = Field(min_length=1)


class ServiceIdentityResponse(StrictModel):
    id: UUID
    name: str
    status: LifecycleStatus
    principal_kind: Literal["service"] = "service"
    created_at: datetime
    updated_at: datetime


class IdentityBindingCreate(StrictModel):
    issuer: str = Field(min_length=1)
    subject: str = Field(min_length=1)


class IdentityBindingResponse(StrictModel):
    id: UUID
    platform_user_id: UUID
    identity_provider_id: UUID
    subject: str
    status: str
    created_at: datetime
    unbound_at: datetime | None


class OidcClaims(StrictModel):
    iss: str = Field(min_length=1)
    sub: str = Field(min_length=1)


class IdentityResolutionResponse(StrictModel):
    platform_user_id: UUID
    principal_kind: Literal["human"] = "human"


class PlatformUserLifecycleChange(StrictModel):
    status: Literal[LifecycleStatus.ENABLED, LifecycleStatus.DISABLED]


def get_identity_service(request: Request) -> IdentityService:
    identity_service = getattr(request.app.state, "identity_service", None)
    if not isinstance(identity_service, IdentityService):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="identity service is not configured",
        )
    return identity_service


IdentityServiceDependency = Annotated[IdentityService, Depends(get_identity_service)]


@router.post(
    "/identity-providers",
    response_model=IdentityProviderResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_identity_provider(
    request: IdentityProviderCreate,
    identities: IdentityServiceDependency,
) -> IdentityProviderResponse:
    provider = identities.register_identity_provider(name=request.name, issuer=request.issuer)
    return _provider_response(provider)


@router.post(
    "/platform-users",
    response_model=PlatformUserResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_platform_user(identities: IdentityServiceDependency) -> PlatformUserResponse:
    return _platform_user_response(identities.create_platform_user())


@router.patch("/platform-users/{platform_user_id}", response_model=PlatformUserResponse)
def set_platform_user_lifecycle(
    platform_user_id: UUID,
    request: PlatformUserLifecycleChange,
    identities: IdentityServiceDependency,
    http_request: Request,
) -> PlatformUserResponse:
    accounts = getattr(http_request.app.state, "account_service", None)
    if accounts is not None and accounts.types is not None and request.status.value != "enabled":
        try:
            accounts.types.check_lifecycle(accounts.access.current_subject().id, platform_user_id)
        except AccountTypeError as error:
            raise HTTPException(status_code=409, detail=error.code) from None
    user = identities.set_platform_user_status(platform_user_id, request.status)
    return _platform_user_response(user)


@router.post(
    "/platform-users/{platform_user_id}/identity-bindings",
    response_model=IdentityBindingResponse,
    status_code=status.HTTP_201_CREATED,
)
def bind_identity(
    platform_user_id: UUID,
    request: IdentityBindingCreate,
    identities: IdentityServiceDependency,
) -> IdentityBindingResponse:
    binding = identities.bind_identity(
        platform_user_id=platform_user_id,
        issuer=request.issuer,
        subject=request.subject,
    )
    return _binding_response(binding)


@router.delete(
    "/identity-bindings/{binding_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def unbind_identity(binding_id: UUID, identities: IdentityServiceDependency) -> Response:
    identities.unbind_identity(binding_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/identity-resolutions", response_model=IdentityResolutionResponse)
def resolve_identity(
    claims: OidcClaims,
    identities: IdentityServiceDependency,
) -> IdentityResolutionResponse:
    platform_user_id = identities.resolve_identity(issuer=claims.iss, subject=claims.sub)
    return IdentityResolutionResponse(platform_user_id=platform_user_id)


@router.post(
    "/service-identities",
    response_model=ServiceIdentityResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_service_identity(
    request: ServiceIdentityCreate,
    identities: IdentityServiceDependency,
) -> ServiceIdentityResponse:
    identity = identities.create_service_identity(name=request.name)
    return _service_identity_response(identity)


@router.patch(
    "/service-identities/{identity_id}",
    response_model=ServiceIdentityResponse,
)
def set_service_identity_lifecycle(
    identity_id: UUID,
    request: PlatformUserLifecycleChange,
    identities: IdentityServiceDependency,
) -> ServiceIdentityResponse:
    identity = identities.set_service_identity_status(identity_id, request.status)
    return _service_identity_response(identity)


def _provider_response(provider: IdentityProvider) -> IdentityProviderResponse:
    return IdentityProviderResponse(
        id=provider.id,
        name=provider.name,
        issuer=provider.issuer,
        status=provider.status,
        created_at=provider.created_at,
        updated_at=provider.updated_at,
    )


def _platform_user_response(user: PlatformUser) -> PlatformUserResponse:
    return PlatformUserResponse(
        id=user.id,
        status=user.status,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


def _binding_response(binding: IdentityBinding) -> IdentityBindingResponse:
    return IdentityBindingResponse(
        id=binding.id,
        platform_user_id=binding.platform_user_id,
        identity_provider_id=binding.identity_provider_id,
        subject=binding.subject,
        status=binding.status.value,
        created_at=binding.created_at,
        unbound_at=binding.unbound_at,
    )


def _service_identity_response(identity: ServiceIdentity) -> ServiceIdentityResponse:
    return ServiceIdentityResponse(
        id=identity.id,
        name=identity.name,
        status=identity.status,
        created_at=identity.created_at,
        updated_at=identity.updated_at,
    )
