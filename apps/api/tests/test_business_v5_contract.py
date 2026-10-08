import json
from copy import deepcopy
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from business_fixtures import structurally_ready_blueprint
from pydantic import ValidationError

from agent_platform_api.business.domain import Blueprint, PluginRuntimeConfiguration, ResourceKind
from agent_platform_api.business.proposals import DeterministicProposalProvider, Interview, diff
from agent_platform_api.business.readiness import evaluate, references
from agent_platform_api.business.resources import (
    RegistryResource,
    ResourceResolver,
    UnavailableResourceCatalog,
)
from agent_platform_api.runtime.compiler import DeploymentNotReady, compile_workflow

_CLIENT_PARITY = json.loads(
    (Path(__file__).parent / "fixtures" / "plugin_runtime_client_parity.json").read_text()
)


@pytest.mark.parametrize("case", _CLIENT_PARITY, ids=lambda case: case["name"])
def test_plugin_client_shared_type_and_unicode_inputs(case: dict[str, Any]) -> None:
    if case["accepted"]:
        # Compare the actual JSON after model validation, including code-point boundaries.
        assert PluginRuntimeConfiguration.model_validate(case["input"]).model_dump(
            mode="json", exclude_unset=True
        ) == case["input"]
    else:
        with pytest.raises(ValidationError):
            PluginRuntimeConfiguration.model_validate(case["input"])


def bindings() -> dict[str, Any]:
    return {
        "bindings": [
            {
                "id": str(uuid4()),
                "manifest": {"resource_id": str(uuid4()), "version": "2"},
                "mechanism": "notification",
                "service_identity": {"resource_id": str(uuid4()), "version": "1"},
                "channel": {"resource_id": str(uuid4()), "version": "4"},
                "parameters": [
                    {"name": "enabled", "value": True},
                    {"name": "delay", "value": 60},
                    {"name": "message", "value": "Local intent only"},
                    {
                        "name": "destination",
                        "value": {"resource_id": str(uuid4()), "version": "7"},
                        "resource_kind": "channel",
                    },
                ],
            }
        ]
    }


def legacy(version: str = "4") -> Blueprint:
    data = structurally_ready_blueprint().model_dump(mode="json")
    data["schema_version"] = version
    if version != "1":
        data["runtime_definition"] = {"human_tasks": [], "status_mappings": []}
    return Blueprint.model_validate(data)


def proposed(config: dict[str, Any] | None = None) -> Blueprint:
    interview = Interview.model_validate(
        {
            "statement": "Human opts into exact plugin metadata",
            "operations": [{"kind": "set_plugin_runtime", "value": config or bindings()}],
        }
    )
    return DeterministicProposalProvider().propose(legacy(), interview)


@pytest.mark.parametrize("version", ["1", "2", "3", "4"])
def test_legacy_round_trip_omits_and_rejects_plugin_runtime(version: str) -> None:
    original = legacy(version).model_dump_json()
    assert "plugin_runtime" not in original
    assert Blueprint.model_validate_json(original).model_dump_json() == original
    injections: tuple[dict[str, Any] | None, ...] = (None, {"bindings": []}, bindings())
    for injected in injections:
        with pytest.raises(ValidationError, match="plugin_runtime_requires_v5"):
            Blueprint.model_validate({**legacy(version).model_dump(), "plugin_runtime": injected})


def test_explicit_proposal_diff_and_dependency_identity() -> None:
    before = legacy()
    config = bindings()
    after = DeterministicProposalProvider().propose(
        before,
        Interview.model_validate(
            {"statement": "Opt in", "operations": [{"kind": "set_plugin_runtime", "value": config}]}
        ),
    )
    assert before.schema_version == "4" and before.plugin_runtime is None
    assert after.schema_version == "5" and after.plugin_runtime is not None
    assert {item.section for item in diff(before, after)} == {"schema_version", "plugin_runtime"}
    assert (
        next(item for item in diff(before, after) if item.section == "plugin_runtime").before
        == "null"
    )
    dependencies = [item for item in references(after) if item.path.startswith("plugin_runtime/")]
    assert [(item.kind, item.version) for item in dependencies] == [
        ("plugin", "2"),
        ("service_identity", "1"),
        ("channel", "4"),
        ("channel", "7"),
    ]
    assert Blueprint.model_validate_json(after.model_dump_json()) == after


