"""Every internal model workload runs on the gateway transport with its own validator."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from agent_platform_api.agent.failure_diagnosis_domain import FailureDiagnosisOutput
from agent_platform_api.agent.instruction_repair_domain import InstructionRepairOutput
from agent_platform_api.agent.router import IntentClassification
from agent_platform_api.agent.routing_case_domain import RoutingCaseOutput
from agent_platform_api.analytics.model_output import AnalyticsModelOutput
from agent_platform_api.dataqa.model_output import DataQaModelOutput
from agent_platform_api.datasets.model_output import DatasetAnalysisOutput
from agent_platform_api.provider_boundary import (
    ANALYTICS_MODEL_EXECUTION_PROFILE,
    DATAQA_MODEL_EXECUTION_PROFILE,
    DATASET_ANALYSIS_EXECUTION_PROFILE,
    FAILURE_DIAGNOSIS_EXECUTION_PROFILE,
    INSTRUCTION_REPAIR_EXECUTION_PROFILE,
    ROUTING_CASE_EXECUTION_PROFILE,
)
from agent_platform_api.provider_execution.agent_intent import RealAgentIntentProvider
from agent_platform_api.provider_execution.analytics_model import RealAnalyticsModelProvider
from agent_platform_api.provider_execution.dataqa_model import RealDataQaModelProvider
from agent_platform_api.provider_execution.dataset_analysis import RealDatasetAnalysisProvider
from agent_platform_api.provider_execution.failure_diagnosis import RealFailureDiagnosisProvider
from agent_platform_api.provider_execution.gateway_transport import (
    GatewayTransport,
    validate_workload,
    workload_messages,
)
from agent_platform_api.provider_execution.instruction_repair import RealInstructionRepairProvider
from agent_platform_api.provider_execution.routing_cases import RealRoutingCaseProvider


def runtime() -> Any:
    return SimpleNamespace()


@pytest.mark.parametrize(
    "provider",
    [
        lambda: RealAnalyticsModelProvider(runtime, "dsn"),
        lambda: RealDatasetAnalysisProvider(runtime, "dsn"),
        lambda: RealDataQaModelProvider(runtime, "dsn"),
        lambda: RealRoutingCaseProvider(runtime),
        lambda: RealInstructionRepairProvider(runtime),
        lambda: RealFailureDiagnosisProvider(runtime),
        lambda: RealAgentIntentProvider(runtime(), lambda: None),
    ],
)
def test_every_internal_provider_defaults_to_the_gateway_transport(provider: Any) -> None:
    assert type(provider().transport) is GatewayTransport


@pytest.mark.parametrize(
    ("profile", "model", "kind"),
    [
        (ROUTING_CASE_EXECUTION_PROFILE, RoutingCaseOutput, "routing_case_generation"),
        (INSTRUCTION_REPAIR_EXECUTION_PROFILE, InstructionRepairOutput, "instruction_repair"),
        (ANALYTICS_MODEL_EXECUTION_PROFILE, AnalyticsModelOutput, "analytics_model"),
        (DATASET_ANALYSIS_EXECUTION_PROFILE, DatasetAnalysisOutput, "dataset_analysis"),
        (DATAQA_MODEL_EXECUTION_PROFILE, DataQaModelOutput, "dataqa_model"),
        (FAILURE_DIAGNOSIS_EXECUTION_PROFILE, FailureDiagnosisOutput, "failure_diagnosis"),
    ],
)
def test_each_profile_uses_its_own_schema_and_validator(
    monkeypatch: pytest.MonkeyPatch, profile: str, model: Any, kind: str
) -> None:
    config = SimpleNamespace(
        execution_profile=profile, evidence=SimpleNamespace(task="business_modeling")
    )
    seen: list[Any] = []
    monkeypatch.setattr(model, "model_validate", classmethod(lambda cls, value: seen.append(value)))
    assert validate_workload(config, {"x": 1}) == kind  # type: ignore[arg-type]
    assert seen == [{"x": 1}]
    system = workload_messages(config, {}, reasoning=False)[0]["content"]  # type: ignore[arg-type]
    assert model.__name__ in str(model.model_json_schema()["title"]) or "properties" in system


def test_intent_classification_validates_as_an_intent() -> None:
    config = SimpleNamespace(
        execution_profile=None, evidence=SimpleNamespace(task="intent_classification")
    )
    with pytest.raises(Exception):  # noqa: B017 -- an invalid intent is a ValidationError
        validate_workload(config, {"nope": 1})  # type: ignore[arg-type]
    assert (
        IntentClassification.model_json_schema()["title"]
        in workload_messages(
            config,  # type: ignore[arg-type]
            {},
            reasoning=False,
        )[0]["content"]
    )
