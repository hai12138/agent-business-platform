import os
from typing import Literal, TypedDict

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .identity.api import router as identity_router
from .identity.errors import (
    IdentityConflictError,
    IdentityNotFoundError,
    PrincipalDisabledError,
)
from .identity.service import IdentityService
from .organization.api import router as organization_router
from .organization.errors import (
    OrganizationConflictError,
    OrganizationNotFoundError,
)
from .organization.service import OrganizationService
from .persistence.identity_repository import PostgresIdentityRepository
from .persistence.organization_repository import PostgresOrganizationRepository


class HealthResponse(TypedDict):
    status: Literal["ok"]
    phase: Literal["S0"]


def create_app(
    identity_service: IdentityService | None = None,
    organization_service: OrganizationService | None = None,
) -> FastAPI:
    application = FastAPI(title="Agent业务产出平台", version="0.1.0")
    if identity_service is None:
        database_url = os.getenv("PLATFORM_DATABASE_URL")
        if database_url:
            identity_service = IdentityService(PostgresIdentityRepository(database_url))
    if organization_service is None:
        database_url = os.getenv("PLATFORM_DATABASE_URL")
        if database_url:
            organization_service = OrganizationService(
                PostgresOrganizationRepository(database_url)
            )
    if identity_service is not None:
        application.state.identity_service = identity_service
    if organization_service is not None:
        application.state.organization_service = organization_service
    application.include_router(identity_router)
    application.include_router(organization_router)
    application.add_exception_handler(IdentityNotFoundError, identity_not_found)
    application.add_exception_handler(IdentityConflictError, identity_conflict)
    application.add_exception_handler(PrincipalDisabledError, principal_disabled)
    application.add_exception_handler(OrganizationNotFoundError, organization_not_found)
    application.add_exception_handler(OrganizationConflictError, organization_conflict)
    return application


async def identity_not_found(
    _request: Request, _error: Exception
) -> JSONResponse:
    return JSONResponse(
        status_code=404,
        content={"code": "identity_not_found", "detail": "identity resource not found"},
    )


async def identity_conflict(_request: Request, _error: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=409,
        content={"code": "identity_conflict", "detail": "identity conflicts with existing state"},
    )


async def principal_disabled(_request: Request, _error: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=403,
        content={"code": "principal_disabled", "detail": "principal is disabled"},
    )


async def organization_not_found(
    _request: Request, _error: Exception
) -> JSONResponse:
    return JSONResponse(
        status_code=404,
        content={
            "code": "organization_not_found",
            "detail": "organization resource not found",
        },
    )


async def organization_conflict(_request: Request, _error: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=409,
        content={
            "code": "organization_conflict",
            "detail": "organization change conflicts with existing state",
        },
    )


app = create_app()


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Return process health without exposing dependency or secret details."""
    return {"status": "ok", "phase": "S0"}
