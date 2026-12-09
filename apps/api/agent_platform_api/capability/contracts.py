import hashlib
import json
from typing import Literal, Self
from uuid import UUID

from pydantic import Field, model_validator

from agent_platform_api.environment import Environment

from .mapping import MappingDefinition
from .models import ContractModel


class ValueSchema(ContractModel):
    """Closed, bounded JSON Schema subset; unsupported keywords fail validation."""

    type: Literal["object", "array", "string", "integer", "number", "boolean", "null"]
    properties: dict[str, "ValueSchema"] = Field(default_factory=dict, max_length=100)
    required: tuple[str, ...] = Field(default=(), max_length=100)
    items: "ValueSchema | None" = None
    additionalProperties: Literal[False] = False
    maxLength: int = Field(default=10000, ge=1, le=100000)
    maxItems: int = Field(default=1000, ge=1, le=10000)

    @model_validator(mode="after")
    def shape(self) -> Self:
        if len(set(self.required)) != len(self.required) or not set(self.required) <= set(
            self.properties
        ):
            raise ValueError("invalid required fields")
        if self.type != "object" and (self.properties or self.required):
            raise ValueError("properties require object")
        if (self.type == "array") != (self.items is not None):
            raise ValueError("array requires items")
        if any(not key or len(key) > 100 or "\x00" in key for key in self.properties):
            raise ValueError("invalid field name")
        return self


class ProviderReference(ContractModel):
    source_id: UUID
    binding_id: UUID
    revision: int = Field(ge=1)


class CapabilityReference(ContractModel):
    capability_id: UUID
    version: int = Field(ge=1)


class ResultVerification(ContractModel):
    field_path: tuple[str, ...] = Field(min_length=1, max_length=10)
    expected: str | int | float | bool
    query: CapabilityReference | None = None
    query_input: MappingDefinition | None = Field(default=None, exclude_if=lambda v: v is None)
    query_output: MappingDefinition | None = Field(default=None, exclude_if=lambda v: v is None)
    query_correlation_path: tuple[str, ...] | None = Field(
        default=None, min_length=1, max_length=10, exclude_if=lambda v: v is None
    )

    @model_validator(mode="after")
    def query_plan(self) -> Self:
        supplied = (self.query_input, self.query_output, self.query_correlation_path)
        if any(value is not None for value in supplied) and (
            self.query is None or any(value is None for value in supplied)
        ):
            raise ValueError("complete verification Query mapping required")
        return self


class EventContract(ContractModel):
    name: str = Field(min_length=1, max_length=160)
    signature_required: Literal[True] = True
    freshness_seconds: int = Field(default=300, ge=1, le=3600)
    correlation: Literal["invocation_id"] = "invocation_id"
    callback_provider: ProviderReference | None = Field(
        default=None, exclude_if=lambda v: v is None
    )


class CapabilityContract(ContractModel):
    schema_version: Literal["1"] = "1"
    kind: Literal["Query", "Action", "Event"]
    semantics: str = Field(min_length=1, max_length=2000)
    side_effect: Literal["none", "external_write", "external_event"]
    risk: Literal["low", "medium", "high"]
    classification: Literal["Public", "Internal", "Sensitive", "Restricted"]
    authorization_action: Literal["query", "action", "subscribe"]
    provider: ProviderReference
    environment: Environment = "TEST"
    input_schema: ValueSchema
    output_schema: ValueSchema
    intent: Literal["sync", "async"]
    idempotency: Literal["none", "provider_key", "verify_before_retry"] = "none"
    timeout_seconds: int = Field(ge=1, le=120)
    max_query_retries: int = Field(default=0, ge=0, le=3)
    verification: ResultVerification | None = None
    event: EventContract | None = None
    compensatable: bool = False
    compensation: CapabilityReference | None = None
    compensation_input: MappingDefinition | None = Field(
        default=None, exclude_if=lambda v: v is None
    )

    @model_validator(mode="after")
    def explicit_safety(self) -> Self:
        if (
            self.authorization_action
            != {"Query": "query", "Action": "action", "Event": "subscribe"}[self.kind]
        ):
            raise ValueError("independent capability action required")
        if (
            self.side_effect
            != {"Query": "none", "Action": "external_write", "Event": "external_event"}[self.kind]
        ):
            raise ValueError("side effect does not match kind")
        if self.kind == "Action" and (self.idempotency == "none" or self.verification is None):
            raise ValueError("Action requires idempotency and result verification")
        if self.kind != "Query" and self.max_query_retries:
            raise ValueError("automatic retries are restricted to Query")
        if (self.kind == "Event" or self.intent == "async") != (self.event is not None):
            raise ValueError("external wait requires event contract")
        if self.kind == "Event" and self.intent != "async":
            raise ValueError("Event requires async intent")
        if self.compensatable != (self.compensation is not None):
            raise ValueError("compensation requires an explicit reference")
        if self.kind != "Action" and self.compensatable:
            raise ValueError("only Action has a compensatable effect")
        if self.compensation_input is not None and not self.compensatable:
            raise ValueError("compensation mapping requires explicit compensation")
        return self

    def digest(self) -> str:
        value = json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(value.encode()).hexdigest()
