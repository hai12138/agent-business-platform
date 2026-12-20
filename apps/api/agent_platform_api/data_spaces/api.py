# ruff: noqa: E501
"""/v1/data-spaces, /v1/data-tables and /v1/data-proposals (CR-DATA-SPACES-20261221)."""

from __future__ import annotations

import base64
import binascii
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from agent_platform_api.authorization.api import AccessDependency, get_access
from agent_platform_api.capability.management import ManagementAuthorization
from agent_platform_api.content.domain import ContentError
from agent_platform_api.content.tabular import table_rows

from .domain import DataSpaceError, FieldInput, TableQuery
from .service import DataSpaceService, error_text
from .store import DataSpaceStore

router = APIRouter(tags=["data-spaces"])
IMPORT_MAX_BYTES = 700 * 1024


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SpaceInput(_Body):
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=2000)
    tenant_id: UUID | None = None


class TableInput(_Body):
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=2000)
    fields: list[FieldInput] = Field(min_length=1, max_length=60)
    identity: list[str] = Field(default_factory=list, max_length=3)


class TableUpdate(_Body):
    expected_revision: int = Field(ge=1)
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=2000)
    fields: list[dict[str, Any]] = Field(min_length=1, max_length=60)
    identity: list[str] = Field(default_factory=list, max_length=3)


class LinkInput(_Body):
    dataset_id: UUID
    name: str | None = Field(default=None, max_length=80)
    write: dict[str, Any] | None = None


class LinkWrite(_Body):
    write: dict[str, Any] | None = None


class RowInput(_Body):
    values: dict[str, Any]


class RowUpdate(_Body):
    version: int = Field(ge=1)
    values: dict[str, Any] | None = None
    state: Literal["active", "inactive"] | None = None


class FileInput(_Body):
    file_name: str = Field(min_length=1, max_length=200)
    content_base64: str = Field(min_length=1, max_length=IMPORT_MAX_BYTES * 2)
    mode: Literal["append", "upsert"] = "append"
    name: str | None = Field(default=None, max_length=80)


def get_service(request: Request) -> DataSpaceService:
    store = getattr(request.app.state, "data_space_store", None)
    if not isinstance(store, DataSpaceStore):
        raise HTTPException(503, {"code": "data_space_unavailable"})
    access = get_access(request)
    return DataSpaceService(
        store,
        ManagementAuthorization(access),
        getattr(request.app.state, "data_space_external", None),
        getattr(request.app.state, "data_space_on_change", None),
    )


Service = Annotated[DataSpaceService, Depends(get_service)]


def _actor(access: Any) -> UUID:
    return access.current_subject().id  # type: ignore[no-any-return]


def _file(body: FileInput) -> tuple[list[str], list[list[str]]]:
    try:
        data = base64.b64decode(body.content_base64, validate=True)
    except (binascii.Error, ValueError):
        raise DataSpaceError("import_file_invalid", 422) from None
    if len(data) > IMPORT_MAX_BYTES:
        raise DataSpaceError("import_file_too_large", 413)
    try:
        return table_rows(data, body.file_name)
    except ContentError as error:
        raise DataSpaceError("import_file_invalid", 422, error.code) from None


# -- spaces ------------------------------------------------------------------------------------
@router.get("/v1/data-spaces")
def list_spaces(service: Service) -> list[dict[str, Any]]:
    return service.spaces()


@router.post("/v1/data-spaces", status_code=201)
def create_space(body: SpaceInput, service: Service, access: AccessDependency) -> dict[str, Any]:
    return service.create_space(body.name, body.description, _actor(access), body.tenant_id)


@router.get("/v1/data-spaces/{space_id}")
def read_space(space_id: UUID, service: Service) -> dict[str, Any]:
    return service.space(space_id)


@router.put("/v1/data-spaces/{space_id}")
def update_space(space_id: UUID, body: SpaceInput, service: Service) -> dict[str, Any]:
    return service.update_space(space_id, body.name, body.description)


@router.post("/v1/data-spaces/{space_id}/archive")
def archive_space(space_id: UUID, service: Service) -> dict[str, Any]:
    return service.archive_space(space_id)


@router.post("/v1/data-spaces/{space_id}/tables", status_code=201)
def create_table(
    space_id: UUID, body: TableInput, service: Service, access: AccessDependency
) -> dict[str, Any]:
    return service.create_table(
        space_id, body.name, body.description, body.fields, body.identity, _actor(access)
    )


@router.post("/v1/data-spaces/{space_id}/tables/import", status_code=201)
def create_table_from_file(
    space_id: UUID, body: FileInput, service: Service, access: AccessDependency
) -> dict[str, Any]:
    headers, rows = _file(body)
    name = (body.name or body.file_name.rsplit(".", 1)[0]).strip()[:80] or "导入的数据表"
    return service.create_from_file(space_id, name, headers, rows, _actor(access))


