"""Connection-only confirmation under an existing operator ceiling; never a grant.

This module has no startup, network, secret or database side effects. A confirmation
cannot replace the operator's provider, destination, tariff or aggregate budget.
"""

from datetime import UTC, datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, Field, field_validator, model_validator

from agent_platform_api.business.domain import Definition, ResourceReference
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.model_credentials.domain import CredentialBinding, CredentialError
from agent_platform_api.model_governance.domain import MetadataRecord, ModelConfiguration
from agent_platform_api.provider_boundary import (
    DashScopeEmbeddingOptions,
    DeepSeekChatOptions,
    OpenAICompatibleOptions,
    dashscope_compatible_endpoint,
    dashscope_operation_endpoint,
    model_destination_location,
    openai_compatible_endpoint,
    openai_compatible_local_http,
    openai_operation_endpoint,
)

from .domain import CONNECTION_PROBE, Digest, ProviderAdmission
from .location import effective_location


class ConnectionProbePolicy(Definition):
    """Trusted operator input, independent of any future model/credential generation."""

    schema_version: Literal["connection-probe-policy/1"] = "connection-probe-policy/1"
    id: UUID
    project: Literal["local_acceptance_manual"] = "local_acceptance_manual"
    environment: Literal["TEST"] = "TEST"
    action: Literal["allow_confirmed_connection_probe"] = "allow_confirmed_connection_probe"
    provider_name: str = Field(default="DeepSeek", min_length=1, max_length=80)
    protocol: Literal["deepseek-chat/1", "dashscope-compatible/1", "openai-compatible/1"] = (
        "deepseek-chat/1"
    )
    endpoint: str = Field(min_length=1, max_length=2048)
    provider: ResourceReference
    destination: ResourceReference
    budget: ResourceReference
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    max_cost_minor_units: int = Field(strict=True, gt=0, le=1_000_000)
    total_minor_units: int = Field(strict=True, gt=0, le=1_000_000_000)
    attempt_limit: int = Field(strict=True, gt=0, le=100)
    deepseek: DeepSeekChatOptions | None = None
    openai_compatible: OpenAICompatibleOptions | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    embedding: DashScopeEmbeddingOptions | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    allowed_addresses: tuple[str, ...] = Field(min_length=1, max_length=16)
    expires_at: AwareDatetime
    approved_by: str = Field(min_length=1, max_length=200)
    approval_reference: str = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def bounded(self) -> Self:
        from ipaddress import ip_address

        if (
            self.max_cost_minor_units > self.total_minor_units
            or not self.approved_by.strip()
            or not self.approval_reference.strip()
            or len(set(self.allowed_addresses)) != len(self.allowed_addresses)
        ):
            raise ValueError("connection_probe_policy_invalid")
        for address in self.allowed_addresses:
            parsed = ip_address(address)
            location = model_destination_location("http", (address,)) or (
                model_destination_location("https", (address,))
            )
            if (
                str(parsed) != address
                or location is None
                or (location != "cloud" and self.protocol != "openai-compatible/1")
            ):
                raise ValueError("connection_probe_destination_invalid")
        for reference in (self.provider, self.destination, self.budget):
            if reference.version.lower() in ("latest", "current") or any(
                part in reference.version for part in ("*", "?")
            ):
                raise ValueError("connection_probe_exact_reference_required")
        if self.protocol == "deepseek-chat/1":
            if (
                self.deepseek is None
                or self.openai_compatible is not None
                or self.embedding is not None
                or self.endpoint != "https://api.deepseek.com/chat/completions"
            ):
                raise ValueError("connection_probe_policy_invalid")
        elif self.protocol == "dashscope-compatible/1":
            if (
                self.embedding is None
                or self.deepseek is not None
                or self.openai_compatible is not None
                or self.provider_name != "阿里百炼"
                or not dashscope_compatible_endpoint(self.endpoint)
            ):
                raise ValueError("connection_probe_policy_invalid")
        elif (
            self.openai_compatible is None
            or self.deepseek is not None
            or self.embedding is not None
            or not openai_compatible_endpoint(self.endpoint)
        ):
            raise ValueError("connection_probe_policy_invalid")
        return self

    def price_valid_until(self) -> datetime:
        options = self.deepseek or self.embedding or self.openai_compatible
        assert options is not None
        return options.price_valid_until

    def qualified_model(self) -> str:
        options = self.deepseek or self.openai_compatible
        assert options is not None
        return options.model

    def supports(self, record: MetadataRecord) -> bool:
        config = record.configuration
        if not isinstance(config, ModelConfiguration):
            return False
        common = (
            not record.disabled
            and config.environment == "TEST"
            and config.provider == self.provider_name
            and bool(config.model_id.strip())
        )
        if not common:
            return False
        if self.protocol == "dashscope-compatible/1":
            return (
                config.location == "cloud"
                and config.type in ("Chat", "Embedding", "Vision", "Reranker")
                and dashscope_compatible_endpoint(config.endpoint)
            )
        if self.protocol == "openai-compatible/1":
            options = self.openai_compatible
            if options is None or not openai_compatible_endpoint(config.endpoint):
                return False
            return (
                (
                    config.type == options.model_type
                    or (config.type == "Vision" and options.model_type == "Chat")
                )
                and config.model_id == options.model
                and config.endpoint == self.endpoint
                and options.allow_plaintext_public_http == config.allow_plaintext_public_http
                and (
                    not openai_compatible_local_http(config.endpoint)
                    or effective_location(config.endpoint, config.location) == "local"
                    or config.allow_plaintext_public_http
                )
            )
        assert self.deepseek is not None
        return (
            config.location == "cloud"
            and config.type == "Chat"
            and config.endpoint == self.endpoint
            and config.model_id == self.deepseek.model
        )


