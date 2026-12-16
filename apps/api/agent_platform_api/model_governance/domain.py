from datetime import datetime
from decimal import Decimal
from typing import Literal, Self
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import Field, model_validator

from agent_platform_api.business.domain import Definition, ResourceReference
from agent_platform_api.environment import Environment as Environment
from agent_platform_api.provider_boundary import (
    model_literal_host_allowed,
    model_scheme_allowed,
)

Kind = Literal["registry", "policy"]
PLATFORM_TASKS = frozenset(
    (
        "business_modeling",
        "structured_extraction",
        "workflow_analysis",
        "document_vision",
        "test_generation",
        "background_evaluation",
    )
)
RUNTIME_TASKS = frozenset(("fast", "reasoning", "vision", "reranker", "fallback"))


class MetadataError(Exception):
    pass


class ModelCallSettings(Definition):
    """Technical defaults only; never price, money or egress authority."""

    timeout_seconds: int = Field(default=120, strict=True, ge=1, le=600)
    # Retained only so stored registry revisions still parse; never sent to a model.
    max_output_tokens: int | None = Field(default=None, strict=True, ge=1, le=393216)
    stream: Literal[False] = False
    retry_limit: Literal[0] = 0


class ModelConfiguration(Definition):
    name: str = Field(min_length=1, max_length=160)
    provider: str = Field(min_length=1, max_length=80)
    model_id: str = Field(min_length=1, max_length=200)
    endpoint: str = Field(min_length=1, max_length=2048)
    type: Literal["Chat", "Embedding", "Vision", "Reranker"]
    location: Literal["local", "cloud"]
    environment: Environment = "TEST"
    call_settings: ModelCallSettings | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    credential_reference: str | None = Field(
        default=None, max_length=200, pattern=r"^credential://[A-Za-z0-9][A-Za-z0-9._/-]*$"
    )
    # Omit unspecified dimensions: historical eight-field payload digests are immutable.
    embedding_dimensions: int | None = Field(
        default=None, strict=True, ge=1, le=65536, exclude_if=lambda value: value is None
    )
    # Chat only; absent means `none`. The business analyst uses the model's highest reasoning.
    reasoning: (
        Literal["deepseek", "qwen", "openai_effort", "glm", "vllm_template", "ollama_think", "none"]
        | None
    ) = Field(default=None, exclude_if=lambda value: value is None)
    # Plain http to a PUBLIC address is refused unless the owner accepts that the API key and the
    # content then travel in clear text. Absent means false (historical payload digests unchanged).
    allow_plaintext_public_http: bool = Field(default=False, exclude_if=lambda value: not value)

    @model_validator(mode="after")
    def metadata_only(self) -> Self:
        if self.embedding_dimensions is not None and self.type != "Embedding":
            raise ValueError("embedding_dimensions_require_embedding_type")
        if self.reasoning is not None and self.type != "Chat":
            raise ValueError("reasoning_requires_chat_type")
        endpoint = urlsplit(self.endpoint)
        if (
            endpoint.scheme == "http"
            and endpoint.hostname
            and not self.allow_plaintext_public_http
            and model_literal_host_allowed(endpoint.hostname, "cloud")
            and not model_literal_host_allowed(endpoint.hostname, "local")
        ):
            # A numeric public address over plain http: name the rule instead of a generic error.
            raise ValueError("endpoint_http_requires_private")
        if (
            endpoint.scheme not in ("https", "http")
            or not endpoint.hostname
            or endpoint.username is not None
            or endpoint.password is not None
            or endpoint.query
            or endpoint.fragment
            or "?" in self.endpoint
            or "#" in self.endpoint
            or "\\" in self.endpoint
            or any(c.isspace() for c in self.endpoint)
            or not model_scheme_allowed(
                endpoint.scheme, self.location, self.allow_plaintext_public_http
            )
            or not model_literal_host_allowed(endpoint.hostname, self.location)
        ):
            raise ValueError("invalid_metadata_endpoint")
        if self.allow_plaintext_public_http and (
            endpoint.scheme != "http" or self.provider in ("DeepSeek", "阿里百炼")
        ):
            raise ValueError("plaintext_public_http_not_applicable")
        _ = endpoint.port
        return self


class Money(Definition):
    amount: str = Field(pattern=r"^(0|[1-9][0-9]{0,17})(\.[0-9]{1,6})?$")
    currency: str = Field(pattern=r"^[A-Z]{3}$")


class Limits(Definition):
    concurrency: int | None = Field(default=None, strict=True, gt=0)
    modeling_concurrency: int | None = Field(default=None, strict=True, gt=0)
    evaluation_concurrency: int | None = Field(default=None, strict=True, gt=0)
    requests_per_minute: int | None = Field(default=None, strict=True, gt=0)
    tokens_per_minute: int | None = Field(default=None, strict=True, gt=0)
    timeout_seconds: int | None = Field(default=None, strict=True, gt=0)
    max_output_tokens: int | None = Field(default=None, strict=True, gt=0)
    context_tokens: int | None = Field(default=None, strict=True, gt=0)
    retry_limit: int | None = Field(default=None, strict=True, ge=0)
    daily_tokens: int | None = Field(default=None, strict=True, gt=0)
    daily_money: Money | None = None
    monthly_money: Money | None = None

    @model_validator(mode="after")
    def output_fits(self) -> Self:
        if (
            self.max_output_tokens is not None
            and self.context_tokens is not None
            and self.max_output_tokens > self.context_tokens
        ):
            raise ValueError("output_exceeds_context")
        return self


