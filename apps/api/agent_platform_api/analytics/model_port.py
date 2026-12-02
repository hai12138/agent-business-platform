"""The analytics model port over the provider execution plumbing (production composition)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.provider_execution.analytics_model import (
    RealAnalyticsModelProvider,
    choose_context,
    draft_context,
)

from .model_evaluation import ModelCallContext, ModelChoice


class ProviderAnalyticsModelPort:
    """`choose` presents the agent's own tool schema; `draft` sends only the data dictionary."""

    def __init__(self, provider: RealAnalyticsModelProvider) -> None:
        self._provider = provider

    def registry(self) -> tuple[UUID | None, str | None]:
        return self._provider.registry()

    def choose(
        self,
        question: str,
        tools: tuple[dict[str, Any], ...],
        system: str,
        context: ModelCallContext,
    ) -> ModelChoice:
        output = self._provider.complete(
            kind="choose",
            actor_id=context.actor_id,
            business_id=context.business_id,
            run_id=context.run_id,
            context=choose_context(question, tools, system),
        )
        return ModelChoice(tool_name=output.tool_name, arguments=output.arguments, text=output.text)

    def draft(self, dictionary: list[dict[str, Any]], context: ModelCallContext) -> dict[str, Any]:
        output = self._provider.complete(
            kind="draft",
            actor_id=context.actor_id,
            business_id=context.business_id,
            run_id=None,
            context=draft_context(dictionary),
        )
        if output.proposal is None:
            raise AgentError("analytics_model_proposal_missing")
        return output.proposal
