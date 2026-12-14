"""Per-Agent exact-policy resolver backed by usage approvals (3b-3b).

Each Agent version's `configuration.model_policy` reference resolves through
the governance policy chain to its selected model; that model must carry an
active usage approval containing the `agent` purpose. There is no global
single-model restriction: every approved Agent policy resolves independently.
"""

from collections.abc import Callable, Mapping
from uuid import UUID

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.model_policy import AgentTestModelBinding
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.model_governance.domain import MetadataError
from agent_platform_api.model_governance.execution import resolve_policy
from agent_platform_api.provider_boundary import AGENT_INTENT_EXECUTION_PROFILE

from .agent_intent import (
    AGENT_INTENT_ADAPTER_ID,
    AgentIntentModelScope,
    RealAgentIntentProvider,
)
from .configured_model import ConfiguredModelRuntime, ModelExecutionPolicy
from .policy_limits import PolicyUsageRepository
from .transport import ExecutionTransport

OPENAI_COMPATIBLE_AGENT_INTENT_ADAPTER_ID = "openai-compatible-agent-intent"


LITELLM_ADAPTER_ID = "litellm-deepseek-agent-intent"
LITELLM_ADAPTER_VERSION = "litellm-1.106.6-platform-pipe/1"


class GovernedAgentPolicyResolver:
    """Resolve each Agent version's exact policy to its approved TEST model.

    The UI selects/binds a revision; immutable Agent versions carry it into the
    routing claim. This does not discover credentials, models or other Agents at
    startup. The original runtime still owns the credential, exact model, tariff
    and fee authority. `adapters` preserves legacy evidence identities for Agent
    policies qualified before the platform transport became universal.
    """

    def __init__(
        self,
        runtime: Callable[[], ConfiguredModelRuntime],
        *,
        transport: ExecutionTransport | None = None,
        adapters: Mapping[UUID, tuple[str, str]] | None = None,
        policy_usage: PolicyUsageRepository | None = None,
    ) -> None:
        self.runtime, self.transport = runtime, transport
        self.adapters = dict(adapters or {})
        self.policy_usage = policy_usage

    def _scope(
        self, runtime: ConfiguredModelRuntime, reference: ResourceReference
    ) -> AgentIntentModelScope | None:
        try:
            effective = resolve_policy(runtime.metadata, reference, "fast")
        except MetadataError:
            return None
        config = effective.policy.configuration
        if (
            config.scope != "agent"
            or config.pool != "agent_runtime"
            or config.environment != "TEST"
        ):
            raise AgentError("agent_model_policy_scope_mismatch")
        policy = runtime.policy(effective.model.resource_id)
        if not isinstance(policy, ModelExecutionPolicy) or not policy.allow_agent:
            return None
        try:
            approved_by = UUID(str(policy.approved_by))
        except (TypeError, ValueError):
            return None
        return AgentIntentModelScope(
            agent_policy=reference,
            registry_id=effective.model.resource_id,
            approved_by=approved_by,
        )

    def __call__(self, reference: ResourceReference) -> AgentTestModelBinding | None:
        runtime = self.runtime()
        scope = self._scope(runtime, reference)
        if scope is None:
            return None

        def current() -> AgentIntentModelScope | None:
            return self._scope(self.runtime(), reference)

        provider = RealAgentIntentProvider(
            runtime,
            current,
            transport=self.transport,
            policy_usage=(
                self.policy_usage
                if self.policy_usage is not None
                else PolicyUsageRepository(runtime.dsn)
            ),
        )
        adapter = self.adapters.get(reference.resource_id)
        if adapter is None:
            policy = runtime.policy(scope.registry_id)
            adapter_id = (
                OPENAI_COMPATIBLE_AGENT_INTENT_ADAPTER_ID
                if isinstance(policy, ModelExecutionPolicy)
                and policy.protocol == "openai-compatible/1"
                else AGENT_INTENT_ADAPTER_ID
            )
            adapter = (adapter_id, AGENT_INTENT_EXECUTION_PROFILE)
        return AgentTestModelBinding(
            policy=reference,
            adapter_id=adapter[0],
            adapter_version=adapter[1],
            provider=provider,
            evidence_kind="real_provider",
        )
