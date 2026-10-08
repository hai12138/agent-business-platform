from uuid import uuid4

import pytest
from pydantic import ValidationError

from agent_platform_api.plugins.domain import ManifestConfiguration, PluginError, digest


def configuration() -> ManifestConfiguration:
    return ManifestConfiguration.model_validate(
        {
            "name": "Generic reminder",
            "mechanism": "sla",
            "environment": "TEST",
            "timer_semantics": "elapsed",
            "parameters": [
                {"name": "delay", "kind": "integer", "minimum": 1, "maximum": 3600},
                {"name": "enabled", "kind": "boolean"},
                {"name": "label", "kind": "text", "required": False, "max_length": 20},
                {"name": "target", "kind": "resource_reference", "required": False},
            ],
        }
    )


@pytest.mark.parametrize(
    "change",
    [
        {"script": "synthetic-forbidden"},
        {"interrupting": True},
        {"interrupting": 1},
        {"environment": "PROD"},
        {"timer_semantics": "cron"},
        {"pause_policy": "freeze_remaining"},
        {"parameters": [{"name": "delay", "kind": "integer"}]},
        {"parameters": [{"name": "text", "kind": "text"}]},
        {"parameters": [{"name": "object", "kind": "object"}]},
        {"parameters": [{"name": "number", "kind": "integer", "minimum": True, "maximum": 10}]},
    ],
)
def test_closed_finite_schema(change: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ManifestConfiguration.model_validate({**configuration().model_dump(mode="json"), **change})


@pytest.mark.parametrize(
    "values",
    [
        {"delay": True, "enabled": True},
        {"delay": 0, "enabled": True},
        {"delay": 3601, "enabled": True},
        {"delay": 1, "enabled": "true"},
        {"delay": 1},
        {"delay": 1, "enabled": True, "unknown": 1},
        {"delay": 1, "enabled": True, "label": "x" * 21},
        {"delay": 1, "enabled": True, "target": {"resource_id": "bad", "version": "1"}},
    ],
)
def test_parameter_bounds_do_not_coerce(values: dict[str, object]) -> None:
    with pytest.raises(PluginError):
        configuration().validate_parameters(values)


@pytest.mark.parametrize("version", ["latest", "CURRENT", "default", "*"])
def test_dependency_identity_is_never_mutable(version: str) -> None:
    with pytest.raises(ValidationError):
        ManifestConfiguration.model_validate(
            {
                **configuration().model_dump(mode="json"),
                "dependencies": [
                    {
                        "kind": "calendar",
                        "reference": {
                            "resource_id": str(uuid4()),
                            "version": version,
                        },
                    }
                ],
            }
        )


def test_finite_values_and_canonical_hash_roundtrip() -> None:
    config = configuration()
    config.validate_parameters({"delay": 10, "enabled": True, "label": "Reminder"})
    assert digest(config) == digest(
        ManifestConfiguration.model_validate_json(config.model_dump_json())
    )


def test_resource_parameter_requires_exact_identity() -> None:
    values = {
        "delay": 1,
        "enabled": True,
        "target": {
            "resource_id": str(uuid4()),
            "version": "latest",
        },
    }
    with pytest.raises(PluginError):
        configuration().validate_parameters(values)
