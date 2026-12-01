"""HTTP surface for platform-managed accounts; code-only error bodies."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Literal, NoReturn, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from agent_platform_api.identity.api import IdentityBindingResponse
from agent_platform_api.identity.errors import IdentityConflictError, IdentityNotFoundError
from agent_platform_api.security_maintenance.domain import MaintenanceValidationError

from .errors import (
    AccountBindingUnconfirmedError,
    AccountConflictError,
    AccountNotFoundError,
    AccountRoleUnavailableError,
    AccountTypeError,
    AccountValidationError,
    IdentityAdminUnavailableError,
    PersonRemovalError,
)
from .service import AccountService, CreatedAccount
from .types import AccountType

router = APIRouter(prefix="/v1", tags=["platform-accounts"])


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class PersonCreate(StrictModel):
    name: str = Field(min_length=1, max_length=256)
    username: str = Field(min_length=1, max_length=256)
    phone: str = Field(min_length=1, max_length=64)
    email: str | None = Field(max_length=512)
    password: SecretStr | None = Field(default=None, min_length=1, max_length=4096)
    existing_username: str | None = Field(default=None, min_length=1, max_length=256)


class PersonCreated(StrictModel):
    platform_user_id: UUID
    username: str
    binding_id: UUID


class PersonOrganizationItem(StrictModel):
    organization_unit_id: UUID
    unit_name: str
    organization_name: str
    is_primary: bool


class PersonItem(StrictModel):
    platform_user_id: UUID
    name: str | None
    username: str | None
    phone: str | None
    email: str | None
    status: Literal["enabled", "disabled", "deleted"]
    created_at: datetime
    organizations: list[PersonOrganizationItem]
    account_type: Literal["super_admin", "admin", "member"] = "member"


class PeoplePage(StrictModel):
    items: list[PersonItem]
    total: int
    limit: int
    offset: int


class PasswordReset(StrictModel):
    password: SecretStr = Field(min_length=1, max_length=4096)


class StatusChange(StrictModel):
    enabled: bool


class AccountLink(StrictModel):
    username: str = Field(min_length=1, max_length=256)


class AccountView(StrictModel):
    platform_user_id: UUID
    username: str | None
    enabled: bool | None
    binding_id: UUID | None
    managed: bool
    available: bool


class StatusResult(StrictModel):
    status: Literal["enabled", "disabled"]
    keycloak_synced: bool


def get_account_service(request: Request) -> AccountService:
    service = getattr(request.app.state, "account_service", None)
    if isinstance(service, AccountService):
        return service
    return _UnavailableService()


class _UnavailableService(AccountService):
    """No trusted issuer configured: every route reports the fixed 503 code."""

    def __init__(self) -> None:
        pass

    def _unavailable(self) -> NoReturn:
        raise IdentityAdminUnavailableError("identity_admin_unavailable")

    def create_person(self, *args: object, **kwargs: object) -> NoReturn:
        self._unavailable()

    def people(self, *args: object, **kwargs: object) -> NoReturn:
        self._unavailable()

    def account(self, *args: object, **kwargs: object) -> NoReturn:
        self._unavailable()

    def reset_password(self, *args: object, **kwargs: object) -> NoReturn:
        self._unavailable()

    def set_status(self, *args: object, **kwargs: object) -> NoReturn:
        self._unavailable()

    def link_existing(self, *args: object, **kwargs: object) -> NoReturn:
        self._unavailable()


Service = Annotated[AccountService, Depends(get_account_service)]


def _code(status_code: int, code: str) -> JSONResponse:
    return JSONResponse({"code": code}, status_code=status_code)


def _command[Result](operation: Callable[[], Result]) -> Result | JSONResponse:
    try:
        return operation()
    except AccountTypeError as error:
        return JSONResponse(
            {"code": error.code},
            status_code=status.HTTP_403_FORBIDDEN
            if error.code in ("super_admin_required", "administrator_required")
            else status.HTTP_409_CONFLICT,
        )
    except PersonRemovalError as error:
        body: dict[str, object] = {"code": error.code}
        if error.open_tasks:
            body["open_tasks"] = error.open_tasks
        return JSONResponse(body, status_code=status.HTTP_409_CONFLICT)
    except AccountConflictError:
        return _code(status.HTTP_409_CONFLICT, "account_username_exists")
    except AccountBindingUnconfirmedError:
        return _code(status.HTTP_409_CONFLICT, "account_binding_unconfirmed")
    except (AccountNotFoundError, IdentityNotFoundError):
        return _code(status.HTTP_404_NOT_FOUND, "account_not_found")
    except AccountRoleUnavailableError:
        return _code(status.HTTP_409_CONFLICT, "account_role_unavailable")
    except IdentityAdminUnavailableError:
        return _code(status.HTTP_503_SERVICE_UNAVAILABLE, "identity_admin_unavailable")
    except (AccountValidationError, MaintenanceValidationError):
        return _code(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid_request")
    except IdentityConflictError:
        return _code(status.HTTP_409_CONFLICT, "account_username_exists")


@router.post("/people", response_model=PersonCreated, status_code=status.HTTP_201_CREATED)
def create_person(request: PersonCreate, service: Service) -> PersonCreated | JSONResponse:
    result = _command(
        lambda: service.create_person(
            request.name,
            request.username,
            request.phone,
            request.email,
            request.password,
            request.existing_username,
        )
    )
    if isinstance(result, JSONResponse):
        return result
    assert isinstance(result, CreatedAccount)
    return PersonCreated(
        platform_user_id=result.platform_user_id,
        username=result.username,
        binding_id=result.binding_id,
    )


@router.get("/people", response_model=PeoplePage)
def list_people(
    service: Service,
    query: Annotated[str, Query(max_length=256)] = "",
    status_filter: Annotated[
        Literal["enabled", "disabled", "deleted"] | None, Query(alias="status")
    ] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
    unit_id: UUID | None = None,
    include_descendants: bool = True,
    unassigned: bool = False,
    organization_id: UUID | None = None,
) -> PeoplePage | JSONResponse:
    result = _command(
        lambda: service.people(
            query,
            status_filter,
            limit,
            offset,
            unit_id,
            include_descendants,
            unassigned,
            organization_id,
        )
    )
    if isinstance(result, JSONResponse):
        return result
    page = result
    return PeoplePage(
        items=[
            PersonItem(
                platform_user_id=entry.platform_user_id,
                name=entry.name,
                username=entry.username,
                phone=entry.phone,
                email=entry.email,
                status=cast(Literal["enabled", "disabled", "deleted"], entry.status),
                created_at=entry.created_at,
                account_type=cast(Literal["super_admin", "admin", "member"], entry.account_type),
                organizations=[
                    PersonOrganizationItem(
                        organization_unit_id=organization.organization_unit_id,
                        unit_name=organization.unit_name,
                        organization_name=organization.organization_name,
                        is_primary=organization.is_primary,
                    )
                    for organization in entry.organizations
                ],
            )
            for entry in page.items
        ],
        total=page.total,
        limit=page.limit,
        offset=page.offset,
    )


@router.get("/platform-users/{user_id}/account", response_model=AccountView)
def get_account(user_id: UUID, service: Service) -> AccountView | JSONResponse:
    result = _command(lambda: service.account(user_id))
    if isinstance(result, JSONResponse):
        return result
    view = result
    return AccountView(
        platform_user_id=view.platform_user_id,
        username=view.username,
        enabled=view.enabled,
        binding_id=view.binding_id,
        managed=view.managed,
        available=view.available,
    )


@router.put(
    "/platform-users/{user_id}/account/password",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
)
def reset_password(
    user_id: UUID, request: PasswordReset, service: Service
) -> Response | JSONResponse:
    result = _command(lambda: service.reset_password(user_id, request.password))
    if isinstance(result, JSONResponse):
        return result
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/platform-users/{user_id}/account/status", response_model=StatusResult)
def set_status(
    user_id: UUID, request: StatusChange, service: Service
) -> StatusResult | JSONResponse:
    result = _command(lambda: service.set_status(user_id, request.enabled))
    if isinstance(result, JSONResponse):
        return result
    outcome = result
    return StatusResult(
        status=cast(Literal["enabled", "disabled"], outcome["status"]),
        keycloak_synced=cast(bool, outcome["keycloak_synced"]),
    )


class DeleteResult(StrictModel):
    status: Literal["deleted"]
    keycloak_synced: bool
    ended_memberships: int
    revoked_business_roles: int
    revoked_platform_roles: int


class AccountTypeView(StrictModel):
    account_type: Literal["super_admin", "admin", "member"]


class AccountTypeChange(StrictModel):
    account_type: Literal["admin", "member"]


@router.get("/platform-users/{user_id}/account-type", response_model=AccountTypeView)
def get_account_type(user_id: UUID, service: Service) -> AccountTypeView | JSONResponse:
    result = _command(lambda: service.account_type(user_id))
    if isinstance(result, JSONResponse):
        return result
    return AccountTypeView(account_type=result.value)


@router.put("/platform-users/{user_id}/account-type", response_model=AccountTypeView)
def change_account_type(
    user_id: UUID, request: AccountTypeChange, service: Service
) -> AccountTypeView | JSONResponse:
    result = _command(lambda: service.set_account_type(user_id, AccountType(request.account_type)))
    if isinstance(result, JSONResponse):
        return result
    return AccountTypeView(account_type=result.value)


@router.delete("/platform-users/{user_id}", response_model=DeleteResult)
def delete_person(user_id: UUID, service: Service) -> DeleteResult | JSONResponse:
    result = _command(lambda: service.delete_person(user_id))
    if isinstance(result, JSONResponse):
        return result
    return DeleteResult(
        status="deleted",
        keycloak_synced=cast(bool, result["keycloak_synced"]),
        ended_memberships=cast(int, result["ended_memberships"]),
        revoked_business_roles=cast(int, result["revoked_business_roles"]),
        revoked_platform_roles=cast(int, result["revoked_platform_roles"]),
    )


@router.post(
    "/platform-users/{user_id}/account/link",
    response_model=IdentityBindingResponse,
    status_code=status.HTTP_201_CREATED,
)
def link_existing(
    user_id: UUID, request: AccountLink, service: Service
) -> IdentityBindingResponse | JSONResponse:
    result = _command(lambda: service.link_existing(user_id, request.username))
    if isinstance(result, JSONResponse):
        return result
    binding = result
    return IdentityBindingResponse(
        id=binding.id,
        platform_user_id=binding.platform_user_id,
        identity_provider_id=binding.identity_provider_id,
        subject=binding.subject,
        status=binding.status.value,
        created_at=binding.created_at,
        unbound_at=binding.unbound_at,
    )
