"""AI structure analysis of a dataset: the minimised prompt description and proposal validation.

Only the latest structure snapshot and the current draft feed the description: names, types,
comments, nullability, key flags, estimated rows, and value statistics for fields whose current
classification is Public. Never credentials, headers, connection details or binding ids."""

from __future__ import annotations

from typing import Any, get_args

from .domain import Classification, Dataset, DatasetDefinition, FieldType, StructureSnapshot

METRIC_KINDS = ("count", "count_distinct", "sum", "avg", "max", "min", "ratio")
TIME_SEMANTICS = ("event", "snapshot", "cumulative", "static")
FIELD_KEYS = {
    "source_name", "label", "type", "unit", "enum_values", "classification", "role",
    "row_permission",
}  # fmt: skip
DATASET_KEYS = {"time_semantics", "fetch_mode", "primary_key", "time_field", "grain"}
METRIC_KEYS = {"name", "kind", "field", "description"}
MAX_ITEMS = 300


def _stats_of(column: dict[str, Any]) -> dict[str, Any] | None:
    stats = column.get("stats")
    return stats if isinstance(stats, dict) else None


def build_description(
    dataset: Dataset, snapshot: StructureSnapshot, draft: DatasetDefinition | None
) -> tuple[dict[str, Any], list[str]]:
    """(description sent to the model, source names whose value statistics are included)."""
    content: dict[str, Any] = dict(snapshot.content)
    current = {f.source_name: f for f in draft.fields} if draft else {}
    primary = set(
        draft.primary_key if draft and draft.primary_key else content.get("primary_key", [])
    )
    if dataset.kind == "postgresql_relation":
        columns = {c["name"]: c for c in content.get("columns", []) if isinstance(c, dict)}
        listed = [
            {
                "source_name": name,
                "type": column.get("type", ""),
                "comment": column.get("comment", ""),
                "nullable": not column.get("not_null", False),
                "stats": _stats_of(column),
            }
            for name, column in columns.items()
        ]
        subject = {
            "relation": f"{content.get('schema')}.{content.get('relation')}",
            "relation_kind": content.get("kind", ""),
            "relation_comment": content.get("comment", ""),
            "estimated_rows": content.get("estimated_rows", -1),
        }
    else:
        selected = content.get("selected_list_path", "")
        candidate: dict[str, Any] = next(
            (c for c in content.get("list_candidates", []) if c.get("list_path") == selected), {}
        )
        listed = [
            {
                "source_name": f["source_name"],
                "type": f.get("type", ""),
                "comment": f.get("description", ""),
                "nullable": True,
                "stats": None,
            }
            for f in candidate.get("fields", [])
        ]
        subject = {
            "endpoint": str(dataset.locator.get("path", "")),
            "list_path": selected,
            "parameters": [
                {"name": p.get("name"), "purpose": p.get("purpose")}
                for p in content.get("params", [])
            ],
        }
    if draft:
        known = {f["source_name"] for f in listed}
        listed += [
            {
                "source_name": f.source_name,
                "type": f.type,
                "comment": "",
                "nullable": True,
                "stats": None,
            }
            for f in draft.fields
            if f.source_name not in known
        ]
    fields: list[dict[str, Any]] = []
    with_stats: list[str] = []
    for item in listed[:MAX_ITEMS]:
        name = item["source_name"]
        field = current.get(name)
        classification = field.classification if field else "Public"
        entry: dict[str, Any] = {
            "source_name": name,
            "type": item["type"],
            "comment": item["comment"],
            "nullable": item["nullable"],
            "primary_key": name in primary,
            "label": field.label if field else name,
            "classification": classification,
        }
        if classification == "Public" and item["stats"] is not None:
            entry["stats"] = item["stats"]
            with_stats.append(name)
        fields.append(entry)
    description = {
        "dataset": {
            "name": dataset.name,
            "description": dataset.description,
            "source_kind": "database" if dataset.kind == "postgresql_relation" else "rest_api",
            **subject,
        },
        "fields": fields,
    }
    return description, with_stats


