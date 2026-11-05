import json
from hashlib import sha256
from typing import Literal, Self
from uuid import UUID

from pydantic import (
    AwareDatetime,
    Field,
    SerializerFunctionWrapHandler,
    model_serializer,
    model_validator,
)

from agent_platform_api.business.domain import Definition, ResourceReference

from .calendar_domain import CalendarDefinition

Mechanism = Literal["sla", "calendar", "trigger", "notification"]
Operation = Literal["create", "update", "publish", "disable"]


class PluginError(Exception):
    pass


def canonical(value: object) -> str:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )


def digest(value: Definition) -> str:
    return sha256(canonical(value.model_dump(mode="json")).encode()).hexdigest()


class Parameter(Definition):
    name: str = Field(pattern=r"^[a-z][a-z0-9_]{0,39}$")
    kind: Literal["boolean", "integer", "text", "resource_reference"]
    required: bool = Field(default=True, strict=True)
    minimum: int | None = Field(default=None, strict=True, ge=0, le=31536000)
    maximum: int | None = Field(default=None, strict=True, ge=0, le=31536000)
    max_length: int | None = Field(default=None, strict=True, ge=1, le=2000)

    @model_validator(mode="after")
    def bounded(self) -> Self:
        if self.kind == "integer":
            if self.minimum is None or self.maximum is None or self.minimum > self.maximum:
                raise ValueError("integer_parameter_bounds_required")
        elif self.minimum is not None or self.maximum is not None:
            raise ValueError("integer_bounds_only")
        if (self.kind == "text") != (self.max_length is not None):
            raise ValueError("text_length_bound_required_only_for_text")
        return self


class ExactReference(ResourceReference):
    @model_validator(mode="after")
    def exact_reference(self) -> Self:
        if self.version.casefold() in ("latest", "current", "default", "*"):
            raise ValueError("immutable_dependency_identity_required")
        return self


class Dependency(Definition):
    kind: Literal["plugin", "calendar", "service_identity", "channel", "data_egress_policy"]
    reference: ExactReference


class ManifestConfiguration(Definition):
    name: str = Field(min_length=1, max_length=160)
    mechanism: Mechanism
    environment: Literal["TEST"]
    parameters: tuple[Parameter, ...] = Field(default=(), max_length=50)
    dependencies: tuple[Dependency, ...] = Field(default=(), max_length=50)
    timer_semantics: Literal["elapsed", "working_time", "none"]
    pause_policy: Literal["retain_absolute_due_date"] = "retain_absolute_due_date"
    interrupting: bool = Field(default=False, strict=True)
    calendar: CalendarDefinition | None = None

    @model_serializer(mode="wrap")
    def legacy_wire(self, handler: SerializerFunctionWrapHandler) -> dict[str, object]:
        value: dict[str, object] = handler(self)
        if self.calendar is None:
            value.pop("calendar", None)
        return value

    @model_validator(mode="after")
    def finite_configuration(self) -> Self:
        if self.calendar is not None and (
            self.mechanism != "calendar" or self.timer_semantics != "working_time"
            or self.parameters or self.dependencies
        ):
            raise ValueError("calendar_profile_requires_standalone_working_calendar")
        if self.interrupting:
            raise ValueError("interrupting_sla_unqualified")
        if len({p.name for p in self.parameters}) != len(self.parameters):
            raise ValueError("duplicate_parameter")
        keys = [(d.kind, d.reference.resource_id, d.reference.version) for d in self.dependencies]
        if len(set(keys)) != len(keys):
            raise ValueError("duplicate_dependency")
        if self.mechanism in ("sla", "calendar") and self.timer_semantics == "none":
            raise ValueError("timer_semantics_required")
        if self.mechanism == "notification" and self.timer_semantics != "none":
            raise ValueError("notification_does_not_schedule")
        return self

    def validate_parameters(self, values: dict[str, object]) -> None:
        specifications = {p.name: p for p in self.parameters}
        if set(values) - specifications.keys() or any(
            p.required and p.name not in values for p in self.parameters
        ):
            raise PluginError("parameter_set_mismatch")
        for name, value in values.items():
            p = specifications[name]
            if p.kind == "boolean":
                valid = type(value) is bool
            elif p.kind == "integer":
                valid = (
                    type(value) is int
                    and p.minimum is not None
                    and p.maximum is not None
                    and p.minimum <= value <= p.maximum
                )
            elif p.kind == "text":
                valid = (
                    isinstance(value, str)
                    and p.max_length is not None
                    and len(value) <= p.max_length
                )
            else:
                try:
                    ExactReference.model_validate(value)
                except ValueError:
                    valid = False
                else:
                    valid = True
            if not valid:
                raise PluginError("parameter_type_or_bound_mismatch")


class ManifestRecord(Definition):
    id: UUID
    revision: int = Field(strict=True, ge=1)
    selected_revision: int = Field(strict=True, ge=1)
    configuration: ManifestConfiguration
    configuration_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    disabled: bool
    owner_id: UUID
    actor_id: UUID
    trace_id: UUID
    reason: str
    created_at: AwareDatetime


class PublishedManifest(Definition):
    id: UUID
    version: int = Field(strict=True, ge=1)
    configuration: ManifestConfiguration
    configuration_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    disabled: bool
    published_at: AwareDatetime
    schema_validated: Literal[True] = True
    execution_state: Literal["blocked"] = "blocked"
    blocker: Literal["calendar_and_runtime_qualification_required"] = (
        "calendar_and_runtime_qualification_required"
    )


class ManifestPage(Definition):
    items: tuple[ManifestRecord, ...]
    next_offset: int | None


class Command(Definition):
    reason: str = Field(min_length=1, max_length=2000)
    idempotency_key: UUID


class CreateManifest(Command):
    configuration: ManifestConfiguration


class UpdateManifest(CreateManifest):
    expected_revision: int = Field(strict=True, ge=1)


class PublishManifest(Command):
    expected_revision: int = Field(strict=True, ge=1)


class DisableManifest(PublishManifest):
    disabled: bool = Field(strict=True)

    @model_validator(mode="after")
    def disable_only(self) -> Self:
        if not self.disabled:
            raise ValueError("re_enable_not_supported")
        return self


class ManifestReceipt(Definition):
    manifest_id: UUID
    operation: Operation
    idempotency_key: UUID
    accepted_revision: int = Field(strict=True, ge=1)
    event_id: UUID
    version: int | None = None
