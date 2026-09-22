from datetime import datetime
from typing import Annotated, Literal, NoReturn
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from .domain import AssignmentStatus, RoleStatus
from .errors import RoleConflictError, RoleNotFoundError
from .service import BusinessRoleService, PlatformRoleService

router = APIRouter(prefix="/v1", tags=["role-catalog"])


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)


class RoleCreate(StrictModel):
    code: str = Field(min_length=1, max_length=128)
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)


class RoleLifecycleChange(StrictModel):
    status: RoleStatus


class AssignmentCreate(StrictModel):
    platform_user_id: UUID


class RoleResponse(StrictModel):
    id: UUID
    code: str
    name: str
    description: str
    status: RoleStatus
    created_at: datetime
    updated_at: datetime


class PlatformRoleResponse(RoleResponse):
    role_kind: Literal["platform"] = "platform"


class BusinessRoleResponse(RoleResponse):
    role_kind: Literal["business"] = "business"


class AssignmentResponse(StrictModel):
    id: UUID
    platform_user_id: UUID
    role_id: UUID
    status: AssignmentStatus
    created_at: datetime
    updated_at: datetime
    revoked_at: datetime | None


class PlatformAssignmentResponse(AssignmentResponse):
    role_kind: Literal["platform"] = "platform"


class BusinessAssignmentResponse(AssignmentResponse):
    role_kind: Literal["business"] = "business"


def get_platform_roles(request: Request) -> PlatformRoleService:
    service = getattr(request.app.state, "platform_role_service", None)
    if not isinstance(service, PlatformRoleService):
        raise HTTPException(503, "platform role service is not configured")
    return service


def get_business_roles(request: Request) -> BusinessRoleService:
    service = getattr(request.app.state, "business_role_service", None)
    if not isinstance(service, BusinessRoleService):
        raise HTTPException(503, "business role service is not configured")
    return service


PlatformRoles = Annotated[PlatformRoleService, Depends(get_platform_roles)]
BusinessRoles = Annotated[BusinessRoleService, Depends(get_business_roles)]


async def role_error(_request: Request, error: Exception) -> JSONResponse:
    if isinstance(error, RoleNotFoundError):
        code, status_code = "role_not_found", 404
    elif isinstance(error, RoleConflictError):
        code, status_code = "role_conflict", 409
    else:
        code, status_code = "role_validation", 422
    return JSONResponse(status_code=status_code, content={"code": code, "detail": code})


@router.post("/platform-roles", response_model=PlatformRoleResponse, status_code=201)
def create_platform_role(request: RoleCreate, roles: PlatformRoles) -> PlatformRoleResponse:
    return PlatformRoleResponse.model_validate(roles.create_role(**request.model_dump()))


@router.get("/platform-roles", response_model=list[PlatformRoleResponse])
def list_platform_roles(roles: PlatformRoles) -> list[PlatformRoleResponse]:
    return [PlatformRoleResponse.model_validate(role) for role in roles.list_roles()]


@router.get("/platform-roles/{role_id}", response_model=PlatformRoleResponse)
def get_platform_role(role_id: UUID, roles: PlatformRoles) -> PlatformRoleResponse:
    return PlatformRoleResponse.model_validate(roles.get_role(role_id))


@router.patch("/platform-roles/{role_id}/lifecycle", response_model=PlatformRoleResponse)
def set_platform_role_status(
    role_id: UUID,
    request: RoleLifecycleChange,
    roles: PlatformRoles,
) -> PlatformRoleResponse:
    return PlatformRoleResponse.model_validate(roles.set_role_status(role_id, request.status))


@router.delete(
    "/platform-roles/{role_id}",
    status_code=409,
    response_model=None,
    responses={409: {"description": "Physical deletion is prohibited; disable instead."}},
)
def delete_platform_role(role_id: UUID, roles: PlatformRoles) -> NoReturn:
    roles.delete_role(role_id)


@router.post(
    "/platform-roles/{role_id}/assignments",
    response_model=PlatformAssignmentResponse,
    status_code=201,
)
def assign_platform_role(
    role_id: UUID,
    request: AssignmentCreate,
    roles: PlatformRoles,
) -> PlatformAssignmentResponse:
    return PlatformAssignmentResponse.model_validate(
        roles.assign_user(role_id, request.platform_user_id)
    )


@router.get(
    "/platform-roles/{role_id}/assignments", response_model=list[PlatformAssignmentResponse]
)
def list_platform_assignments(
    role_id: UUID, roles: PlatformRoles
) -> list[PlatformAssignmentResponse]:
    return [PlatformAssignmentResponse.model_validate(a) for a in roles.list_assignments(role_id)]