class ConfirmConnectionProbe(Definition):
    expected_revision: int = Field(strict=True, ge=1)
    credential_generation: UUID
    idempotency_key: UUID
    offer_hash: Digest
    confirmed: Literal[True]

    @field_validator("confirmed", mode="before")
    @classmethod
    def explicit_boolean(cls, value: object) -> bool:
        if value is not True:
            raise ValueError("explicit_confirmation_required")
        return True


class ConnectionProbeOffer(Definition):
    registry_id: UUID
    registry_revision: int
    credential_generation: UUID
    policy_id: UUID
    policy_revision: int
    operator_policy_hash: Digest
    protocol: Literal["deepseek-chat/1", "dashscope-compatible/1", "openai-compatible/1"] = (
        "deepseek-chat/1"
    )
    endpoint: str = Field(min_length=1, max_length=2048)
    model_id: str = Field(min_length=1, max_length=200)
    currency: str
    max_cost_minor_units: int
    attempts: Literal[1] = 1
    expires_at: AwareDatetime
    probe: Literal["Synthetic connection check"] = "Synthetic connection check"


class ConnectionProbeQuote(Definition):
    offer: ConnectionProbeOffer
    offer_hash: Digest


def make_offer(
    policy: ConnectionProbePolicy,
    record: MetadataRecord,
    binding: CredentialBinding,
    model_policy: MetadataRecord,
) -> ConnectionProbeOffer:
    now = datetime.now(UTC)
    config = record.configuration
    if (
        not isinstance(config, ModelConfiguration)
        or not policy.supports(record)
        or record.id != binding.registry_id
        or record.revision != binding.registry_revision
        or binding.revoked
        or min(
            policy.expires_at,
            policy.price_valid_until(),
            binding.expires_at or policy.expires_at,
        )
        <= now
    ):
        raise CredentialError("connection_test_unconfigured")
    return ConnectionProbeOffer(
        registry_id=record.id,
        registry_revision=record.revision,
        credential_generation=binding.generation,
        policy_id=model_policy.id,
        policy_revision=model_policy.revision,
        operator_policy_hash=snapshot_hash(policy.model_dump(mode="json")),
        protocol=policy.protocol,
        endpoint=(
            dashscope_operation_endpoint(config.endpoint, config.type)
            if policy.protocol == "dashscope-compatible/1"
            else (
                openai_operation_endpoint(policy.endpoint, policy.openai_compatible.model_type)
                if policy.openai_compatible is not None
                else policy.endpoint
            )
        ),
        model_id=(
            config.model_id
            if policy.protocol == "dashscope-compatible/1"
            else policy.qualified_model()
        ),
        currency=policy.currency,
        max_cost_minor_units=policy.max_cost_minor_units,
        expires_at=min(
            policy.expires_at,
            policy.price_valid_until(),
            binding.expires_at or policy.expires_at,
        ),
    )


