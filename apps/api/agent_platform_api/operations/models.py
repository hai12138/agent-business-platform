import base64
import json
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, model_validator

from agent_platform_api.business.domain import Definition

Source = Literal[
    "integration",
    "capability",
    "access",
    "identity",
    "role",
    "business",
    "agent",
    "release",
    "runtime",
    "command",
    "instance",
    "task",
    "invocation",
    "model",
]


class ObservationQuery(Definition):
    source: Source | None = None
    exceptions: bool = False
    query: str = Field(default="", max_length=160)
    outcome: str | None = Field(default=None, max_length=80)
    business_id: UUID | None = None
    instance_id: UUID | None = None
    actor_id: UUID | None = None
    trace_id: str | None = Field(default=None, max_length=160)
    from_time: AwareDatetime | None = None
    as_of: AwareDatetime | None = None
    cursor: str | None = Field(default=None, max_length=1024)
    limit: int = Field(default=50, ge=1, le=200)

    @model_validator(mode="after")
    def ordered(self) -> "ObservationQuery":
        if self.from_time and self.as_of and self.from_time > self.as_of:
            raise ValueError("start time follows snapshot")
        if self.cursor and not self.as_of:
            raise ValueError("cursor requires its snapshot time")
        if self.cursor:
            decode_cursor(self.cursor)
        return self


class Observation(Definition):
    id: UUID
    source: Source
    occurred_at: AwareDatetime
    actor_id: UUID | None = None
    action: str
    resource_type: str
    resource_id: UUID | None = None
    outcome: str
    trace_id: str | None = None
    business_id: UUID | None = None
    instance_id: UUID | None = None
    command_id: UUID | None = None
    agent_id: UUID | None = None
    error_code: str | None = None
    task_id: UUID | None = None


class ObservationPage(Definition):
    items: tuple[Observation, ...]
    total: int
    as_of: AwareDatetime
    next_cursor: str | None = None
    digest: str = ""


def encode_cursor(row: Observation) -> str:
    raw = json.dumps([row.occurred_at.isoformat(), row.source, str(row.id)]).encode()
    return base64.urlsafe_b64encode(raw).decode()


def decode_cursor(value: str) -> tuple[datetime, str, UUID]:
    try:
        parts = json.loads(base64.b64decode(value, altchars=b"-_", validate=True))
        if not isinstance(parts, list) or len(parts) != 3:
            raise ValueError()
        stamp = datetime.fromisoformat(parts[0])
        if stamp.tzinfo is None or parts[1] not in (
            "integration",
            "capability",
            "access",
            "identity",
            "role",
            "business",
            "agent",
            "release",
            "runtime",
            "command",
            "instance",
            "task",
            "invocation",
            "model",
        ):
            raise ValueError()
        return stamp.astimezone(UTC), parts[1], UUID(parts[2])
    except (ValueError, TypeError, KeyError) as error:
        raise ValueError("invalid observation cursor") from error


class ExportQuery(Definition):
    query: ObservationQuery
    expected_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