@router.post("/v1/data-spaces/{space_id}/tables/link", status_code=201)
def link_table(
    space_id: UUID, body: LinkInput, service: Service, access: AccessDependency
) -> dict[str, Any]:
    return service.link_table(space_id, body.dataset_id, body.name, body.write, _actor(access))


# -- tables ------------------------------------------------------------------------------------
@router.put("/v1/data-tables/{table_id}/link")
def set_link(table_id: UUID, body: LinkWrite, service: Service) -> dict[str, Any]:
    return service.set_link_write(table_id, body.write)


@router.get("/v1/data-tables/{table_id}")
def read_table(table_id: UUID, service: Service) -> dict[str, Any]:
    return service.table(table_id)


@router.put("/v1/data-tables/{table_id}")
def update_table(
    table_id: UUID, body: TableUpdate, service: Service, access: AccessDependency
) -> dict[str, Any]:
    return service.update_table(
        table_id,
        body.expected_revision,
        body.name,
        body.description,
        body.fields,
        body.identity,
        _actor(access),
    )


@router.post("/v1/data-tables/{table_id}/archive")
def archive_table(table_id: UUID, service: Service) -> dict[str, Any]:
    return service.archive_table(table_id)


@router.post("/v1/data-tables/{table_id}/rows/query")
def query_rows(table_id: UUID, body: TableQuery, service: Service) -> dict[str, Any]:
    return service.rows(table_id, body)


@router.post("/v1/data-tables/{table_id}/rows", status_code=201)
def add_row(
    table_id: UUID, body: RowInput, service: Service, access: AccessDependency
) -> dict[str, Any]:
    return service.add_row(table_id, body.values, _actor(access))


@router.put("/v1/data-tables/{table_id}/rows/{row_id}")
def update_row(
    table_id: UUID, row_id: UUID, body: RowUpdate, service: Service, access: AccessDependency
) -> dict[str, Any]:
    return service.update_row(
        table_id, row_id, body.version, body.values, body.state, _actor(access)
    )


@router.post("/v1/data-tables/{table_id}/import")
def import_rows(
    table_id: UUID, body: FileInput, service: Service, access: AccessDependency
) -> dict[str, Any]:
    headers, rows = _file(body)
    return service.import_rows(table_id, headers, rows, body.mode, _actor(access))


@router.get("/v1/data-tables/{table_id}/history")
def history(
    table_id: UUID,
    service: Service,
    row: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[dict[str, Any]]:
    return service.history(table_id, row, limit)


@router.get("/v1/data-tables/{table_id}/options")
def field_options(
    table_id: UUID,
    request: Request,
    access: AccessDependency,
    field: Annotated[str, Query(pattern=r"^f[1-9][0-9]{0,2}$")],
    q: Annotated[str, Query(max_length=60)] = "",
) -> list[str]:
    """Values a form field referencing this table may take (any signed-in person filling a form);
    only tables some business version references are answered."""
    access.current_subject()
    store = getattr(request.app.state, "data_space_store", None)
    if not isinstance(store, DataSpaceStore) or not store.referenced_by_business(table_id):
        raise HTTPException(404, {"code": "data_table_not_found"})
    return store.options(table_id, field, q.strip(), 50)


# -- proposals (the owner's card) ----------------------------------------------------------------
def _proposals(request: Request) -> DataSpaceService:
    store = getattr(request.app.state, "data_space_store", None)
    if not isinstance(store, DataSpaceStore):
        raise HTTPException(503, {"code": "data_space_unavailable"})
    return DataSpaceService(
        store,
        None,
        getattr(request.app.state, "data_space_external", None),
        getattr(request.app.state, "data_space_on_change", None),
    )


@router.get("/v1/data-proposals/{proposal_id}")
def read_proposal(proposal_id: UUID, request: Request, access: AccessDependency) -> dict[str, Any]:
    return _proposals(request).proposal(proposal_id, _actor(access))


@router.post("/v1/data-proposals/{proposal_id}/confirm")
def confirm_proposal(
    proposal_id: UUID, request: Request, access: AccessDependency
) -> dict[str, Any]:
    return _proposals(request).confirm(proposal_id, _actor(access))


@router.post("/v1/data-proposals/{proposal_id}/decline")
def decline_proposal(
    proposal_id: UUID, request: Request, access: AccessDependency
) -> dict[str, Any]:
    return _proposals(request).decline(proposal_id, _actor(access))


async def data_space_error(_request: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, DataSpaceError)
    return JSONResponse(
        status_code=error.status,
        content={
            "code": error.code,
            "detail": error.detail,
            "message": error_text(error.code, error.detail),
        },
    )
