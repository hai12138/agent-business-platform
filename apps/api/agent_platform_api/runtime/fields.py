import math
import re
from collections.abc import Mapping
from datetime import date, datetime

from agent_platform_api.business.domain import DataField

from .domain import FieldValue, RuntimeValidationError


def validate_fields(definitions: tuple[DataField, ...], values: Mapping[str, FieldValue]) -> None:
    if not set(values) <= {str(field.id) for field in definitions}:
        raise RuntimeValidationError("unknown_business_field")
    for field in definitions:
        value = values.get(str(field.id))
        if str(field.id) in values and field.source.kind != "PlatformOwned":
            raise RuntimeValidationError("external_source_is_not_client_owned")
        if value is None:
            if field.required:
                raise RuntimeValidationError("required_business_field")
            continue
        if field.field_type in ("integer", "decimal"):
            if not isinstance(value, int | float) or type(value) not in (int, float) or (
                field.field_type == "integer" and type(value) is not int
            ):
                raise RuntimeValidationError("invalid_field_type")
            try:
                finite = math.isfinite(value)
            except OverflowError:
                finite = False
            if not finite:
                raise RuntimeValidationError("invalid_numeric_field")
            if field.validation.minimum is not None and value < field.validation.minimum:
                raise RuntimeValidationError("field_below_minimum")
            if field.validation.maximum is not None and value > field.validation.maximum:
                raise RuntimeValidationError("field_above_maximum")
        elif field.field_type == "boolean":
            if type(value) is not bool:
                raise RuntimeValidationError("invalid_field_type")
        elif field.field_type in ("text", "choice", "date", "datetime"):
            if not isinstance(value, str):
                raise RuntimeValidationError("invalid_field_type")
            if "\x00" in value:
                raise RuntimeValidationError("invalid_text_encoding")
            bounds = field.validation
            if field.required and not value.strip():
                raise RuntimeValidationError("required_business_field")
            if len(value) > 100000 or (
                bounds.max_length is not None and len(value) > bounds.max_length
            ):
                raise RuntimeValidationError("field_too_long")
            if bounds.min_length is not None and len(value) < bounds.min_length:
                raise RuntimeValidationError("field_too_short")
            if field.field_type == "choice" and value not in bounds.choices:
                raise RuntimeValidationError("invalid_choice")
            try:
                if field.field_type == "date":
                    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                        raise ValueError
                    date.fromisoformat(value)
                if field.field_type == "datetime" and datetime.fromisoformat(value).tzinfo is None:
                    raise ValueError
            except ValueError:
                raise RuntimeValidationError("invalid_temporal_field") from None
        else:
            raise RuntimeValidationError("field_type_not_supported")
