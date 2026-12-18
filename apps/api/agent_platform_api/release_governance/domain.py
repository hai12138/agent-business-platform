from datetime import datetime
from typing import Annotated, Literal, Self
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import Field, model_validator

from agent_platform_api.agent.availability_domain import AgentRuntimeAvailabilityState
from agent_platform_api.agent.domain import AgentVersion
from agent_platform_api.agent.entry_domain import AgentRuntimeConfiguration
from agent_platform_api.business.domain import Definition
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.environment import Environment as Environment

ChannelKind = Literal["web", "h5", "wechat", "wecom", "feishu", "api"]
Operation = Literal[
    "capture",
    "preflight",
    "promote",
    "pause",
    "resume",
    "disable",
    "rollback",
    "channel_create",
    "channel_update",
    "channel_verify",
    "channel_bind",
]
Hash = Annotated[str, Field(pattern="^[a-f0-9]{64}$")]


class ReleaseError(ValueError):
    pass


class Command(Definition):
    idempotency_key: UUID
    reason: str = Field(min_length=1, max_length=2000)
    confirmed: Literal[True]

    @model_validator(mode="after")
    def nonblank(self) -> Self:
        if not self.reason.strip():
            raise ValueError("reason_required")
        return self


class Capture(Command):
    configuration_id: UUID
    expected_configuration_revision: int = Field(ge=1)
    expected_availability_revision: int = Field(ge=1)
    environment: Environment = "TEST"


class Check(Definition):
    code: str
    passed: bool
    source_id: UUID | None = None
    source_hash: Hash | None = None
    rate_percent: int | None = None
    observed_at: datetime | None = None
    uncovered_publication_ids: tuple[UUID, ...] = ()
    has_negative: bool | None = None
    manual_passed: int | None = Field(default=None, exclude_if=lambda value: value is None)
    carried_from_version_id: UUID | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


class Source(Definition):
    version: AgentVersion
    configuration: AgentRuntimeConfiguration
    availability: AgentRuntimeAvailabilityState

    @property
    def content_hash(self) -> str:
        return snapshot_hash(self.version.model_dump(mode="json"))


class Candidate(Definition):
    id: UUID
    owner_id: UUID
    environment: Environment
    source: Source
    content_hash: Hash
    captured_at: datetime

    @model_validator(mode="after")
    def consistent(self) -> Self:
        source = self.source
        if (
            self.content_hash != source.content_hash
            or source.configuration.agent_version_id != source.version.id
            or source.configuration.agent_id != source.version.agent_id
            or source.configuration.agent_hash != source.version.integrity_hash
            or source.availability.configuration_id != source.configuration.id
            or source.availability.configuration_revision != source.configuration.revision
            or source.availability.configuration_digest != source.configuration.digest
            or not source.availability.enabled
        ):
            raise ValueError("release_source_mismatch")
        return self


class Preflight(Definition):
    id: UUID
    candidate_id: UUID
    content_hash: Hash
    checks: tuple[Check, ...]
    checked_at: datetime

    @property
    def passed(self) -> bool:
        return bool(self.checks) and all(item.passed for item in self.checks)


class Promote(Command):
    preflight_id: UUID


class Lifecycle(Command):
    expected_revision: int = Field(ge=1)


class Deployment(Definition):
    id: UUID
    candidate_id: UUID
    agent_id: UUID
    agent_version_id: UUID
    content_hash: Hash
    environment: Environment
    owner_id: UUID
    revision: int = Field(ge=1)
    state: Literal["active", "paused", "disabled"]
    created_at: datetime
    changed_at: datetime


class BrowserSettings(Definition):
    kind: Literal["web", "h5"]
    # "visitor": a public link for anonymous visitors (omitted from the stored form while "entry").
    audience: Literal["entry", "visitor"] = Field(
        default="entry", exclude_if=lambda value: value == "entry"
    )


class WechatSettings(Definition):
    """WeChat ClawBot: no platform secret; the audience is the only configuration."""

    kind: Literal["wechat"]


class WecomSettings(Definition):
    kind: Literal["wecom"]
    corporation_id: str = Field(min_length=1, max_length=200)
    application_id: str = Field(min_length=1, max_length=200)
    credential_reference: UUID
    verification_reference: UUID
    encryption_reference: UUID


class FeishuSettings(Definition):
    kind: Literal["feishu"]
    application_id: str = Field(min_length=1, max_length=200)
    credential_reference: UUID
    verification_reference: UUID
    encryption_reference: UUID


class ApiSettings(Definition):
    kind: Literal["api"]
    service_identity_id: UUID
    credential_reference: UUID
    requests_per_minute: int = Field(ge=1, le=10000)


Settings = Annotated[
    BrowserSettings | WechatSettings | WecomSettings | FeishuSettings | ApiSettings,
    Field(discriminator="kind"),
]


class ChannelConfiguration(Definition):
    name: str = Field(min_length=1, max_length=160)
    settings: Settings
    # An additional intersection, never a replacement for pinned entry policy; empty means the
    # channel adds no audience of its own and follows the entry's.
    audience_user_ids: tuple[UUID, ...] = Field(default=(), max_length=200)
    callback_url: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def bounded(self) -> Self:
        if not self.name.strip() or len(set(self.audience_user_ids)) != len(self.audience_user_ids):
            raise ValueError("invalid_channel_configuration")
        if self.settings.kind in ("web", "h5", "wechat", "api"):
            if self.callback_url is not None:
                raise ValueError("callback_not_applicable")
        elif self.callback_url is not None:
            url = urlsplit(self.callback_url)
            if (
                url.scheme != "https"
                or not url.hostname
                or url.username
                or url.password
                or url.fragment
            ):
                raise ValueError("invalid_callback_url")
        return self


class CreateChannel(Command):
    agent_id: UUID
    environment: Environment = "TEST"
    configuration: ChannelConfiguration


class UpdateChannel(Lifecycle):
    configuration: ChannelConfiguration
    enabled: bool


class BindChannel(Lifecycle):
    deployment_id: UUID
    expected_deployment_revision: int = Field(ge=1)


class Channel(Definition):
    id: UUID
    agent_id: UUID
    environment: Environment
    owner_id: UUID
    revision: int = Field(ge=1)
    configuration: ChannelConfiguration
    enabled: bool = False
    deployment_id: UUID | None = None
    verification_checks: tuple[Check, ...] = ()
    verified_configuration_hash: Hash | None = None
    created_at: datetime
    changed_at: datetime


class AuthorityTarget(Definition):
    resource: Literal["agent_release", "conversation_channel_binding"]
    action: str
    id: UUID | None
    owner_id: UUID | None
    environment: Environment


class Receipt(Definition):
    id: UUID
    actor_id: UUID
    operation: Operation
    key: UUID
    request_hash: Hash
    resource_id: UUID
    revision: int
    result_id: UUID
    trace_id: UUID
    recorded_at: datetime
    authority: tuple[AuthorityTarget, ...]


class PageQuery(Definition):
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0, le=10000)
    environment: Environment = "TEST"


class TestReleaseItem(Definition):
    source_kind: Literal["test_availability"] = "test_availability"
    configuration: AgentRuntimeConfiguration
    version: AgentVersion
    availability: AgentRuntimeAvailabilityState | None
    state: Literal["enabled", "disabled", "stale", "unavailable"]


class TestReleasePage(Definition):
    items: tuple[TestReleaseItem, ...]
    next_offset: int | None
    scope: Literal["visible_page"] = "visible_page"
    observed_at: datetime
    enabled_count: int
    version_count: int