def confirmed_admission(
    policy: ConnectionProbePolicy,
    offer: ConnectionProbeOffer,
    command: ConfirmConnectionProbe,
    *,
    identity: UUID,
    owner: UUID,
    trace: UUID,
) -> ProviderAdmission:
    """Build only after current authority/egress checks are complete.

    A caller must persist this and its exact test/receipt atomically, and may dispatch
    only the new test after commit. Construction itself is never execution approval.
    """
    from agent_platform_api.provider_boundary import (
        ProviderOperatorConfiguration,
        RealProviderEvidence,
    )

    if (
        command.offer_hash != snapshot_hash(offer.model_dump(mode="json"))
        or command.expected_revision != offer.registry_revision
        or command.credential_generation != offer.credential_generation
        or offer.operator_policy_hash != snapshot_hash(policy.model_dump(mode="json"))
        or offer.expires_at <= datetime.now(UTC)
    ):
        raise CredentialError("connection_test_conflict")
    ref = ResourceReference
    return ProviderAdmission(
        id=identity,
        owner_id=owner,
        registry_id=offer.registry_id,
        registry_revision=offer.registry_revision,
        credential_generation=offer.credential_generation,
        policy_id=offer.policy_id,
        policy_revision=offer.policy_revision,
        provider_name=policy.provider_name,
        model_name=offer.model_id,
        allowed_addresses=policy.allowed_addresses,
        total_minor_units=offer.max_cost_minor_units,
        attempt_limit=1,
        created_at=datetime.now(UTC),
        expires_at=offer.expires_at,
        trace_id=trace,
        probe_policy_hash=offer.operator_policy_hash,
        probe_budget_parent_version=policy.budget.version,
        configuration=ProviderOperatorConfiguration(
            evidence=RealProviderEvidence(
                pool="platform_ai",
                task="business_modeling",
                provider=policy.provider,
                model=ref(resource_id=offer.registry_id, version=str(offer.registry_revision)),
                policy=ref(resource_id=offer.policy_id, version=str(offer.policy_revision)),
                destination=policy.destination,
                credential_reference=ref(resource_id=offer.credential_generation, version="1"),
                approval=ref(resource_id=identity, version="1"),
                egress_classification="Public",
            ),
            protocol=policy.protocol,
            deepseek=policy.deepseek,
            openai_compatible=policy.openai_compatible,
            embedding=policy.embedding,
            endpoint=policy.endpoint,
            allowed_context=(
                "embedding-probe/1"
                if policy.protocol == "dashscope-compatible/1"
                or (
                    policy.protocol == "openai-compatible/1"
                    and policy.openai_compatible is not None
                    and policy.openai_compatible.model_type != "Chat"
                )
                else "analyst-context/1"
            ),
            # A durable per-click allocation, with the parent's budget ID retained for
            # aggregate ceilings. The operator parent version is stored above.
            budget_reference=ref(resource_id=policy.budget.resource_id, version=str(identity)),
            currency=policy.currency,
            max_cost_minor_units=policy.max_cost_minor_units,
            max_input_bytes=4096,
            max_output_bytes=8192,
            timeout_seconds=30,
        ),
    )


assert CONNECTION_PROBE["question"] == "Synthetic connection check"
