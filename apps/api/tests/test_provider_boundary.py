"""A3 offline configuration admission only: no client, secret resolver, socket or model call."""

from typing import Any
from uuid import UUID

import pytest
from pydantic import ValidationError

from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.provider_boundary import (
    ProviderBoundaryError,
    ProviderOperatorConfiguration,
    RealProviderEvidence,
    require_provider_configuration,
)


def reference(number: int) -> ResourceReference:
    return ResourceReference(resource_id=UUID(int=number), version="reviewed-revision-1")


def evidence() -> RealProviderEvidence:
    return RealProviderEvidence(
        pool="agent_runtime",
        task="intent_classification",
        provider=reference(1),
        model=reference(2),
        policy=reference(3),
        destination=reference(4),
        credential_reference=reference(5),
        approval=reference(6),
        egress_classification="synthetic-contract-test-only",
    )


def configuration() -> ProviderOperatorConfiguration:
    return ProviderOperatorConfiguration(
        evidence=evidence(),
        protocol="s5-structured-json/1",
        endpoint="https://provider.invalid/structured",
        budget_reference=reference(7),
        currency="USD",
        max_cost_minor_units=1,
        max_input_bytes=100,
        max_output_bytes=200,
        timeout_seconds=2,
        allowed_context="agent-context/1",
    )


def test_missing_configuration_is_unavailable_without_an_implicit_provider() -> None:
    with pytest.raises(ProviderBoundaryError, match="provider_configuration_unavailable") as error:
        require_provider_configuration(
            None, evidence=evidence(), context_kind="agent-context/1", input_bytes=10
        )
    assert error.value.outcome_unknown is False


def test_only_exact_operator_evidence_and_bounded_context_are_admitted() -> None:
    configured = configuration()
    result = require_provider_configuration(
        configured, evidence=evidence(), context_kind="agent-context/1", input_bytes=100
    )
    assert result == configured
    assert result.evidence.evidence_kind == "real_provider"
    assert "provider.invalid" not in repr(result)
    # This is metadata admission, not a readiness assertion or an executed model receipt.
    assert not hasattr(result, "passed")


@pytest.mark.parametrize(
    "field",
    [
        "provider",
        "model",
        "policy",
        "destination",
        "credential_reference",
        "approval",
    ],
)
def test_changed_exact_reference_denies_before_any_transport(field: str) -> None:
    changed = evidence().model_copy(update={field: reference(99)})
    with pytest.raises(ProviderBoundaryError, match="provider_identity_or_policy_mismatch"):
        require_provider_configuration(
            configuration(), evidence=changed, context_kind="agent-context/1", input_bytes=1
        )


@pytest.mark.parametrize("size", [-1, 0, 101])
def test_input_limit_fails_closed(size: int) -> None:
    with pytest.raises(ProviderBoundaryError, match="provider_input_limit_exceeded"):
        require_provider_configuration(
            configuration(), evidence=evidence(), context_kind="agent-context/1", input_bytes=size
        )


@pytest.mark.parametrize("kind", ["analyst-context/1", "agent-context/2", "unbounded"])
def test_cross_pool_or_unknown_egress_is_not_admitted(kind: str) -> None:
    with pytest.raises(ProviderBoundaryError, match="provider_egress_scope_mismatch"):
        require_provider_configuration(
            configuration(), evidence=evidence(), context_kind=kind, input_bytes=1
        )


@pytest.mark.parametrize("version", ["latest", "CURRENT", "*", "release?", "v1.*"])
@pytest.mark.parametrize(
    "field",
    [
        "provider",
        "model",
        "policy",
        "destination",
        "credential_reference",
        "approval",
    ],
)
def test_moving_references_cannot_be_used_as_exact_evidence(field: str, version: str) -> None:
    raw = evidence().model_dump(mode="json")
    raw[field]["version"] = version
    with pytest.raises(ValidationError, match="exact_provider_reference_required"):
        RealProviderEvidence.model_validate(raw)


@pytest.mark.parametrize(
    "patch",
    [
        {"pool": "platform_ai"},
        {"task": "business_modeling"},
        {"environment": "PROD"},
        {"evidence_kind": "test_adapter"},
        {"egress_classification": ""},
        {"api_key": "forbidden"},
    ],
)
def test_evidence_has_closed_scope_and_no_secret_field(patch: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        RealProviderEvidence.model_validate(evidence().model_dump() | patch)


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://provider.invalid/structured",
        "https://user:password@provider.invalid/",
        "https://provider.invalid/?key=never",
        "https://provider.invalid/#fragment",
        "https:///missing-host",
        "https://provider.invalid:99999/",
        "https://provider.invalid/\n",
    ],
)
def test_destination_is_https_exact_and_cannot_smuggle_credentials(endpoint: str) -> None:
    with pytest.raises(ValidationError, match="provider_destination_invalid"):
        ProviderOperatorConfiguration.model_validate(
            configuration().model_dump()
            | {
                "endpoint": endpoint,
            }
        )


@pytest.mark.parametrize(
    "patch",
    [
        {"protocol": "unapproved"},
        {"max_cost_minor_units": 0},
        {"max_cost_minor_units": True},
        {"currency": "unknown"},
        {"max_input_bytes": 0},
        {"max_output_bytes": 1048577},
        {"timeout_seconds": 121},
        {"allowed_context": "analyst-context/1"},
        {"api_key": "forbidden"},
    ],
)
def test_incomplete_or_unbounded_operator_settings_deny(patch: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        ProviderOperatorConfiguration.model_validate(configuration().model_dump() | patch)


def test_analyst_requires_its_separate_pool_task_and_egress() -> None:
    raw = configuration().model_dump()
    raw["evidence"].update(pool="platform_ai", task="business_modeling")
    raw["allowed_context"] = "analyst-context/1"
    configured = ProviderOperatorConfiguration.model_validate(raw)
    assert (
        require_provider_configuration(
            configured,
            evidence=configured.evidence,
            context_kind="analyst-context/1",
            input_bytes=10,
        )
        == configured
    )


def test_tampered_trusted_object_is_revalidated_and_error_is_redacted() -> None:
    configured = configuration().model_copy(update={"endpoint": "https://user:secret@invalid/"})
    with pytest.raises(ProviderBoundaryError, match="provider_configuration_invalid") as error:
        require_provider_configuration(
            configured, evidence=evidence(), context_kind="agent-context/1", input_bytes=1
        )
    assert "secret" not in str(error.value)
    assert error.value.__suppress_context__ is True
    assert error.value.outcome_unknown is False
