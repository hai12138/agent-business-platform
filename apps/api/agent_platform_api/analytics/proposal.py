"""AI draft proposals: normalised at the boundary and validated item by item.

The model may write a field reference as a bare UUID or as `field:<id>`; both are accepted and
rewritten to the canonical form (attributes and metric fields use the bare id, group-by,
filters and dimension synonyms use `field:<id>`). A null value with eq/ne means is_null /
is_not_null. Anything else that does not fit stays invalid and is listed with its errors."""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, ValidationError

from .execution import STANDARD_DIMENSIONS
from .model_schema import (
    STANDARD_METRIC_NAMES,
    BusinessMetric,
    Example,
    FieldAttribute,
    Synonym,
)

_UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
_KINDS: tuple[tuple[str, type[BaseModel]], ...] = (
    ("attributes", FieldAttribute),
    ("metrics", BusinessMetric),
    ("synonyms", Synonym),
    ("examples", Example),
)
_NULLABLE = {"eq": "is_null", "ne": "is_not_null"}


def _bare(value: Any) -> Any:
    if isinstance(value, str) and value.startswith("field:"):
        return value[6:]
    return value


def _ref(value: Any) -> Any:
    """Canonical `field:<id>` for a bare UUID; other strings stay as they are."""
    if isinstance(value, str) and _UUID.match(value):
        return "field:" + value
    return value


def _filter(item: Any, key: str) -> Any:
    if not isinstance(item, dict):
        return item
    fixed = dict(item)
    if key in fixed:
        fixed[key] = _bare(fixed[key]) if key == "field_id" else _ref(fixed[key])
    if fixed.get("value", "") is None:
        fixed.pop("value")
        operator = fixed.get("op")
        fixed["op"] = _NULLABLE.get(operator, operator) if isinstance(operator, str) else operator
    return fixed


def normalise(kind: str, item: Any) -> Any:
    if not isinstance(item, dict):
        return item
    fixed = dict(item)
    if kind == "attributes":
        fixed["field_id"] = _bare(fixed.get("field_id"))
    elif kind == "metrics":
        if "measure_field_id" in fixed:
            fixed["measure_field_id"] = _bare(fixed["measure_field_id"])
        if isinstance(fixed.get("filters"), list):
            fixed["filters"] = [_filter(f, "field_id") for f in fixed["filters"]]
    elif kind == "synonyms":
        if fixed.get("target_kind") == "dimension":
            fixed["target"] = _ref(fixed.get("target"))
    elif kind == "examples" and isinstance(fixed.get("expected"), dict):
        expected = dict(fixed["expected"])
        if isinstance(expected.get("group_by"), list):
            expected["group_by"] = [_ref(g) for g in expected["group_by"]]
        if isinstance(expected.get("filters"), list):
            expected["filters"] = [_filter(f, "field") for f in expected["filters"]]
        fixed["expected"] = expected
    return fixed


def _errors(error: ValidationError) -> list[str]:
    return [
        ".".join(str(part) for part in item["loc"])
        + ": "
        + (
            item["msg"].removeprefix("Value error, ")
            if item["type"] == "value_error"
            else item["type"]
        )
        for item in error.errors()[:10]
    ]


def _unknown_references(
    kind: str, item: Any, fields: frozenset[str], metrics: set[str]
) -> list[str]:
    """References that normalisation could not resolve against the dictionary."""
    problems: list[str] = []

    def field(identity: str, where: str) -> None:
        if identity not in fields:
            problems.append(f"{where}: unknown_field")

    if kind == "attributes":
        field(item.field_id, "field_id")
    elif kind == "metrics":
        if item.measure_field_id:
            field(item.measure_field_id, "measure_field_id")
        for entry in item.filters:
            field(entry.field_id, "filters.field_id")
    elif kind == "synonyms":
        if item.target_kind == "dimension":
            if item.target.startswith("field:"):
                field(item.target[6:], "target")
            elif item.target not in STANDARD_DIMENSIONS and item.target != "time":
                problems.append("target: unknown_dimension")
        elif item.target not in metrics:
            problems.append("target: unknown_metric")
    elif kind == "examples" and item.expected is not None:
        for name in item.expected.metrics:
            if name not in metrics:
                problems.append("expected.metrics: unknown_metric")
        for entry in item.expected.group_by:
            if entry.startswith("field:"):
                field(entry[6:], "expected.group_by")
            elif entry not in STANDARD_DIMENSIONS and entry != "time":
                problems.append("expected.group_by: unknown_dimension")
        for entry in item.expected.filters:
            if entry.field.startswith("field:"):
                field(entry.field[6:], "expected.filters.field")
            elif entry.field not in STANDARD_DIMENSIONS or entry.field == "node":
                problems.append("expected.filters.field: unknown_dimension")
    return problems


def validate_items(raw: Any, field_ids: frozenset[str]) -> dict[str, Any]:
    """{"items": {kind: [valid items]}, "invalid": [{kind, index, item, errors}]}."""
    if not isinstance(raw, dict):
        return {
            "items": {},
            "invalid": [
                {"kind": "proposal", "index": 0, "item": None, "errors": ["not_an_object"]}
            ],
        }
    items: dict[str, list[Any]] = {kind: [] for kind, _ in _KINDS}
    invalid: list[dict[str, Any]] = []
    metric_names = set(STANDARD_METRIC_NAMES)
    parsed: list[tuple[str, int, Any, Any]] = []
    for kind, model in _KINDS:
        entries = raw.get(kind, [])
        if not isinstance(entries, list):
            invalid.append({"kind": kind, "index": 0, "item": None, "errors": ["not_a_list"]})
            continue
        for index, entry in enumerate(entries):
            try:
                parsed.append((kind, index, entry, model.model_validate(normalise(kind, entry))))
            except ValidationError as error:
                invalid.append(
                    {"kind": kind, "index": index, "item": entry, "errors": _errors(error)}
                )
    metric_names |= {item.id for kind, _i, _e, item in parsed if kind == "metrics"}
    for kind, index, entry, item in parsed:
        problems = _unknown_references(kind, item, field_ids, metric_names)
        if problems:
            invalid.append({"kind": kind, "index": index, "item": entry, "errors": problems})
        else:
            items[kind].append(item.model_dump(mode="json"))
    return {"items": items, "invalid": invalid}
