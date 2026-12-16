"""Non-secret readiness and draft derivation. Never exposes a Key or dispatches work."""

from datetime import UTC, datetime
from typing import Literal, Protocol
from uuid import UUID, uuid4

from pydantic import AwareDatetime, Field, model_validator

from agent_platform_api.authorization.application import Operation
from agent_platform_api.authorization.domain import Subject
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import Definition
from agent_platform_api.capability.egress import EgressPolicy, EgressService, TestEgressRequest
from agent_platform_api.model_credentials.domain import CredentialError
from agent_platform_api.model_credentials.service import ModelCredentialService
from agent_platform_api.model_governance.domain import (
    MetadataRecord,
    ModelConfiguration,
    PolicyConfiguration,
)
from agent_platform_api.provider_boundary import (
    dashscope_compatible_endpoint,
    openai_compatible_endpoint,
    openai_compatible_local_http,
)

from . import approval_issue
from .location import effective_location, endpoint_problem
from .manual_probe import ManualConnectionProbe


class MetadataRead(Protocol):
    def ids(
        self, kind: Literal["registry", "policy"], limit: int, offset: int
    ) -> tuple[UUID, ...]: ...
    def get(
        self, kind: Literal["registry", "policy"], identity: UUID, revision: int | None = None
    ) -> MetadataRecord: ...


class EgressRead(Protocol):
    def policies(self) -> tuple[EgressPolicy, ...]: ...


class ReadinessCheck(Definition):
    key: Literal["model", "credential", "permission", "runtime", "profile", "binding", "egress"]
    status: Literal["ready", "blocked", "unknown"]
    code: str


class ProbeReadiness(Definition):
    schema_version: Literal["model-probe-readiness/1"] = "model-probe-readiness/1"
    registry_id: UUID
    registry_revision: int
    credential_status: str
    credential_expires_at: AwareDatetime | None
    ready: bool
    checks: tuple[ReadinessCheck, ...]


class ProbeSetupInput(Definition):
    expected_revision: int = Field(strict=True, ge=1)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    per_call_minor_units: int = Field(strict=True, gt=0, le=1_000_000)
    total_minor_units: int = Field(strict=True, gt=0, le=1_000_000_000)
    attempt_limit: int = Field(strict=True, gt=0, le=100)
    expires_at: AwareDatetime

    @model_validator(mode="after")
    def bounded(self) -> "ProbeSetupInput":
        if self.per_call_minor_units > self.total_minor_units or self.expires_at <= datetime.now(
            UTC
        ):
            raise ValueError("invalid_probe_preview_bounds")
        return self


class ProbeSetupPreview(Definition):
    schema_version: Literal["model-probe-setup-preview/1"] = "model-probe-setup-preview/1"
    status: Literal["draft_not_applied"] = "draft_not_applied"
    registry_id: UUID
    registry_revision: int
    credential_generation: UUID | None
    endpoint: str = Field(min_length=1, max_length=2048)
    protocol: Literal["deepseek-chat/1", "dashscope-compatible/1", "openai-compatible/1"] = (
        "deepseek-chat/1"
    )
    model_id: str = Field(min_length=1, max_length=200)
    proposed: ProbeSetupInput
    required_operator_inputs: tuple[str, ...] = (
        "qualified_model_and_current_tariff",
        "tariff_currency_and_valid_until",
        "provider_destination_budget_versions",
        "public_ip_pins_and_public_probe_egress",
        "operator_approval_reference",
        "explicit_probe_runtime_loading",
    )
    writes_model_policy: Literal[False] = False
    grants_egress: Literal[False] = False
    dispatches: Literal[False] = False


