"""Standalone trusted dispatch of an already committed, current-authorized Query intent."""

from uuid import UUID

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.dsh.adapter import (
    AuthorizedExecution,
    BusinessCapabilityRequest,
    CapabilityResult,
    DshRuntimeAdapter,
    ToolBinding,
)
from agent_platform_api.dsh.profile import DshGatewayProfile
from agent_platform_api.persistence.connection import require_standalone_dispatch

from .errors import AgentError
from .invocations import AgentInvocationService


class AgentInvocationDispatcher:
    """The Gateway key/configuration is operator-supplied, never a user request field."""

    def __init__(
        self,
        service: AgentInvocationService,
        endpoint: str,
        context_key: bytes,
        *,
        profile: DshGatewayProfile = DshGatewayProfile.PLATFORM_FORWARDING,
    ) -> None:
        if not isinstance(profile, DshGatewayProfile) or not profile.forwarding:
            raise ValueError("forwarding_gateway_profile_required")
        self.service, self.endpoint, self._context_key = service, endpoint, context_key
        self._profile = profile

    def dispatch(self, invocation_id: UUID) -> CapabilityResult:
        require_standalone_dispatch()
        invocation = self.service.admit_dispatch(invocation_id)
        reference = invocation.capability
        request = BusinessCapabilityRequest(
            capability_id=str(reference.publication_id),
            capability_version=reference.capability_version,
            mode=invocation.mode,
            principal_ref=str(invocation.owner_id),
            context={},
            input={"invocation_ref": str(invocation.id)},
            idempotency_key=str(invocation.id),
        )

        def authorize(proposed: BusinessCapabilityRequest) -> AuthorizedExecution:
            current = self.service.admit_dispatch(invocation_id)
            if proposed != request or current != invocation:
                raise AgentError("invocation_source_mismatch")
            return AuthorizedExecution(
                principal_ref=current.owner_id,
                request_id=current.request_id,
                trace_id=current.trace_id,
                # A durable admission reference, not a fabricated S1 decision or permission.
                decision_ref=current.id,
            )

        adapter = DshRuntimeAdapter(
            self.endpoint,
            self._context_key,
            bindings=(
                ToolBinding(
                    str(reference.publication_id),
                    reference.capability_version,
                    "query",
                    "platform_query",
                ),
            ),
            authorize=authorize,
            profile=self._profile,
        )
        # Both admission transactions have committed before network IO. The callback opens its
        # own transaction and repeats current Human/Agent/Business checks against retained IDs.
        # The callback rechecks current Agent, knowledge and row-level Business authority.
        # Multi-source knowledge validation is part of this callback's current-authority check.
        # Use the existing wire ceiling and leave HTTP time to receive its terminal result.
        result = adapter.execute(
            request,
            execution_id=invocation.execution_id,
            runtime_timeout_ms=30000,
            request_timeout=35,
        )
        if result.status == "success":
            receipt = self.service.receipt(
                invocation.id,
                subject=Subject(invocation.owner_id, SubjectKind.HUMAN),
                trace_id=invocation.trace_id,
            )
            if result.data != receipt.model_dump(mode="json"):
                raise AgentError("invocation_receipt_mismatch")
        return result
