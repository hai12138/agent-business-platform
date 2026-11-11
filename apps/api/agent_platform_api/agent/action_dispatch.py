"""Standalone delivery of stored Human intent; a transport receipt is not Business success."""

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

from .action_execution import ConversationActionExecution
from .action_execution_domain import ConversationActionReceipt
from .errors import AgentError


class ConversationActionDispatcher:
    def __init__(
        self,
        service: ConversationActionExecution,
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
            mode="action",
            principal_ref=str(invocation.owner_id),
            context={},
            input={"invocation_ref": str(invocation.id)},
            idempotency_key=str(invocation.id),
        )

        def authorize(proposed: BusinessCapabilityRequest) -> AuthorizedExecution:
            current = self.service.admit_dispatch(invocation_id)
            if proposed != request or current != invocation:
                raise AgentError("action_execution_source_conflict")
            return AuthorizedExecution(
                principal_ref=current.owner_id,
                request_id=current.request_id,
                trace_id=current.trace_id,
                decision_ref=current.id,
            )

        adapter = DshRuntimeAdapter(
            self.endpoint,
            self._context_key,
            bindings=(
                ToolBinding(
                    str(reference.publication_id),
                    reference.capability_version,
                    "action",
                    "platform_action",
                ),
            ),
            authorize=authorize,
            profile=self._profile,
        )
        result = adapter.execute(request, execution_id=invocation.execution_id)
        if result.status == "success":
            delivered = ConversationActionReceipt.model_validate(result.data)
            current = self.service.receipt(
                invocation.id,
                subject=Subject(invocation.owner_id, SubjectKind.HUMAN),
                trace_id=invocation.trace_id,
            )
            # Gateway journaling retains the state at forwarding time. Check immutable
            # associations only; callers read the current S3 outcome through receipt().
            if delivered.model_dump(exclude={"result": {"state"}}) != current.model_dump(
                exclude={"result": {"state"}}
            ):
                raise AgentError("action_receipt_mismatch")
        return result