def approval_protocol(
    config: ModelConfiguration,
) -> Literal["deepseek-chat/1", "dashscope-compatible/1", "openai-compatible/1"] | None:
    """Server-side protocol derivation shared by readiness preview and usage approvals."""
    if config.provider == "阿里百炼" and dashscope_compatible_endpoint(config.endpoint):
        if config.location == "cloud" and config.type in (
            "Chat",
            "Vision",
            "Embedding",
            "Reranker",
        ):
            # Every Bailian type goes through the one generic path; the gateway maps the provider.
            return "openai-compatible/1"
        return None
    if (
        config.provider == "DeepSeek"
        and config.endpoint == "https://api.deepseek.com/chat/completions"
    ):
        if config.location == "cloud" and config.type == "Chat":
            return "deepseek-chat/1"
        return None
    if openai_compatible_endpoint(config.endpoint):
        # https: public or private address; plain http: private only.
        # The location is derived from where the address resolves, not read from the stored field.
        if config.type in ("Chat", "Vision", "Embedding", "Reranker") and (
            not openai_compatible_local_http(config.endpoint)
            or effective_location(config.endpoint, config.location) == "local"
            or config.allow_plaintext_public_http
        ):
            return "openai-compatible/1"
    return None


def unsupported_code(record: MetadataRecord) -> str:
    """Why a model has no test adapter: an address problem is named, a combination is generic."""
    c = record.configuration
    if isinstance(c, ModelConfiguration) and openai_compatible_endpoint(c.endpoint):
        problem = endpoint_problem(c.endpoint, c.allow_plaintext_public_http)
        if problem is not None:
            return problem.code
    return "provider_profile_unsupported"


def supported(record: MetadataRecord) -> bool:
    c = record.configuration
    if not (
        isinstance(c, ModelConfiguration)
        and not record.disabled
        and c.environment == "TEST"
        and bool(c.model_id.strip())
    ):
        return False
    return approval_protocol(c) is not None


