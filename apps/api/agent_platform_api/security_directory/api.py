import re
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict

from agent_platform_api.identity.api import (
    IdentityBindingResponse,
    IdentityProviderResponse,
    ServiceIdentityResponse,
)
from agent_platform_api.organization.api import OrganizationResponse, OrganizationUnitResponse

from .service import SecurityDirectory, Window

router = APIRouter(prefix="/v1", tags=["security-directory"])


class DirectoryPage[T](BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[T]
    next_offset: int | None


def directory_window(request: Request) -> Window:
    values: dict[str, int] = {}
    for name, value in request.query_params.multi_items():
        if name not in ("limit", "offset") or name in values or not re.fullmatch(r"[0-9]+", value):
            raise HTTPException(422, "Invalid directory query.")
        # Bound before int conversion, including pathological leading-zero input.
        if len(value) > 5:
            raise HTTPException(422, "Invalid directory query.")
        values[name] = int(value)
    try:
        return Window(**values)
    except ValueError:
        raise HTTPException(422, "Invalid directory query.") from None


def get_security_directory(request: Request) -> SecurityDirectory:
    service = getattr(request.app.state, "security_directory", None)
    if not isinstance(service, SecurityDirectory):
        raise HTTPException(503, "Security directory is unavailable.")
    return service


Directory = Annotated[SecurityDirectory, Depends(get_security_directory)]
PageWindow = Annotated[Window, Depends(directory_window)]


@router.get("/identity-providers", response_model=DirectoryPage[IdentityProviderResponse])
def providers(directory: Directory, window: PageWindow) -> DirectoryPage[IdentityProviderResponse]:
    page = directory.providers(window)
    return DirectoryPage(
        items=[
            IdentityProviderResponse.model_validate(row, from_attributes=True) for row in page.items
        ],
        next_offset=page.next_offset,
    )


@router.get(
    "/platform-users/{user_id}/identity-bindings",
    response_model=DirectoryPage[IdentityBindingResponse],
)
def human_bindings(
    user_id: UUID, directory: Directory, window: PageWindow
) -> DirectoryPage[IdentityBindingResponse]:
    page = directory.human_bindings(user_id, window)
    return DirectoryPage(
        items=[
            IdentityBindingResponse.model_validate(row, from_attributes=True) for row in page.items
        ],
        next_offset=page.next_offset,
    )


@router.get("/organizations", response_model=DirectoryPage[OrganizationResponse])
def organizations(directory: Directory, window: PageWindow) -> DirectoryPage[OrganizationResponse]:
    page = directory.organizations(window)
    return DirectoryPage(
        items=[
            OrganizationResponse.model_validate(row, from_attributes=True) for row in page.items
        ],
        next_offset=page.next_offset,
    )


@router.get(
    "/organizations/{organization_id}/units",
    response_model=DirectoryPage[OrganizationUnitResponse],
)
def root_units(
    organization_id: UUID, directory: Directory, window: PageWindow
) -> DirectoryPage[OrganizationUnitResponse]:
    page = directory.root_units(organization_id, window)
    return DirectoryPage(
        items=[
            OrganizationUnitResponse.model_validate(row, from_attributes=True) for row in page.items
        ],
        next_offset=page.next_offset,
    )


@router.get("/service-identities", response_model=DirectoryPage[ServiceIdentityResponse])
def services(directory: Directory, window: PageWindow) -> DirectoryPage[ServiceIdentityResponse]:
    page = directory.services(window)
    return DirectoryPage(
        items=[
            ServiceIdentityResponse.model_validate(row, from_attributes=True) for row in page.items
        ],
        next_offset=page.next_offset,
    )
