"""摘要 (CR-APPROVER-VISIBILITY phase 2): the few key values that identify an application.

Configured by the blueprint's `summary_field_ids`, else the first required, visible, unrestricted,
scalar start fields. A reader only gets the items whose field they may see."""

from collections.abc import Collection, Mapping
from uuid import UUID

from agent_platform_api.business.domain import Blueprint

from .domain import FieldValue
from .tasks import SummaryItem
from .visibility import start_field_ids

MAX_ITEMS = 3
SCALAR_TYPES = frozenset({"text", "integer", "decimal", "boolean", "date", "datetime", "choice"})
IN_APP_VALUE_LIMIT = 200


def effective_summary_ids(blueprint: Blueprint) -> tuple[UUID, ...]:
    if blueprint.summary_field_ids:
        return blueprint.summary_field_ids
    fields = {field.id: field for field in blueprint.fields}
    start = start_field_ids(blueprint)
    ordered = sorted(enumerate(blueprint.ui_fields), key=lambda pair: (pair[1].order, pair[0]))
    chosen: list[UUID] = []
    for _, ui in ordered:
        field = fields.get(ui.field_id)
        if (
            field is not None
            and field.id in start
            and field.required
            and ui.visible
            and not ui.restricted
            and field.field_type in SCALAR_TYPES
        ):
            chosen.append(field.id)
        if len(chosen) == MAX_ITEMS:
            break
    return tuple(chosen)


def display_value(value: FieldValue) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "是" if value else "否"
    return str(value).strip()


def shorten(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def summary_items(
    blueprint: Blueprint,
    values: Mapping[str, FieldValue],
    *,
    visible: Collection[UUID] | None = None,
    exclude_classifications: Collection[str] = (),
    limit: int = IN_APP_VALUE_LIMIT,
) -> tuple[SummaryItem, ...]:
    """The effective summary fields that have a value, are visible to the reader (`visible` None =
    everything) and are not of an excluded classification."""
    fields = {field.id: field for field in blueprint.fields}
    labels = {ui.field_id: ui.label for ui in blueprint.ui_fields}
    items: list[SummaryItem] = []
    for identifier in effective_summary_ids(blueprint):
        field = fields.get(identifier)
        if field is None or (visible is not None and identifier not in visible):
            continue
        if field.classification in exclude_classifications:
            continue
        text = display_value(values.get(str(identifier)))
        if text:
            items.append(
                SummaryItem(label=labels.get(identifier, field.name), value=shorten(text, limit))
            )
    return tuple(items)