@pytest.mark.parametrize(
    "invalid",
    [
        "unknown",
        "duplicate",
        "latest",
        "leading_zero",
        "revision_bound",
        "parameter_duplicate",
        "parameter_object",
        "parameter_float",
        "parameter_null",
        "parameter_bound",
        "inline_secret",
        "missing_resource_kind",
        "scalar_resource_kind",
        "unknown_node",
        "sla_without_task",
    ],
)
def test_closed_binding_rejects_invalid_declarations(invalid: str) -> None:
    config = bindings()
    binding = config["bindings"][0]
    if invalid == "unknown":
        binding["execute"] = True
    elif invalid == "duplicate":
        config["bindings"].append(deepcopy(binding))
    elif invalid in ("latest", "leading_zero", "revision_bound"):
        binding["manifest"]["version"] = {
            "latest": "latest",
            "leading_zero": "02",
            "revision_bound": "1000000001",
        }[invalid]
    elif invalid == "parameter_duplicate":
        binding["parameters"].append(deepcopy(binding["parameters"][0]))
    elif invalid.startswith("parameter_"):
        binding["parameters"][0]["value"] = {
            "parameter_object": {"code": "never"},
            "parameter_float": 1.5,
            "parameter_null": None,
            "parameter_bound": 31536001,
        }[invalid]
    elif invalid == "inline_secret":
        binding["parameters"][0]["name"] = "api_key"
    elif invalid == "missing_resource_kind":
        binding["parameters"][-1].pop("resource_kind")
    elif invalid == "scalar_resource_kind":
        binding["parameters"][0]["resource_kind"] = "channel"
    elif invalid == "unknown_node":
        binding["node_id"] = "absent"
    else:
        binding["mechanism"] = "sla"
        binding["node_id"] = "start"
    with pytest.raises(ValidationError):
        proposed(config)


@pytest.mark.parametrize("config", [{"bindings": []}, None])
def test_v5_cannot_become_test_ready_or_compile(config: dict[str, Any] | None) -> None:
    blueprint = proposed(config)
    readiness = evaluate(blueprint, ResourceResolver(UnavailableResourceCatalog()))
    fact = next(item for item in readiness.facts if item.key == "plugin_runtime/qualification")
    assert fact.mandatory and fact.state == "MissingDependency" and not readiness.test_ready
    with pytest.raises(DeploymentNotReady):
        compile_workflow(blueprint, "blockedV5")


class AllResolvedSyntheticCatalog:
    """Successful metadata lookup cannot issue real runtime qualification."""

    def search(self, kind: ResourceKind, query: str) -> tuple[RegistryResource, ...]:
        return ()

    def get(self, kind: ResourceKind, resource_id: UUID) -> RegistryResource:
        return self.get_version(kind, resource_id, "1")

    def get_version(
        self,
        kind: ResourceKind,
        resource_id: UUID,
        version: str,
    ) -> RegistryResource:
        return RegistryResource(
            id=resource_id,
            kind=kind,
            version=version,
            name="Synthetic metadata only",
            published=True,
            validity_verified=True,
            access_verified=True,
            evidence_origin="synthetic",
        )


def test_successful_catalog_cannot_bypass_runtime_qualification() -> None:
    readiness = evaluate(proposed(), ResourceResolver(AllResolvedSyntheticCatalog()))
    dependencies = [f for f in readiness.facts if f.key.startswith("plugin_runtime/")]
    assert len(dependencies) == 5
    assert all(f.state == "Ready" for f in dependencies[:-1])
    assert dependencies[-1].key == "plugin_runtime/qualification"
    assert dependencies[-1].state == "MissingDependency" and dependencies[-1].mandatory
    assert readiness.design_ready and not readiness.test_ready
    assert readiness.evidence_origin == "synthetic"


@pytest.mark.parametrize("text", ["  Human message  ", "x" * 2000, "🙂" * 2000])
def test_exact_text_and_secret_resource_references_are_retained(text: str) -> None:
    config = bindings()
    config["bindings"][0]["parameters"] = [
        {"name": "message", "value": text},
        {
            "name": "api_key",
            "value": {"resource_id": str(uuid4()), "version": "1"},
            "resource_kind": "credential",
        },
    ]
    result = proposed(config)
    assert result.plugin_runtime is not None
    assert result.plugin_runtime.bindings[0].parameters[0].value == text
    assert result.plugin_runtime.bindings[0].parameters[1].resource_kind == ResourceKind.CREDENTIAL
    assert Blueprint.model_validate_json(result.model_dump_json()) == result
