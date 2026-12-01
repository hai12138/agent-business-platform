"""Version-free data-access rules over the version-pinned business_subject_policies rows."""

from __future__ import annotations

import json
from typing import Any, Literal
from uuid import UUID

from .errors import DataAccessDuplicateSubjectError

Scope = Literal["participants", "all"]
Fields = Literal["own_nodes", "all_nodes"]
_DATA_SCOPE: dict[str, str] = {"participants": "instance_participant", "all": "all"}
_SCOPE_OF = {value: key for key, value in _DATA_SCOPE.items()}


def is_data_access_row(row: dict[str, Any]) -> bool:
    return (
        row["action"] == "read"
        and row["resource_type"] == "business_resource"
        and row["effect"] == "allow"
        and row["environment"] == "TEST"
        and row["data_scope"] in _SCOPE_OF
        and row.get("field_scope") in ("own_nodes", "all_nodes")
        and not row.get("resource_ids")
    )


def _subject_key(subject: Any) -> str:
    return json.dumps(subject, sort_keys=True)


def collapse(rows: tuple[dict[str, Any], ...]) -> list[dict[str, Any]]:
    """One rule per subject/scope/fields, however many versions carry it."""
    rules: dict[tuple[str, str, str], dict[str, Any]] = {}
    for row in rows:
        if not is_data_access_row(row):
            continue
        scope = _SCOPE_OF[row["data_scope"]]
        key = (_subject_key(row["subject"]), scope, row["field_scope"])
        rules.setdefault(
            key, {"subject": row["subject"], "scope": scope, "fields": row["field_scope"]}
        )
    return list(rules.values())


def expand(
    rules: tuple[dict[str, Any], ...], version_ids: tuple[UUID, ...]
) -> tuple[dict[str, Any], ...]:
    subjects = [_subject_key(rule["subject"]) for rule in rules]
    if len(set(subjects)) != len(subjects):
        raise DataAccessDuplicateSubjectError("data_access_duplicate_subject")
    return tuple(
        {
            "subject": rule["subject"],
            "action": "read",
            "resource_type": "business_resource",
            "effect": "allow",
            "data_scope": _DATA_SCOPE[rule["scope"]],
            "field_scope": rule["fields"],
            "resource_ids": [],
            "environment": "TEST",
            "business_version_id": version,
        }
        for rule in rules
        for version in version_ids
    )


def writable(row: dict[str, Any]) -> dict[str, Any]:
    """An existing open row as a replacement-write row."""
    return {
        "subject": row["subject"],
        "action": row["action"],
        "resource_type": row["resource_type"],
        "effect": row["effect"],
        "data_scope": row["data_scope"],
        "field_scope": row.get("field_scope"),
        "resource_ids": [str(v) for v in row.get("resource_ids", ())],
        "environment": row["environment"],
        "business_version_id": row.get("business_version_id"),
    }
