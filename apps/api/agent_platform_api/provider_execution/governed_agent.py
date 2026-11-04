"""Normal exact-policy resolver for explicitly composed Agent model runtimes."""

from collections.abc import Callable
from uuid import UUID

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.model_policy import AgentTestModelBinding
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.model_governance.execution import resolve_policy
from agent_platform_api.provider_boundary import AGENT_INTENT_EXECUTION_PROFILE

from .agent_intent import (
    AGENT_INTENT_ADAPTER_ID,
    AgentIntentOperatorConfiguration,
    RealAgentIntentProvider,
)
from .configured_model import ConfiguredModelRuntime
from .policy_limits import PolicyUsageRepository
from .transport import ExecutionTransport


class GovernedAgentPolicyResolver:
    """Resolve explicit revisions of an operator-selected policy identity.

    The UI selects/binds a revision; immutable Agent versions carry it into the routing
    claim. This does not discover credentials, models or other Agents at startup. The
    original runtime still owns the credential, exact model, tariff and fee authority.
    """

    def __init__(
        self,
        runtime: Callable[[], ConfiguredModelRuntime],
        operator: Callable[[], AgentIntentOperatorConfiguration | None],
        *,
        transport: ExecutionTransport | None = None,
        policy_ids: frozenset[UUID] | None = None,
        adapter_id: str = AGENT_INTENT_ADAPTER_ID,
        adapter_version: str = AGENT_INTENT_EXECUTION_PROFILE,
    ) -> None:
        self.runtime, self.operator, self.transport = runtime, operator, transport
        self.policy_ids = policy_ids
        self.adapter_id, self.adapter_version = adapter_id, adapter_version

    def __call__(self, reference: ResourceReference) -> AgentTestModelBinding | None:
        operator = self.operator()
        if operator is None:
            return None
        allowed = (
            self.policy_ids
            if self.policy_ids is not None
            else frozenset({operator.agent_policy.resource_id})
        )
        if reference.resource_id not in allowed:
            return None
        runtime = self.runtime()
        effective = resolve_policy(runtime.metadata, reference, "fast")
        config = effective.policy.configuration
        if (
            config.scope != "agent"
            or config.pool != "agent_runtime"
            or config.environment != "TEST"
            or effective.model.resource_id != operator.registry_id
        ):
            raise AgentError("agent_model_policy_scope_mismatch")

        def current() -> AgentIntentOperatorConfiguration | None:
            selected = self.operator()
            if selected is None or (
                selected.registry_id,
                selected.credential_owner_id,
                selected.agent_policy.resource_id,
            ) != (
                operator.registry_id,
                operator.credential_owner_id,
                operator.agent_policy.resource_id,
            ):
                return None
            # Only the exact selected revision varies. Financial/owner/operator scope remains.
            return selected.model_copy(update={"agent_policy": reference})

        provider = RealAgentIntentProvider(
            runtime,
            current,
            transport=self.transport,
            policy_usage=PolicyUsageRepository(runtime.dsn),
        )
        return AgentTestModelBinding(
            policy=reference,
            adapter_id=self.adapter_id,
            adapter_version=self.adapter_version,
            provider=provider,
            evidence_kind="real_provider",
        )
