import hashlib
import json
from datetime import datetime
from typing import Literal
from uuid import UUID

from .domain import Blueprint, Definition
from .readiness import Dependency, Readiness


class BusinessVersion(Definition):
    id: UUID
    business_id: UUID
    revision: int
    blueprint: Blueprint
    dependencies: tuple[Dependency, ...]
    readiness: Readiness
    actor_id: UUID
    trace_id: UUID
    frozen_at: datetime
    integrity_hash: str
    status: Literal["Frozen"] = "Frozen"


def snapshot_hash(payload: dict[str, object]) -> str:
    content = {k: v for k, v in payload.items() if k not in ("integrity_hash", "status")}
    canonical = json.dumps(
        content, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