@router.delete(
    "/platform-roles/{role_id}/assignments/{assignment_id}",
    response_model=PlatformAssignmentResponse,
)
def revoke_platform_assignment(
    role_id: UUID,
    assignment_id: UUID,
    roles: PlatformRoles,
) -> PlatformAssignmentResponse:
    return PlatformAssignmentResponse.model_validate(
        roles.revoke_assignment(role_id, assignment_id)
    )


@router.get(
    "/platform-users/{platform_user_id}/platform-roles", response_model=list[PlatformRoleResponse]
)
def list_user_platform_roles(
    platform_user_id: UUID, roles: PlatformRoles
) -> list[PlatformRoleResponse]:
    return [
        PlatformRoleResponse.model_validate(role)
        for role in roles.list_user_roles(platform_user_id)
    ]


@router.get(
    "/platform-users/{platform_user_id}/platform-role-assignments",
    response_model=list[PlatformAssignmentResponse],
)
def list_user_platform_assignments(
    platform_user_id: UUID,
    roles: PlatformRoles,
) -> list[PlatformAssignmentResponse]:
    return [
        PlatformAssignmentResponse.model_validate(a)
        for a in roles.list_user_assignments(platform_user_id)
    ]


@router.post("/business-roles", response_model=BusinessRoleResponse, status_code=201)
def create_business_role(request: RoleCreate, roles: BusinessRoles) -> BusinessRoleResponse:
    return BusinessRoleResponse.model_validate(roles.create_role(**request.model_dump()))


@router.get("/business-roles", response_model=list[BusinessRoleResponse])
def list_business_roles(roles: BusinessRoles) -> list[BusinessRoleResponse]:
    return [BusinessRoleResponse.model_validate(role) for role in roles.list_roles()]


@router.get("/business-roles/{role_id}", response_model=BusinessRoleResponse)
def get_business_role(role_id: UUID, roles: BusinessRoles) -> BusinessRoleResponse:
    return BusinessRoleResponse.model_validate(roles.get_role(role_id))


@router.patch("/business-roles/{role_id}/lifecycle", response_model=BusinessRoleResponse)
def set_business_role_status(
    role_id: UUID,
    request: RoleLifecycleChange,
    roles: BusinessRoles,
) -> BusinessRoleResponse:
    return BusinessRoleResponse.model_validate(roles.set_role_status(role_id, request.status))


@router.delete(
    "/business-roles/{role_id}",
    status_code=409,
    response_model=None,
    responses={409: {"description": "Physical deletion is prohibited; disable instead."}},
)
def delete_business_role(role_id: UUID, roles: BusinessRoles) -> NoReturn:
    roles.delete_role(role_id)


@router.post(
    "/business-roles/{role_id}/assignments",
    response_model=BusinessAssignmentResponse,
    status_code=201,
)
def assign_business_role(
    role_id: UUID,
    request: AssignmentCreate,
    roles: BusinessRoles,
) -> BusinessAssignmentResponse:
    return BusinessAssignmentResponse.model_validate(
        roles.assign_user(role_id, request.platform_user_id)
    )


@router.get(
    "/business-roles/{role_id}/assignments", response_model=list[BusinessAssignmentResponse]
)
def list_business_assignments(
    role_id: UUID, roles: BusinessRoles
) -> list[BusinessAssignmentResponse]:
    return [BusinessAssignmentResponse.model_validate(a) for a in roles.list_assignments(role_id)]


@router.delete(
    "/business-roles/{role_id}/assignments/{assignment_id}",
    response_model=BusinessAssignmentResponse,
)
def revoke_business_assignment(
    role_id: UUID,
    assignment_id: UUID,
    roles: BusinessRoles,
) -> BusinessAssignmentResponse:
    return BusinessAssignmentResponse.model_validate(
        roles.revoke_assignment(role_id, assignment_id)
    )


@router.get(
    "/platform-users/{platform_user_id}/business-roles", response_model=list[BusinessRoleResponse]
)
def list_user_business_roles(
    platform_user_id: UUID, roles: BusinessRoles
) -> list[BusinessRoleResponse]:
    return [
        BusinessRoleResponse.model_validate(role)
        for role in roles.list_user_roles(platform_user_id)
    ]


@router.get(
    "/platform-users/{platform_user_id}/business-role-assignments",
    response_model=list[BusinessAssignmentResponse],
)
def list_user_business_assignments(
    platform_user_id: UUID,
    roles: BusinessRoles,
) -> list[BusinessAssignmentResponse]:
    return [
        BusinessAssignmentResponse.model_validate(a)
        for a in roles.list_user_assignments(platform_user_id)
    ]
