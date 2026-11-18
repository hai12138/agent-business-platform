"""Per-step provider execution for DSH agent sessions (one claim per step)."""

import base64
from collections.abc import Callable
from threading import Lock
from uuid import UUID

from pydantic import JsonValue

from agent_platform_api.agent.agent_session_worker import SessionModel
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.model_governance.execution import resolve_policy
from agent_platform_api.persistence.connection import require_standalone_dispatch
from agent_platform_api.provider_boundary import (
    AGENT_SESSION_EXECUTION_PROFILE,
    AGENT_SESSION_MAX_INPUT_BYTES,
    AGENT_SESSION_MAX_OUTPUT_BYTES,
    AGENT_SESSION_MAX_TOKENS,
    AGENT_SESSION_TIMEOUT_SECONDS,
)

from .agent_intent import AgentAdmissionLimits, AgentIntentModelScope, candidate_admission
from .configured_model import ConfiguredModelRuntime
from .dsh_session import DshSessionStepTransport
from .observer import ProviderObserver
from .policy_limits import PolicyUsageRepository
from .stream_preview import CURRENT_TURN, StepStream, StreamPublisher

SESSION_LIMITS = AgentAdmissionLimits(
    profile=AGENT_SESSION_EXECUTION_PROFILE,
    allowed_context="agent-session-context/1",
    source="agent_session_step",
    timeout_seconds=AGENT_SESSION_TIMEOUT_SECONDS,
    max_input_bytes=AGENT_SESSION_MAX_INPUT_BYTES,
    max_output_bytes=AGENT_SESSION_MAX_OUTPUT_BYTES,
    max_tokens=AGENT_SESSION_MAX_TOKENS,
)


class ProviderStepExecutor:
    """StepExecutor over the provider ledger; the key is injected after TLS, never given to DSH."""

    def __init__(
        self,
        runtime: ConfiguredModelRuntime,
        scope: Callable[[ResourceReference], AgentIntentModelScope | None],
        *,
        policy_usage: PolicyUsageRepository | None = None,
        observer: ProviderObserver | None = None,
        stream: StreamPublisher | None = None,
    ) -> None:
        self.runtime, self.scope, self.policy_usage = runtime, scope, policy_usage
        self.observer = observer
        self.stream = stream
        self._slot = Lock()
        self._step_counts: dict[UUID, int] = {}

    def _step_stream(self) -> StepStream | None:
        turn = CURRENT_TURN.get()
        if self.stream is None or turn is None:
            return None
        index = self._step_counts.get(turn, 0)
        if len(self._step_counts) > 200:
            self._step_counts.clear()
        self._step_counts[turn] = index + 1
        return StepStream(turn, index, self.stream)

    def __call__(
        self,
        step_id: UUID,
        payload: dict[str, JsonValue],
        tools: tuple[dict[str, JsonValue], ...],
        *,
        subject: Subject,
        owner: UUID,
        trace: UUID,
        policy: ResourceReference,
        cancelled: Callable[[], bool],
    ) -> bytes:
        require_standalone_dispatch()
        scope = self.scope(policy)
        if scope is None:
            raise AgentError("agent_session_unconfigured")
        sink = self._step_stream()
        transport = DshSessionStepTransport(tools, sink)
        with self._slot:
            with self.runtime.credentials.repository.transaction():
                model_policy, admission, execution = candidate_admission(
                    self.runtime,
                    scope,
                    trace,
                    transport=transport,
                    policy_usage=self.policy_usage,
                    limits=SESSION_LIMITS,
                )
                self.runtime.repository.admit(admission)
            if self.observer is not None:
                execution._observer = self.observer  # noqa: SLF001
            approved = (
                snapshot_hash(model_policy.model_dump(mode="json")),
                snapshot_hash(scope.model_dump(mode="json")),
            )
            actor = Subject(UUID(str(model_policy.approved_by)), SubjectKind.HUMAN)

            def eligible() -> bool:
                current_policy = self.runtime.policy(scope.registry_id)
                current_scope = self.scope(policy)
                return (
                    not cancelled()
                    and not self.runtime.closed
                    and current_policy is not None
                    and current_scope is not None
                    and (
                        snapshot_hash(current_policy.model_dump(mode="json")),
                        snapshot_hash(current_scope.model_dump(mode="json")),
                    )
                    == approved
                )

            outcome = execution.execute(
                admission.id,
                "agent_session_step",
                step_id,
                payload,
                subject=actor,
                trace=trace,
                eligibility=eligible,
                requested_by=owner,
            )
        if sink is not None:
            sink.end()
        output = outcome.output
        encoded = output.get("body_base64") if isinstance(output, dict) else None
        if not isinstance(encoded, str):
            raise AgentError("agent_session_step_unproven")
        return base64.b64decode(encoded)


def session_model(runtime: ConfiguredModelRuntime, reference: ResourceReference) -> SessionModel:
    """Model name and per-step output cap from the agent's own model policy (exact revision)."""
    effective = resolve_policy(runtime.metadata, reference, "fast")
    configuration = runtime.metadata.get("registry", effective.model.resource_id).configuration
    tokens = AGENT_SESSION_MAX_TOKENS
    settings = getattr(configuration, "call_settings", None)
    if settings is not None:
        tokens = min(tokens, settings.max_output_tokens)
    if effective.limits.max_output_tokens:
        tokens = min(tokens, effective.limits.max_output_tokens)
    return SessionModel(
        str(configuration.model_id),  # type: ignore[union-attr]
        tokens,
        snapshot_hash(effective.model.model_dump(mode="json")),
    )
