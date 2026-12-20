"""Table definitions, record values and query specifications (CR-DATA-SPACES-20261221).

Fields are stored by a stable key (`f1`, `f2`, ...); people and the model refer to them by their
label, which is unique within a table. Values are normalised on the way in so that comparison in
SQL is exact: decimals as numbers, dates `YYYY-MM-DD`, times as UTC `YYYY-MM-DDTHH:MM:SSZ`."""

from __future__ import annotations

import math
import re
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from agent_platform_api.agent.session_time import platform_zone

FieldType = Literal["text", "integer", "decimal", "boolean", "date", "datetime", "enum"]
Access = Literal["read", "write", "build"]
ACCESS_RANK = {"read": 0, "write": 1, "build": 2}
KEY = re.compile(r"^f[1-9][0-9]{0,2}$")
TEXT_MAX = 2000
MAX_FIELDS = 60
MAX_ROWS_PER_PROPOSAL = 20
QUERY_LIMIT = 50
TYPE_TEXT = {
    "text": "文本",
    "integer": "整数",
    "decimal": "小数",
    "boolean": "是/否",
    "date": "日期",
    "datetime": "时间",
    "enum": "枚举",
}


class DataSpaceError(Exception):
    def __init__(self, code: str, status: int = 409, detail: str = "") -> None:
        super().__init__(code)
        self.code, self.status, self.detail = code, status, detail


