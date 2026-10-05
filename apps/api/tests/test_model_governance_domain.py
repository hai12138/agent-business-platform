from hashlib import sha256
from uuid import uuid4

import pytest
from pydantic import ValidationError

from agent_platform_api.model_governance.domain import (
    Limits,
    MetadataError,
    ModelConfiguration,
    PolicyConfiguration,
    tightening,
)


def model() -> ModelConfiguration:
    return ModelConfiguration(
        name="Unverified",
        provider="metadata",
        model_id="example",
        endpoint="https://model.example.test/v1",
        type="Chat",
        location="cloud",
        environment="TEST",
    )


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://x:y@model.example.test",
        "https://x/?secret=x",
        "https://x/#x",
        "file:///test",
        "http://cloud.example.test",
        "https://x/?",
        "https://x/#",
        "https://x/ a",
    ],
)
def test_endpoint_metadata_rejects_secret_bearing_or_unsafe_shapes(endpoint: str) -> None:
    with pytest.raises(ValidationError):
        ModelConfiguration.model_validate({**model().model_dump(), "endpoint": endpoint})


@pytest.mark.parametrize(
    "change",
    [
        {"concurrency": True},
        {"daily_tokens": 0},
        {"max_output_tokens": 101, "context_tokens": 100},
        {"daily_money": {"amount": "-1", "currency": "CNY"}},
        {"daily_money": {"amount": "1", "currency": ""}},
        {"priority": "high"},
    ],
)
def test_limits_are_closed_and_unit_qualified(change: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        Limits.model_validate(change)


def policy() -> PolicyConfiguration:
    return PolicyConfiguration(
        name="Runtime pool",
        scope="platform",
        pool="agent_runtime",
        environment="TEST",
        data_location="cloud",
        cloud_fallback=False,
        limits=Limits(concurrency=2, timeout_seconds=30, daily_tokens=1000),
    )


@pytest.mark.parametrize(
    "change", [{"concurrency": 3}, {"timeout_seconds": 31}, {"daily_tokens": 1001}]
)
def test_child_cannot_loosen_parent(change: dict[str, object]) -> None:
    child = policy().model_copy(update={"limits": Limits.model_validate(change)})
    with pytest.raises(MetadataError):
        tightening(child, policy())


def test_money_currency_mismatch_and_exact_reference_validation() -> None:
    parent = policy().model_copy(
        update={
            "limits": Limits.model_validate({"daily_money": {"amount": "1.25", "currency": "CNY"}})
        }
    )
    child = policy().model_copy(
        update={
            "limits": Limits.model_validate({"daily_money": {"amount": "1.00", "currency": "USD"}})
        }
    )
    with pytest.raises(MetadataError, match="money"):
        tightening(child, parent)
    for version in ("latest", "current", "0", "01", "*", "1.0"):
        with pytest.raises(ValidationError):
            PolicyConfiguration.model_validate(
                {
                    **policy().model_dump(),
                    "bindings": {"fast": {"resource_id": str(uuid4()), "version": version}},
                }
            )


@pytest.mark.parametrize(
    ("parent_limits", "child_limits"),
    [
        ({"context_tokens": 100}, {"max_output_tokens": 101}),
        ({"context_tokens": 200, "max_output_tokens": 150}, {"context_tokens": 100}),
    ],
)
def test_inherited_context_and_output_must_remain_consistent(
    parent_limits: dict[str, int], child_limits: dict[str, int]
) -> None:
    parent = policy().model_copy(update={"limits": Limits.model_validate(parent_limits)})
    child = policy().model_copy(update={"limits": Limits.model_validate(child_limits)})
    with pytest.raises(MetadataError, match="inherited_limits"):
        tightening(child, parent)


@pytest.mark.parametrize("dimensions", [0, -1, 65537, True, 1.5, "1024"])
def test_embedding_dimensions_are_strict_bounded_integers(dimensions: object) -> None:
    with pytest.raises(ValidationError):
        ModelConfiguration.model_validate(
            {**model().model_dump(), "type": "Embedding", "embedding_dimensions": dimensions}
        )


def test_legacy_configuration_serialization_and_digest_remain_exact() -> None:
    legacy = (
        '{"name":"Unverified","provider":"metadata","model_id":"example",'
        '"endpoint":"https://model.example.test/v1","type":"Chat","location":"cloud",'
        '"environment":"TEST","credential_reference":null}'
    )
    for raw in (legacy, legacy[:-1] + ',"embedding_dimensions":null}'):
        restored = ModelConfiguration.model_validate_json(raw)
        assert restored.model_dump_json() == legacy
        assert (
            sha256(restored.model_dump_json().encode()).digest() == sha256(legacy.encode()).digest()
        )
        assert "embedding_dimensions" not in restored.model_dump(mode="json")
    for dimension in (1, 1024, 65536):
        embedded = ModelConfiguration.model_validate(
            {**model().model_dump(), "type": "Embedding", "embedding_dimensions": dimension}
        )
        assert ModelConfiguration.model_validate_json(embedded.model_dump_json()) == embedded
        assert embedded.model_dump()["embedding_dimensions"] == dimension
    with pytest.raises(ValidationError, match="require_embedding_type"):
        ModelConfiguration.model_validate({**model().model_dump(), "embedding_dimensions": 1024})
