"""The dataset analysis model port over the provider execution plumbing."""

from __future__ import annotations

from typing import Any, Protocol
from uuid import UUID

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.provider_execution.dataset_analysis import (
    RealDatasetAnalysisProvider,
    analysis_context,
)


class DatasetAnalysisPort(Protocol):
    def registry(self) -> tuple[UUID | None, str | None]: ...

    def analyze(
        self, description: dict[str, Any], actor_id: UUID, dataset_id: UUID
    ) -> dict[str, Any]: ...


class ProviderDatasetAnalysisPort:
    """`analyze` sends the minimised structure description and returns the model's proposal."""

    def __init__(self, provider: RealDatasetAnalysisProvider) -> None:
        self._provider = provider

    def registry(self) -> tuple[UUID | None, str | None]:
        return self._provider.registry()

    def analyze(
        self, description: dict[str, Any], actor_id: UUID, dataset_id: UUID
    ) -> dict[str, Any]:
        output = self._provider.complete(
            actor_id=actor_id, dataset_id=dataset_id, context=analysis_context(description)
        )
        if output.proposal is None:
            raise AgentError("dataset_analysis_proposal_missing")
        return output.proposal
