"""Dataset definition (closed, strict) and the stored records around it."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

FieldType = Literal["text", "integer", "decimal", "boolean", "date", "datetime", "enum"]
Classification = Literal["Public", "Internal", "Sensitive", "Restricted"]
DatasetKind = Literal["postgresql_relation", "mysql_relation", "rest_endpoint"]
RELATION_KINDS = ("postgresql_relation", "mysql_relation")
SOURCE_KIND = {
    "postgresql_relation": "postgresql",
    "mysql_relation": "mysql",
    "rest_endpoint": "rest",
}
JobKind = Literal["list_relations", "read_structure", "analyze"]
JobState = Literal["queued", "running", "completed", "failed"]

IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,62}$")
DOTTED_PATH = re.compile(r"^[A-Za-z0-9_\-]{1,80}(\.[A-Za-z0-9_\-]{1,80}){0,9}$")


class Closed(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class DatasetField(Closed):
    source_name: str = Field(min_length=1, max_length=200)
    label: str = Field(min_length=1, max_length=80)
    type: FieldType
    unit: str | None = Field(default=None, max_length=20)
    enum_values: tuple[str, ...] = Field(default=(), max_length=100)
    classification: Classification = "Public"
    classification_suggested: bool = Field(default=False, exclude_if=lambda value: not value)
    row_permission: bool = False
    role: Literal["dimension", "measure", "none"] = "none"

    @model_validator(mode="after")
    def enum_only_for_enum(self) -> Self:
        if self.enum_values and self.type != "enum":
            raise ValueError("enum values require type enum")
        if any(not value or len(value) > 80 for value in self.enum_values):
            raise ValueError("enum value length")
        if len(set(self.enum_values)) != len(self.enum_values):
            raise ValueError("duplicate enum value")
        return self


class RestParameter(Closed):
    name: str = Field(min_length=1, max_length=100)
    location: Literal["query", "body"] = Field(default="query", alias="in")
    required: bool = False
    purpose: Literal[
        "time_from", "time_to", "page", "page_size", "offset", "limit", "cursor", "filter", "other"
    ] = "other"

    model_config = ConfigDict(
        extra="forbid", frozen=True, allow_inf_nan=False, populate_by_name=True
    )


class RestDescription(Closed):
    params: tuple[RestParameter, ...] = Field(default=(), max_length=50)
    list_path: str = Field(default="", max_length=200)
    pagination: Literal["page_number", "offset", "cursor", "none"] = Field(
        default="page_number", exclude_if=lambda value: value == "page_number"
    )
    cursor_path: str | None = Field(default=None, max_length=200, exclude_if=lambda v: v is None)
    total_path: str | None = Field(default=None, max_length=200, exclude_if=lambda v: v is None)
    body: dict[str, JsonValue] | None = Field(default=None, exclude_if=lambda v: v is None)

    @model_validator(mode="after")
    def bounded_path(self) -> Self:
        for path in (self.list_path, self.cursor_path, self.total_path):
            if path and not DOTTED_PATH.fullmatch(path):
                raise ValueError("response paths must be dotted paths")
        if len({p.name for p in self.params}) != len(self.params):
            raise ValueError("duplicate parameter")
        purposes = {p.purpose for p in self.params}
        if self.pagination == "cursor" and not ({"cursor"} <= purposes and self.cursor_path):
            raise ValueError(
                "cursor paging needs a cursor parameter and the response path of the next cursor"
            )
        if self.pagination == "offset" and "offset" not in purposes:
            raise ValueError("offset paging needs an offset parameter")
        if self.body is not None and len(str(self.body)) > 8000:
            raise ValueError("request body template too large")
        return self


class DatasetDefinition(Closed):
    fetch_mode: Literal["synced", "live"] = "synced"
    time_semantics: Literal["event", "snapshot", "cumulative", "static"] = "static"
    primary_key: tuple[str, ...] = Field(default=(), max_length=20)
    time_field: str | None = None
    grain: Literal["day", "hour", "minute"] | None = None
    fields: tuple[DatasetField, ...] = Field(min_length=1, max_length=300)
    rest: RestDescription | None = Field(default=None, exclude_if=lambda v: v is None)

    @model_validator(mode="after")
    def consistent(self) -> Self:
        names = [f.source_name for f in self.fields]
        if len(set(names)) != len(names):
            raise ValueError("duplicate source name")
        if any(name not in names for name in self.primary_key) or len(set(self.primary_key)) != len(
            self.primary_key
        ):
            raise ValueError("primary key must name existing fields")
        if self.time_field is not None:
            field = next((f for f in self.fields if f.source_name == self.time_field), None)
            if field is None or field.type not in ("date", "datetime"):
                raise ValueError("time field must be an existing date or datetime field")
        elif self.grain is not None:
            raise ValueError("grain requires a time field")
        return self


class PostgresLocator(Closed):
    schema_name: str = Field(alias="schema", pattern=IDENTIFIER.pattern)
    relation: str = Field(pattern=IDENTIFIER.pattern)

    model_config = ConfigDict(
        extra="forbid", frozen=True, allow_inf_nan=False, populate_by_name=True
    )


class RestLocator(Closed):
    method: Literal["GET", "POST"] = "GET"
    path: str = Field(min_length=1, max_length=1000)

    @model_validator(mode="after")
    def fixed_path(self) -> Self:
        if (
            not self.path.startswith("/")
            or self.path.startswith("//")
            or any(c in self.path for c in ("?", "#", "\r", "\n", "\x00", "\\"))
        ):
            raise ValueError("fixed relative path required")
        return self


class Dataset(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: UUID
    tenant_id: UUID
    name: str
    description: str
    source_id: UUID
    binding_id: UUID
    binding_revision: int
    kind: DatasetKind
    locator: dict[str, JsonValue]
    current_revision: int
    created_by: UUID
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None = None


class DatasetRevision(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    dataset_id: UUID
    revision: int
    state: Literal["draft", "confirmed"]
    definition: DatasetDefinition
    created_by: UUID
    created_at: datetime
    confirmed_at: datetime | None = None


class StructureSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: UUID
    dataset_id: UUID
    read_at: datetime
    source: Literal["catalog", "openapi", "sample"]
    content: dict[str, JsonValue]


class DatasetJob(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: UUID
    tenant_id: UUID
    dataset_id: UUID | None
    source_id: UUID
    binding_id: UUID
    binding_revision: int
    kind: JobKind
    state: JobState
    request: dict[str, JsonValue]
    result: dict[str, JsonValue] | None = None
    error_code: str | None = None
    requested_by: UUID
    created_at: datetime
    heartbeat_at: datetime | None = None
    finished_at: datetime | None = None
    raw_output: dict[str, JsonValue] | None = None
    validation_errors: list[JsonValue] | None = None


class DatasetError(Exception):
    def __init__(self, code: str, status: int = 409) -> None:
        super().__init__(code)
        self.code, self.status = code, status
