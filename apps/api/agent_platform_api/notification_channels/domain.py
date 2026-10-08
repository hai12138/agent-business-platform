import json
from hashlib import sha256
from typing import Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, Field, model_validator

from agent_platform_api.business.domain import Definition

Operation = Literal["create", "update", "publish", "disable"]


class ChannelError(Exception):
    pass


def canonical(value: object) -> str:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )


def digest(value: Definition) -> str:
    return sha256(canonical(value.model_dump(mode="json")).encode()).hexdigest()


class ChannelConfiguration(Definition):
    name: str = Field(min_length=1, max_length=160)
    environment: Literal["TEST"]
    mode: Literal["local_intent_only"]


class ChannelRecord(Definition):
    id: UUID
    revision: int = Field(strict=True, ge=1)
    selected_revision: int = Field(strict=True, ge=1)
    configuration: ChannelConfiguration
    configuration_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    disabled: bool
    owner_id: UUID
    actor_id: UUID
    trace_id: UUID
    reason: str
    created_at: AwareDatetime


class PublishedChannel(Definition):
    id: UUID
    version: int = Field(strict=True, ge=1)
    configuration: ChannelConfiguration
    configuration_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    disabled: bool
    published_at: AwareDatetime
    schema_validated: Literal[True] = True
    external_delivery_enabled: Literal[False] = False


class ChannelPage(Definition):
    items: tuple[ChannelRecord, ...]
    next_offset: int | None


class Command(Definition):
    reason: str = Field(min_length=1, max_length=2000)
    idempotency_key: UUID


class CreateChannel(Command):
    configuration: ChannelConfiguration


class UpdateChannel(CreateChannel):
    expected_revision: int = Field(strict=True, ge=1)


class PublishChannel(Command):
    expected_revision: int = Field(strict=True, ge=1)


class DisableChannel(PublishChannel):
    disabled: bool = Field(strict=True)

    @model_validator(mode="after")
    def disable_only(self) -> Self:
        if not self.disabled:
            raise ValueError("re_enable_not_supported")
        return self


class ChannelReceipt(Definition):
    channel_id: UUID
    operation: Operation
    idempotency_key: UUID
    accepted_revision: int = Field(strict=True, ge=1)
    event_id: UUID
    version: int | None = None
