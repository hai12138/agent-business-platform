"""Which agent versions may be opened to visitors: only public knowledge, instructions and FAQ."""

from __future__ import annotations

from uuid import UUID

from agent_platform_api.agent.domain import AgentConfiguration

VISITOR_BASE_CAPABILITIES = frozenset({"current_time", "knowledge_search"})
PUBLIC_UNAVAILABLE = "当前不可用"


def ineligible_reason(
    configuration: AgentConfiguration, public_assets: frozenset[UUID]
) -> str | None:
    """A Chinese reason when the version may not be public; None when it may."""
    if configuration.publication_ids:
        return "对外开放的智能体不能装配业务能力（发起、办理、查询进度）。"
    if configuration.data_qa_models:
        return "对外开放的智能体不能装配问数模型。"
    capabilities = configuration.base_capabilities
    if capabilities is None or not set(capabilities) <= VISITOR_BASE_CAPABILITIES:
        return (
            "对外开放的智能体的基础能力只能是“当前时间”和“知识检索”，不能含附件、流程分析、浏览器。"
        )
    private = [r for r in configuration.extra_knowledge if r.resource_id not in public_assets]
    if private:
        return "对外开放的智能体只能装配标记为“公开”的知识库。"
    return None