class ProbeDiagnostics:
    def __init__(
        self,
        credentials: ModelCredentialService,
        metadata: MetadataRead,
        egress: EgressRead,
        probe: ManualConnectionProbe | None,
    ) -> None:
        self.credentials, self.metadata, self.egress, self.probe = (
            credentials,
            metadata,
            egress,
            probe,
        )

    def read(self, identity: UUID, actor: Subject) -> ProbeReadiness:
        with self.credentials.repository.transaction():
            state = self.credentials.state(identity, actor, uuid4())
            record, binding = self.credentials._current(identity)
            checks: list[ReadinessCheck] = []

            def add(
                key: Literal[
                    "model",
                    "credential",
                    "permission",
                    "runtime",
                    "profile",
                    "binding",
                    "egress",
                ],
                status: Literal["ready", "blocked", "unknown"],
                code: str,
            ) -> None:
                checks.append(ReadinessCheck(key=key, status=status, code=code))

            add(
                "model",
                "ready" if supported(record) else "blocked",
                "ready"
                if supported(record)
                else "model_disabled"
                if record.disabled
                else unsupported_code(record),
            )
            add(
                "credential",
                "ready" if state.status == "available" else "blocked",
                "ready" if state.status == "available" else "credential_" + state.status,
            )
            if binding is None:
                add("permission", "unknown", "permission_requires_credential")
            else:
                try:
                    self.credentials._require(
                        actor, identity, binding.owner_id, uuid4(), operation="test"
                    )
                    add("permission", "ready", "ready")
                except (AccessDeniedError, CredentialError):
                    add("permission", "blocked", "connection_test_denied")
            probe = self.probe
            add(
                "runtime",
                "ready" if probe and not probe.closed else "blocked",
                "ready" if probe and not probe.closed else "probe_runtime_not_loaded",
            )
            policy = probe.policy(identity) if probe and not probe.closed else None
            if policy and (
                policy.expires_at <= datetime.now(UTC)
                or policy.price_valid_until() <= datetime.now(UTC)
            ):
                policy = None
            from .configured_model import ConfiguredModelRuntime, connection_policy_for

            if policy is not None:
                policy = connection_policy_for(policy, record)
            profile_ready = policy is not None and policy.supports(record)
            add(
                "profile",
                "ready" if profile_ready else "blocked",
                "ready"
                if profile_ready
                else "probe_profile_target_mismatch"
                if policy
                else approval_issue.read(identity) or "probe_profile_missing_or_expired",
            )
            if isinstance(probe, ConfiguredModelRuntime):
                # Exact private binding is created on confirmation, never via shared policy edits.
                add("binding", "ready", "binding_created_on_confirmation")
            else:
                identities = self.metadata.ids("policy", 101, 0)
                matches = []
                for item in identities[:100]:
                    candidate = self.metadata.get("policy", item)
                    c = candidate.configuration
                    if (
                        isinstance(c, PolicyConfiguration)
                        and c.scope == "platform"
                        and c.pool == "platform_ai"
                        and (ref := c.bindings.get("business_modeling"))
                        and ref.resource_id == identity
                        and ref.version == str(record.revision)
                    ):
                        matches.append(candidate)
                if len(identities) > 100 or len(matches) > 1:
                    add("binding", "blocked", "model_policy_ambiguous")
                elif not matches:
                    add("binding", "blocked", "model_policy_binding_missing")
                else:
                    c = matches[0].configuration
                    valid = (
                        isinstance(c, PolicyConfiguration)
                        and not matches[0].disabled
                        and c.environment == "TEST"
                        and c.data_location == "cloud"
                        and all(value is None for value in c.limits.model_dump().values())
                    )
                    add(
                        "binding",
                        "ready" if valid else "blocked",
                        "ready" if valid else "provider_policy_unqualified",
                    )
                    if probe is not None:
                        try:
                            probe.access.require(Operation("read", "model_policy", matches[0].id))
                        except AccessDeniedError:
                            checks[2] = ReadinessCheck(
                                key="permission", status="blocked", code="connection_test_denied"
                            )
            egress = self.egress.policies()
            if not any(
                p.scope == "platform" and p.environment == "TEST" and p.effect == "allow"
                for p in egress
            ):
                add("egress", "blocked", "missing_mandatory_policy")
            elif policy is None:
                add("egress", "unknown", "destination_requires_probe_profile")
            else:
                decision = EgressService().decide_test(
                    TestEgressRequest(
                        destination_id=policy.destination.resource_id, classifications=("Public",)
                    ),
                    egress,
                )
                add("egress", "ready" if decision.allowed else "blocked", decision.code)
            return ProbeReadiness(
                registry_id=identity,
                registry_revision=record.revision,
                credential_status=state.status,
                credential_expires_at=state.expires_at,
                ready=all(c.status == "ready" for c in checks),
                checks=tuple(checks),
            )

    def preview(
        self, identity: UUID, command: ProbeSetupInput, actor: Subject
    ) -> ProbeSetupPreview:
        with self.credentials.repository.transaction():
            self.credentials.state(identity, actor, uuid4())
            record, binding = self.credentials._current(identity)
            if record.revision != command.expected_revision:
                raise CredentialError("credential_revision_conflict")
            if not supported(record):
                raise CredentialError("connection_test_unconfigured")
            assert isinstance(record.configuration, ModelConfiguration)
            # No authorization, snapshot, policy, reservation, DNS or transport is created.
            config = record.configuration
            bailian = config.provider == "阿里百炼"
            deepseek = (
                config.provider == "DeepSeek"
                and config.endpoint == "https://api.deepseek.com/chat/completions"
            )
            protocol: Literal[
                "deepseek-chat/1", "dashscope-compatible/1", "openai-compatible/1"
            ] = (
                "dashscope-compatible/1"
                if bailian
                else "deepseek-chat/1"
                if deepseek
                else "openai-compatible/1"
            )
            return ProbeSetupPreview(
                registry_id=identity,
                registry_revision=record.revision,
                credential_generation=binding.generation if binding else None,
                endpoint=config.endpoint,
                protocol=protocol,
                model_id=record.configuration.model_id,
                proposed=command,
            )