class PolicyConfiguration(Definition):
    name: str = Field(min_length=1, max_length=160)
    scope: Literal["platform", "agent"]
    pool: Literal["platform_ai", "agent_runtime"]
    environment: Environment = "TEST"
    agent_id: UUID | None = None
    parent_policy: ResourceReference | None = None
    bindings: dict[str, ResourceReference] = Field(default_factory=dict, max_length=6)
    limits: Limits = Limits()
    data_location: Literal["local", "cloud"]
    cloud_fallback: bool = Field(strict=True)

    @model_validator(mode="after")
    def exact_scope(self) -> Self:
        if self.scope == "agent":
            if not self.agent_id or not self.parent_policy or self.pool != "agent_runtime":
                raise ValueError("agent_parent_required")
        elif self.agent_id is not None or self.parent_policy is not None:
            raise ValueError("platform_parent_forbidden")
        allowed = PLATFORM_TASKS if self.pool == "platform_ai" else RUNTIME_TASKS
        if not set(self.bindings) <= allowed:
            raise ValueError("wrong_pool_binding")
        for ref in (
            *self.bindings.values(),
            *((self.parent_policy,) if self.parent_policy else ()),
        ):
            if not ref.version.isascii() or not ref.version.isdecimal() or int(ref.version) < 1:
                raise ValueError("exact_positive_revision_required")
            if str(int(ref.version)) != ref.version:
                raise ValueError("canonical_revision_required")
        if self.data_location == "local" and self.cloud_fallback:
            raise ValueError("local_cloud_fallback_conflict")
        return self


def tightening(child: PolicyConfiguration, parent: PolicyConfiguration) -> None:
    if (
        parent.scope != "platform"
        or parent.pool != child.pool
        or parent.environment != child.environment
        or (parent.data_location == "local" and child.data_location != "local")
        or (not parent.cloud_fallback and child.cloud_fallback)
    ):
        raise MetadataError("policy_parent_conflict")
    for key in Limits.model_fields:
        lower, upper = getattr(child.limits, key), getattr(parent.limits, key)
        if lower is None or upper is None:
            continue
        if isinstance(lower, Money) and isinstance(upper, Money):
            if lower.currency != upper.currency or Decimal(lower.amount) > Decimal(upper.amount):
                raise MetadataError("policy_money_conflict")
        elif isinstance(lower, int) and isinstance(upper, int) and lower > upper:
            raise MetadataError("policy_ceiling_conflict")
    try:
        Limits.model_validate(
            {
                key: value if value is not None else getattr(parent.limits, key)
                for key, value in child.limits.model_dump().items()
            }
        )
    except ValueError as error:
        raise MetadataError("policy_inherited_limits_conflict") from error


class MetadataRecord(Definition):
    id: UUID
    revision: int = Field(ge=1)
    selected_revision: int = Field(ge=1)
    configuration: ModelConfiguration | PolicyConfiguration
    disabled: bool = False
    verification_status: Literal["unverified"] = "unverified"
    credential_status: Literal["unresolved"] = "unresolved"
    verified_capabilities: tuple[str, ...] = ()
    runtime_eligible: Literal[False] = False
    effective: Literal[False] = False
    actor_id: UUID
    trace_id: UUID
    reason: str
    created_at: datetime
    updated_at: datetime


class MetadataPage(Definition):
    items: tuple[MetadataRecord, ...]
    next_offset: int | None


class ConstraintProjection(Definition):
    policy_id: UUID
    revision: int
    parent_policy: ResourceReference | None
    limits: Limits
    reasons: tuple[str, ...]
    runtime_eligible: Literal[False] = False
    effective: Literal[False] = False


Purpose = Literal["business_analysis", "agent_default", "knowledge_embedding", "knowledge_rerank"]
PURPOSES: tuple[Purpose, ...] = (
    "business_analysis",
    "agent_default",
    "knowledge_embedding",
    "knowledge_rerank",
)
PURPOSE_TYPES: dict[Purpose, str] = {
    "business_analysis": "Chat",
    "agent_default": "Chat",
    "knowledge_embedding": "Embedding",
    "knowledge_rerank": "Reranker",
}


class PurposeDefaultItem(Definition):
    purpose: Purpose
    registry_id: UUID | None
    model_name: str | None
    type_required: str
    status: Literal["set", "unset", "unavailable"]
    revision: int = Field(ge=0)


class PurposeDefaults(Definition):
    items: tuple[PurposeDefaultItem, ...]