class Closed(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class TableField(Closed):
    key: str = Field(pattern=KEY.pattern)
    label: str = Field(min_length=1, max_length=40)
    type: FieldType
    enum_values: tuple[str, ...] = Field(default=(), max_length=100)
    required: bool = False
    description: str = Field(default="", max_length=200)
    active: bool = True

    @model_validator(mode="after")
    def coherent(self) -> Self:
        if self.label != self.label.strip() or any(c in self.label for c in "\r\n\t"):
            raise ValueError("field_label_invalid")
        if self.type == "enum":
            if not self.enum_values:
                raise ValueError("enum_values_required")
            if len(set(self.enum_values)) != len(self.enum_values) or any(
                not v.strip() or len(v) > 80 for v in self.enum_values
            ):
                raise ValueError("enum_values_invalid")
        elif self.enum_values:
            raise ValueError("enum_values_require_enum")
        return self


class TableDefinition(Closed):
    fields: tuple[TableField, ...] = Field(min_length=1, max_length=MAX_FIELDS)
    identity: tuple[str, ...] = Field(default=(), max_length=3)

    @model_validator(mode="after")
    def coherent(self) -> Self:
        keys = [f.key for f in self.fields]
        labels = [f.label for f in self.fields if f.active]
        if len(set(keys)) != len(keys):
            raise ValueError("duplicate_field_key")
        if len(set(labels)) != len(labels):
            raise ValueError("duplicate_field_label")
        if not any(f.active for f in self.fields):
            raise ValueError("active_field_required")
        active = {f.key for f in self.fields if f.active}
        if len(set(self.identity)) != len(self.identity) or any(
            k not in active for k in self.identity
        ):
            raise ValueError("identity_field_invalid")
        return self

    def active(self) -> tuple[TableField, ...]:
        return tuple(f for f in self.fields if f.active)

    def by_label(self, label: str) -> TableField:
        for item in self.active():
            if item.label == label.strip():
                return item
        raise DataSpaceError("field_unknown", 422, label[:40])

    def next_key(self) -> str:
        used = [int(f.key[1:]) for f in self.fields]
        return f"f{max(used, default=0) + 1}"


class FieldInput(Closed):
    """A field as people and the model describe it (no key)."""

    label: str = Field(min_length=1, max_length=40)
    type: FieldType = "text"
    enum_values: tuple[str, ...] = Field(default=(), max_length=100)
    required: bool = False
    description: str = Field(default="", max_length=200)


def definition_from(fields: list[FieldInput], identity: list[str]) -> TableDefinition:
    try:
        built = [
            TableField(key=f"f{i}", **item.model_dump()) for i, item in enumerate(fields, start=1)
        ]
    except ValueError as error:
        raise DataSpaceError(_reason(error), 422) from None
    keys = {f.label: f.key for f in built}
    if any(label not in keys for label in identity):
        raise DataSpaceError("identity_field_invalid", 422)
    try:
        return TableDefinition(fields=tuple(built), identity=tuple(keys[x] for x in identity))
    except ValueError as error:
        raise DataSpaceError(_reason(error), 422) from None


def with_fields(definition: TableDefinition, added: list[FieldInput]) -> TableDefinition:
    fields = list(definition.fields)
    for item in added:
        key = TableDefinition.model_construct(fields=tuple(fields)).next_key()
        try:
            fields.append(TableField(key=key, **item.model_dump()))
        except ValueError as error:
            raise DataSpaceError(_reason(error), 422) from None
    try:
        return TableDefinition(fields=tuple(fields), identity=definition.identity)
    except ValueError as error:
        raise DataSpaceError(_reason(error), 422) from None


def _reason(error: ValueError) -> str:
    text = str(error)
    for code in (
        "duplicate_field_label", "duplicate_field_key", "identity_field_invalid",
        "enum_values_required", "enum_values_invalid", "enum_values_require_enum",
        "field_label_invalid", "active_field_required",
    ):  # fmt: skip
        if code in text:
            return code
    return "table_definition_invalid"


# -- values ------------------------------------------------------------------------------------
TRUE_TEXT = {"true", "是", "yes", "y", "1", "对", "有"}
FALSE_TEXT = {"false", "否", "no", "n", "0", "不", "无"}


def coerce(field: TableField, value: Any) -> Any:
    """The stored form of one value, or DataSpaceError(value_invalid) naming the field."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    try:
        return _coerce(field, value)
    except (ValueError, TypeError, InvalidOperation):
        raise DataSpaceError("value_invalid", 422, field.label) from None


def _coerce(field: TableField, value: Any) -> Any:
    kind = field.type
    if kind in ("text", "enum"):
        if isinstance(value, bool) or not isinstance(value, str | int | float | Decimal):
            raise ValueError
        text = str(value).strip()
        if len(text) > TEXT_MAX or "\x00" in text:
            raise ValueError
        if kind == "enum" and text not in field.enum_values:
            raise ValueError
        return text
    if kind == "boolean":
        if isinstance(value, bool):
            return value
        text = str(value).strip().lower()
        if text in TRUE_TEXT:
            return True
        if text in FALSE_TEXT:
            return False
        raise ValueError
    if kind in ("integer", "decimal"):
        if isinstance(value, bool):
            raise ValueError
        number = Decimal(str(value).strip().replace(",", ""))
        if not number.is_finite():
            raise ValueError
        if kind == "integer":
            if number != number.to_integral_value() or abs(number) > 2**53:
                raise ValueError
            return int(number)
        result = float(number)
        if not math.isfinite(result):
            raise ValueError
        return int(result) if result.is_integer() and abs(result) < 2**53 else result
    if kind == "date":
        text = str(value).strip().replace("/", "-")
        if isinstance(value, datetime):
            return value.date().isoformat()
        return date.fromisoformat(text[:10]).isoformat() if len(text) >= 10 else _short_date(text)
    if kind == "datetime":
        moment = value if isinstance(value, datetime) else _parse_datetime(str(value))
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=platform_zone()[0])
        return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    raise ValueError


def _short_date(text: str) -> str:
    parts = text.split("-")
    if len(parts) != 3:
        raise ValueError
    return date(int(parts[0]), int(parts[1]), int(parts[2])).isoformat()


def _parse_datetime(text: str) -> datetime:
    cleaned = text.strip().replace("/", "-").replace("Z", "+00:00").replace("z", "+00:00")
    if len(cleaned) == 10:
        cleaned += "T00:00:00"
    if len(cleaned) == 16:
        cleaned += ":00"
    return datetime.fromisoformat(cleaned.replace(" ", "T", 1))


def display(field: TableField, value: Any) -> Any:
    """A stored value as people read it (times in the platform zone)."""
    if value is None:
        return None
    if field.type == "datetime" and isinstance(value, str):
        try:
            moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return value
        return moment.astimezone(platform_zone()[0]).strftime("%Y-%m-%d %H:%M")
    return value


def normalize_values(
    definition: TableDefinition, values: dict[str, Any], *, partial: bool
) -> dict[str, Any]:
    """Label-keyed input -> key-keyed stored values; unknown labels and bad values are refused."""
    out: dict[str, Any] = {}
    for label, value in values.items():
        field = definition.by_label(str(label))
        out[field.key] = coerce(field, value)
    if not partial:
        for field in definition.active():
            if field.required and out.get(field.key) is None:
                raise DataSpaceError("value_required", 422, field.label)
    return out


def check_required(definition: TableDefinition, data: dict[str, Any]) -> None:
    for field in definition.active():
        if field.required and data.get(field.key) is None:
            raise DataSpaceError("value_required", 422, field.label)


def identity_of(definition: TableDefinition, data: dict[str, Any]) -> str | None:
    """The record's identity text (None when the table has no identity or a part is empty)."""
    if not definition.identity:
        return None
    parts = [data.get(key) for key in definition.identity]
    if any(part is None for part in parts):
        return None
    return "\x1f".join(str(part).strip().lower() for part in parts)[:1000]


def labelled(definition: TableDefinition, data: dict[str, Any]) -> dict[str, Any]:
    return {f.label: display(f, data.get(f.key)) for f in definition.active()}


# -- queries -----------------------------------------------------------------------------------
FilterOp = Literal["eq", "ne", "gt", "gte", "lt", "lte", "contains", "in", "empty", "not_empty"]
Aggregate = Literal["count", "sum", "avg", "min", "max"]


class QueryFilter(Closed):
    field: str = Field(min_length=1, max_length=40)
    op: FilterOp = "eq"
    value: Any = None


class QuerySort(Closed):
    field: str = Field(min_length=1, max_length=40)
    desc: bool = False


class QueryMetric(Closed):
    fn: Aggregate = "count"
    field: str | None = Field(default=None, max_length=40)


class TableQuery(Closed):
    filters: tuple[QueryFilter, ...] = Field(default=(), max_length=10)
    sort: tuple[QuerySort, ...] = Field(default=(), max_length=3)
    limit: int = Field(default=20, ge=1, le=200)
    offset: int = Field(default=0, ge=0, le=1_000_000)
    fields: tuple[str, ...] = Field(default=(), max_length=MAX_FIELDS)
    group_by: tuple[str, ...] = Field(default=(), max_length=2)
    metrics: tuple[QueryMetric, ...] = Field(default=(), max_length=5)
    include_inactive: bool = False
    search: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def coherent(self) -> Self:
        if self.group_by and not self.metrics:
            raise ValueError("metrics_required")
        return self


ACCESS_TEXT = {"read": "只读", "write": "可增改记录", "build": "可建表"}
