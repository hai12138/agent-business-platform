"""Validity of a relation `dataset A fields → dataset B primary key` (E3 model validation)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from .domain import DatasetDefinition
from .sync_repository import PostgresSyncRepository

CATEGORY = {"enum": "text"}


@dataclass(frozen=True)
class TargetSync:
    """What the latest completed sync of the target says about its stored keys."""

    duplicates: int | None
    live: bool = False  # a live target: key uniqueness is checked at query time


def category(kind: str) -> str:
    return CATEGORY.get(kind, kind)


def target_sync(sync: PostgresSyncRepository, dataset_id: object) -> TargetSync | None:
    """None when the target has no completed sync (or none that recorded a key check)."""
    run = sync.latest_completed_run(dataset_id)  # type: ignore[arg-type]
    check = (run or {}).get("schema_check") or {}
    key_check = check.get("key_check")
    if run is None or not isinstance(key_check, dict):
        return None
    duplicates = key_check.get("duplicates")
    return TargetSync(int(duplicates) if isinstance(duplicates, int) else None)


def validate_relation(
    source: DatasetDefinition,
    from_fields: Sequence[str],
    target: DatasetDefinition | None,
    sync: TargetSync | None,
) -> list[str]:
    """Reason codes for an invalid relation; an empty list means valid."""
    if target is None or not target.primary_key:
        return ["target_without_primary_key"]
    codes: list[str] = []
    source_types = {f.source_name: f.type for f in source.fields}
    target_types = {f.source_name: f.type for f in target.fields}
    if len(from_fields) != len(target.primary_key) or any(
        name not in source_types for name in from_fields
    ):
        codes.append("target_key_mismatch")
    elif any(
        category(source_types[name]) != category(target_types.get(key, ""))
        for name, key in zip(from_fields, target.primary_key, strict=True)
    ):
        codes.append("target_key_mismatch")
    if sync is None:
        codes.append("target_not_synced")
    elif sync.duplicates != 0:
        codes.append("target_keys_not_unique")
    return codes
