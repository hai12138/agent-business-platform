"""Current owner-visible S3 projections, never the private layered model context."""

from pydantic import Field

from agent_platform_api.business.domain import Definition
from agent_platform_api.runtime.query_models import (
    InstanceDetail,
    InstancePage,
    StartInteraction,
    TaskInteraction,
)

from .context import CapabilityContext
from .routing_domain import AssistantResponse


class ConversationInteractionChoice(Definition):
    capability: CapabilityContext
    projections: tuple[InstancePage | InstanceDetail | TaskInteraction | StartInteraction, ...] = (
        Field(max_length=100)
    )


class ConversationInteraction(Definition):
    response: AssistantResponse
    choices: tuple[ConversationInteractionChoice, ...] = Field(max_length=100)
