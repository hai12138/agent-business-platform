"""Ephemeral, typed context data; no prompt, permission decision, confirmation or execution.

Only a trusted application calls ContextBuilder after current eligibility and projection checks.
The structure records provenance, not proof of authorization. Text never becomes authority.
"""

from typing import Literal
from uuid import UUID

from pydantic import ConfigDict, Field, JsonValue

from agent_platform_api.business.domain import Definition, ResourceReference
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.runtime.query_models import (
    InstanceDetail,
    InstancePage,
    StartInteraction,
    TaskInteraction,
)

from .domain import AgentVersion, AssembledCapability, DataSpaceGrant
from .errors import AgentError
from .model_selection import agent_policy_reference

# At most this many candidate targets per tool reach the model and the router; in-progress ones
# come first, then the newest update.
MAX_TARGETS = 30
IN_PROGRESS_STATES = ("starting", "running", "intervention_required")


class _ContextData(Definition):
    model_config = ConfigDict(str_strip_whitespace=False)


class CapabilityContext(_ContextData):
    """Application-prefiltered published context; this object is not an authorization token."""

    reference: AssembledCapability
    name: str = Field(min_length=1, max_length=160)
    kind: Literal["Query", "Action"]
    description: str = Field(max_length=8000)
    enterprise_parameters: dict[str, JsonValue] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


class RuntimeContext(_ContextData):
    """Current authorized S3 projection, not copied task storage or executable field content."""

    publication_id: UUID
    projection: InstancePage | InstanceDetail | TaskInteraction | StartInteraction


class ConversationContent(_ContextData):
    message_id: UUID
    role: Literal["user", "assistant"]
    text: str = Field(max_length=16000)


class ExternalContent(_ContextData):
    kind: Literal["file", "knowledge", "external"]
    reference: ResourceReference
    text: str = Field(max_length=16000)


class _Layer(_ContextData):
    # Even higher-priority language context cannot issue grants, accept facts or confirm actions.
    business_authority: Literal["none"] = "none"


class PlatformPolicyLayer(_Layer):
    kind: Literal["platform_policy"] = "platform_policy"
    precedence: Literal[1] = 1
    provenance: Literal["platform_runtime_policy"] = "platform_runtime_policy"
    trust: Literal["server_policy"] = "server_policy"
    policy_version: Literal["platform-runtime-policy/1"] = "platform-runtime-policy/1"
    authorization: Literal["server_only"] = "server_only"
    business_facts: Literal["platform_runtime_only"] = "platform_runtime_only"
    state_transitions: Literal["platform_commands_only"] = "platform_commands_only"
    confirmation: Literal["stored_explicit_human_only"] = "stored_explicit_human_only"
    instruction_override: Literal["forbidden"] = "forbidden"


class AgentInstructionLayer(_Layer):
    kind: Literal["agent_instruction"] = "agent_instruction"
    precedence: Literal[2] = 2
    provenance: Literal["immutable_agent_version"] = "immutable_agent_version"
    trust: Literal["versioned_instruction"] = "versioned_instruction"
    agent_id: UUID
    agent_version_id: UUID
    agent_revision: int = Field(ge=1)
    agent_hash: str = Field(pattern="^[a-f0-9]{64}$")
    instruction: str = Field(max_length=16000)
    model_policy: ResourceReference | None
    extra_knowledge: tuple[ResourceReference, ...]
    base_capabilities: tuple[str, ...] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    data_qa_models: tuple[UUID, ...] = Field(default=(), exclude_if=lambda value: not value)
    data_spaces: tuple[DataSpaceGrant, ...] = Field(default=(), exclude_if=lambda value: not value)


class CapabilityLayer(_Layer):
    kind: Literal["capability_context"] = "capability_context"
    precedence: Literal[3] = 3
    provenance: Literal["current_application_prefilter"] = "current_application_prefilter"
    trust: Literal["selected_application_data"] = "selected_application_data"
    text_trust: Literal["untrusted"] = "untrusted"
    items: tuple[CapabilityContext, ...] = Field(max_length=100)


class RuntimeLayer(_Layer):
    kind: Literal["runtime_context"] = "runtime_context"
    precedence: Literal[4] = 4
    provenance: Literal["current_platform_runtime"] = "current_platform_runtime"
    trust: Literal["application_projection_data"] = "application_projection_data"
    text_trust: Literal["untrusted"] = "untrusted"
    items: tuple[RuntimeContext, ...] = Field(max_length=100)


class ConversationLayer(_Layer):
    kind: Literal["conversation_history"] = "conversation_history"
    precedence: Literal[5] = 5
    provenance: Literal["conversation_messages"] = "conversation_messages"
    trust: Literal["untrusted"] = "untrusted"
    items: tuple[ConversationContent, ...] = Field(max_length=100)