def validate_items(proposal: Any, definition_fields: dict[str, str]) -> dict[str, Any]:
    """Per-item validation; valid items are kept, the rest listed with reasons.
    `definition_fields` maps every known source name to its current type."""
    items: dict[str, Any] = {"fields": [], "dataset": {}, "candidate_metrics": []}
    invalid: list[dict[str, Any]] = []
    if not isinstance(proposal, dict):
        return {
            "items": items,
            "invalid": [{"kind": "proposal", "index": 0, "errors": ["not_an_object"]}],
        }
    types = set(get_args(FieldType))
    classes = set(get_args(Classification))
    proposed_types = dict(definition_fields)
    raw_fields = proposal.get("fields", [])
    for index, raw in enumerate(raw_fields[:MAX_ITEMS] if isinstance(raw_fields, list) else []):
        errors: list[str] = []
        if not isinstance(raw, dict):
            invalid.append({"kind": "field", "index": index, "errors": ["not_an_object"]})
            continue
        name = raw.get("source_name")
        errors += [f"unknown_key:{k}" for k in raw if k not in FIELD_KEYS]
        if name not in definition_fields:
            errors.append("unknown_source_name")
        label, kind = raw.get("label"), raw.get("type")
        if "label" in raw and not (isinstance(label, str) and 1 <= len(label) <= 80):
            errors.append("bad_label")
        if "type" in raw and kind not in types:
            errors.append("bad_type")
        unit = raw.get("unit")
        if unit is not None and not (isinstance(unit, str) and len(unit) <= 20):
            errors.append("bad_unit")
        values = raw.get("enum_values")
        resulting = kind if kind in types else definition_fields.get(str(name), "text")
        if values is not None:
            if (
                not isinstance(values, list)
                or len(values) > 100
                or any(not isinstance(v, str) or not v or len(v) > 80 for v in values)
                or len(set(values)) != len(values)
            ):
                errors.append("bad_enum_values")
            elif values and resulting != "enum":
                errors.append("enum_values_require_enum_type")
        if "classification" in raw and raw["classification"] not in classes:
            errors.append("bad_classification")
        if "role" in raw and raw["role"] not in ("dimension", "measure", "none"):
            errors.append("bad_role")
        if "row_permission" in raw and not isinstance(raw["row_permission"], bool):
            errors.append("bad_row_permission")
        if errors:
            invalid.append({"kind": "field", "index": index, "errors": errors})
            continue
        items["fields"].append(raw)
        if kind in types:
            proposed_types[str(name)] = str(kind)
    suggestion = proposal.get("dataset", {})
    if isinstance(suggestion, dict):
        for key, value in suggestion.items():
            error = None
            if key not in DATASET_KEYS:
                error = "unknown_key"
            elif key == "time_semantics" and value not in TIME_SEMANTICS:
                error = "bad_time_semantics"
            elif key == "fetch_mode" and value not in ("synced", "live"):
                error = "bad_fetch_mode"
            elif key == "grain" and value not in ("day", "hour", "minute", None):
                error = "bad_grain"
            elif key == "primary_key" and not (
                isinstance(value, list)
                and len(value) <= 20
                and all(v in definition_fields for v in value)
            ):
                error = "bad_primary_key"
            elif (
                key == "time_field"
                and value is not None
                and proposed_types.get(str(value)) not in ("date", "datetime")
            ):
                error = "bad_time_field"
            if error:
                invalid.append({"kind": "dataset", "key": key, "errors": [error]})
            else:
                items["dataset"][key] = value
    elif suggestion is not None:
        invalid.append({"kind": "dataset", "key": "", "errors": ["not_an_object"]})
    raw_metrics = proposal.get("candidate_metrics", [])
    for index, raw in enumerate(raw_metrics[:50] if isinstance(raw_metrics, list) else []):
        errors = []
        if not isinstance(raw, dict):
            invalid.append(
                {"kind": "candidate_metric", "index": index, "errors": ["not_an_object"]}
            )
            continue
        errors += [f"unknown_key:{k}" for k in raw if k not in METRIC_KEYS]
        name = raw.get("name")
        if not (isinstance(name, str) and 1 <= len(name) <= 80):
            errors.append("bad_name")
        if raw.get("kind") not in METRIC_KINDS:
            errors.append("bad_kind")
        field = raw.get("field")
        if raw.get("kind") not in ("count", "ratio") and field not in definition_fields:
            errors.append("unknown_field")
        elif field is not None and raw.get("kind") != "ratio" and field not in definition_fields:
            errors.append("unknown_field")
        description = raw.get("description", "")
        if not isinstance(description, str) or len(description) > 200:
            errors.append("bad_description")
        if errors:
            invalid.append({"kind": "candidate_metric", "index": index, "errors": errors})
        else:
            items["candidate_metrics"].append(raw)
    return {"items": items, "invalid": invalid}


def valid_item_count(checked: dict[str, Any]) -> int:
    items = checked["items"]
    return len(items["fields"]) + len(items["dataset"]) + len(items["candidate_metrics"])
