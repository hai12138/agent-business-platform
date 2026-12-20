import math
import re
from collections.abc import Callable, Mapping
from datetime import date, datetime
from uuid import UUID

from agent_platform_api.business.domain import Blueprint, DataField

from .domain import FieldValue, RuntimeValidationError

POSITIVE_COMPLETION = frozenset({"submit", "approve", "complete"})
RELEASE_WITHOUT_NODE_FIELDS = frozenset({"reject", "return"})
# Lifecycle-only actions never submit business fields themselves; any fields still
# sent with them are type-checked but nothing is required.
LIFECYCLE_ONLY = frozenset(
    {"claim", "release", "transfer", "delegate", "add_participant", "withdraw", "cancel"}
)


def edited_by_human_tasks(blueprint: Blueprint) -> frozenset[str]:
    runtime = blueprint.runtime_definition
    if runtime is None:
        return frozenset()
    return frozenset(
        str(identifier) for task in runtime.human_tasks for identifier in task.editable_field_ids
    )


def start_required_ids(blueprint: Blueprint) -> frozenset[str]:
    """Required fields no human task edits. Later-task fields may be absent at start."""
    edited = edited_by_human_tasks(blueprint)
    return frozenset(
        str(field.id)
        for field in blueprint.fields
        if field.required and str(field.id) not in edited
    )


def phase_required_ids(
    blueprint: Blueprint, editable_field_ids: tuple[object, ...], action: str
) -> frozenset[str] | None:
    """None keeps the historical rule: every required field. Claim checks no required field."""
    editable = {str(identifier) for identifier in editable_field_ids}
    node_required = frozenset(
        str(field.id) for field in blueprint.fields if field.required and str(field.id) in editable
    )
    if action in POSITIVE_COMPLETION:
        return node_required
    if action in LIFECYCLE_ONLY:
        return frozenset()
    if action in RELEASE_WITHOUT_NODE_FIELDS:
        # A later task's input may legitimately be absent after a phase-aware start.
        # Rejection must not require fields this node cannot edit.
        return start_required_ids(blueprint)
    return None


_reference_check: Callable[[UUID, str, str], bool] | None = None


def set_reference_check(check: Callable[[UUID, str, str], bool] | None) -> None:
    """Installed once at startup: whether a value is an active record of a data table."""
    global _reference_check
    _reference_check = check


def validate_fields(
    definitions: tuple[DataField, ...],
    values: Mapping[str, FieldValue],
    *,
    required_ids: frozenset[str] | None = None,
    attachments: Callable[[str], bool] | None = None,
) -> None:
    if not set(values) <= {str(field.id) for field in definitions}:
        raise RuntimeValidationError("unknown_business_field")
    for field in definitions:
        value = values.get(str(field.id))
        if str(field.id) in values and field.source.kind != "PlatformOwned":
            raise RuntimeValidationError("external_source_is_not_client_owned")
        required = field.required if required_ids is None else str(field.id) in required_ids
        if value is None:
            if required:
                raise RuntimeValidationError("required_business_field")
            continue
        if field.field_type in ("integer", "decimal"):
            if (
                not isinstance(value, int | float)
                or type(value) not in (int, float)
                or (field.field_type == "integer" and type(value) is not int)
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
            if required and not value.strip():
                raise RuntimeValidationError("required_business_field")
            if len(value) > 100000 or (
                bounds.max_length is not None and len(value) > bounds.max_length
            ):
                raise RuntimeValidationError("field_too_long")
            if bounds.min_length is not None and len(value) < bounds.min_length:
                raise RuntimeValidationError("field_too_short")
            if (
                field.field_type == "choice"
                and not bounds.reference
                and value not in bounds.choices
            ):
                raise RuntimeValidationError("invalid_choice")
            if bounds.reference is not None:
                if _reference_check is None:
                    raise RuntimeValidationError("reference_check_unavailable")
                if not _reference_check(bounds.reference.table_id, bounds.reference.field, value):
                    raise RuntimeValidationError("reference_value_unknown")
            try:
                if field.field_type == "date":
                    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                        raise ValueError
                    date.fromisoformat(value)
                if field.field_type == "datetime" and datetime.fromisoformat(value).tzinfo is None:
                    raise ValueError
            except ValueError:
                raise RuntimeValidationError("invalid_temporal_field") from None
        elif field.field_type == "file":
            if not isinstance(value, str):
                raise RuntimeValidationError("invalid_field_type")
            try:
                UUID(value)
            except ValueError:
                raise RuntimeValidationError("invalid_field_type") from None
            if attachments is None:
                raise RuntimeValidationError("file_field_requires_instance")
            if not attachments(value):
                raise RuntimeValidationError("attachment_not_on_instance")
        else:
            raise RuntimeValidationError("field_type_not_supported")