class UserInputLayer(_Layer):
    kind: Literal["user_input"] = "user_input"
    precedence: Literal[6] = 6
    provenance: Literal["user_input"] = "user_input"
    trust: Literal["untrusted"] = "untrusted"
    text: str = Field(max_length=16000)


class ExternalLayer(_Layer):
    kind: Literal["external_content"] = "external_content"
    precedence: Literal[7] = 7
    provenance: Literal["retrieved_or_external_content"] = "retrieved_or_external_content"
    trust: Literal["untrusted"] = "untrusted"
    items: tuple[ExternalContent, ...] = Field(max_length=100)


class LayeredContext(_ContextData):
    schema_version: Literal["agent-context/1"] = "agent-context/1"
    layers: tuple[
        PlatformPolicyLayer,
        AgentInstructionLayer,
        CapabilityLayer,
        RuntimeLayer,
        ConversationLayer,
        UserInputLayer,
        ExternalLayer,
    ]


class ContextBuilder:
    def build(
        self,
        *,
        agent: AgentVersion,
        capabilities: tuple[CapabilityContext, ...] = (),
        runtime: tuple[RuntimeContext, ...] = (),
        history: tuple[ConversationContent, ...] = (),
        user_input: str,
        external: tuple[ExternalContent, ...] = (),
    ) -> LayeredContext:
        """Build data only; callers remain responsible for current eligibility and data egress.

        Platform policy has no override input, and there are no credential/provider fields.
        The caller must redact sensitive values before construction. This module has no
        persistence or network access; raw file/knowledge text never becomes an instruction.
        """
        agent = AgentVersion.model_validate(agent.model_dump(mode="json"))
        if (
            snapshot_hash(agent.model_dump(mode="json")) != agent.integrity_hash
            or tuple(item.publication_id for item in agent.capabilities)
            != agent.configuration.publication_ids
        ):
            raise AgentError("agent_context_source_mismatch")
        selected = {item.publication_id: item for item in agent.capabilities}
        capabilities = tuple(
            CapabilityContext.model_validate(item.model_dump(mode="json")) for item in capabilities
        )
        if len({item.reference.publication_id for item in capabilities}) != len(
            capabilities
        ) or any(
            selected.get(item.reference.publication_id) != item.reference for item in capabilities
        ):
            raise AgentError("agent_context_capability_mismatch")
        eligible = {item.reference.publication_id: item.reference for item in capabilities}
        runtime = tuple(
            RuntimeContext.model_validate(item.model_dump(mode="json")) for item in runtime
        )
        for item in runtime:
            reference = eligible.get(item.publication_id)
            projection = item.projection
            if isinstance(projection, StartInteraction):
                if reference is None or (
                    projection.deployment.business_id,
                    projection.deployment.version_id,
                ) != (reference.business_id, reference.business_version_id):
                    raise AgentError("agent_context_runtime_mismatch")
                continue
            summaries = (
                projection.items if isinstance(projection, InstancePage) else (projection.summary,)
            )
            if reference is None or any(
                (summary.business_id, summary.version_id)
                != (reference.business_id, reference.business_version_id)
                for summary in summaries
            ):
                raise AgentError("agent_context_runtime_mismatch")
            if (
                isinstance(projection, TaskInteraction)
                and projection.task.instance_id != projection.summary.id
            ):
                raise AgentError("agent_context_runtime_mismatch")
            if isinstance(projection, InstanceDetail) and any(
                task.instance_id != projection.summary.id for task in projection.tasks
            ):
                raise AgentError("agent_context_runtime_mismatch")
        history = tuple(
            ConversationContent.model_validate(item.model_dump(mode="json")) for item in history
        )
        external = tuple(
            ExternalContent.model_validate(item.model_dump(mode="json")) for item in external
        )
        return LayeredContext(
            layers=(
                PlatformPolicyLayer(),
                AgentInstructionLayer(
                    agent_id=agent.agent_id,
                    agent_version_id=agent.id,
                    agent_revision=agent.revision,
                    agent_hash=agent.integrity_hash,
                    instruction=agent.configuration.instruction,
                    model_policy=agent_policy_reference(agent.configuration),
                    extra_knowledge=agent.configuration.extra_knowledge,
                    base_capabilities=agent.configuration.base_capabilities,
                    data_qa_models=agent.configuration.data_qa_models,
                    data_spaces=agent.configuration.data_spaces,
                ),
                CapabilityLayer(items=capabilities),
                RuntimeLayer(items=runtime),
                ConversationLayer(items=history),
                UserInputLayer(text=user_input),
                ExternalLayer(items=external),
            )
        )
