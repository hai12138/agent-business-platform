"""A compact, lossless rendering of an output schema for the prompt.

Only two things differ from `json.dumps(schema)`: JSON separators without spaces, and pydantic's
auto-generated `title` annotations are left out where they merely restate the field or definition
name. Constraints, enums, patterns, ranges, required lists, the discriminator and every
`description` stay (the tests walk the original and the compact schema side by side). Key order is
pydantic's (deterministic), so the text is byte-stable across calls and a provider's prefix cache
keeps matching."""

from __future__ import annotations

import json
from typing import Any

_SCHEMA_CONTAINERS = ("properties", "$defs", "definitions", "patternProperties")


def _auto_title(name: str) -> str:
    # pydantic: field_name -> "Field Name"
    return name.replace("_", " ").title()


def _compact(node: Any, auto: str | None) -> Any:
    if isinstance(node, list):
        return [_compact(item, None) for item in node]
    if not isinstance(node, dict):
        return node
    result: dict[str, Any] = {}
    for key, value in node.items():
        if key == "title" and isinstance(value, str) and auto is not None and value == auto:
            continue
        if key in _SCHEMA_CONTAINERS and isinstance(value, dict):
            names_are_defs = key in ("$defs", "definitions")
            result[key] = {
                name: _compact(sub, name if names_are_defs else _auto_title(name))
                for name, sub in value.items()
            }
        else:
            result[key] = _compact(value, None)
    return result


def compact_schema(schema: dict[str, Any]) -> dict[str, Any]:
    return _compact(schema, None)  # type: ignore[no-any-return]


def schema_text(schema: dict[str, Any], *, compact: bool = True) -> str:
    if compact:
        return json.dumps(
            compact_schema(schema), ensure_ascii=False, allow_nan=False, separators=(",", ":")
        )
    return json.dumps(schema, ensure_ascii=False, allow_nan=False)
