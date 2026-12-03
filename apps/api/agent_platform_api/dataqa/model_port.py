"""The 问数 model port over the provider execution plumbing."""

from __future__ import annotations

from typing import Any, Protocol
from uuid import UUID

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.provider_execution.dataqa_model import (
    RealDataQaModelProvider,
    choose_context,
    draft_context,
)

from .evaluation import Choice


class DataQaModelPort(Protocol):
    def registry(self) -> tuple[UUID | None, str | None]: ...

    def draft(self, description: dict[str, Any], actor: UUID, business: UUID) -> dict[str, Any]: ...

    def choose(
        self,
        question: str,
        tool: dict[str, Any],
        glossary: dict[str, Any],
        actor: UUID,
        business: UUID,
        run: UUID | None,
    ) -> Choice: ...


class ProviderDataQaModelPort:
    def __init__(self, provider: RealDataQaModelProvider) -> None:
        self._provider = provider

    def registry(self) -> tuple[UUID | None, str | None]:
        return self._provider.registry()

    def draft(self, description: dict[str, Any], actor: UUID, business: UUID) -> dict[str, Any]:
        output = self._provider.complete(
            kind="draft", actor_id=actor, business_id=business, run_id=None,
            context=draft_context(description),
        )  # fmt: skip
        if output.proposal is None:
            raise AgentError("dataqa_proposal_missing")
        return output.proposal

    def choose(
        self,
        question: str,
        tool: dict[str, Any],
        glossary: dict[str, Any],
        actor: UUID,
        business: UUID,
        run: UUID | None,
    ) -> Choice:
        output = self._provider.complete(
            kind="choose", actor_id=actor, business_id=business, run_id=None,
            context=choose_context(question, tool, glossary),
        )  # fmt: skip
        tool_name: Any = output.tool_name
        selection = output.arguments if tool_name == "query_data_qa" else None
        return Choice(selection, output.text)
