"""Explicit S4 Provider Port compatibility, not automatic product/runtime registration."""

from collections.abc import Callable
from typing import Literal
from uuid import UUID

from agent_platform_api.capability.contracts import CapabilityContract
from agent_platform_api.capability.invocation import Invocation
from agent_platform_api.capability.provider import ProviderRequest, ProviderResult

from .adapter import AuthorizedExecution, BusinessCapabilityRequest, DshRuntimeAdapter, ToolBinding


class DshCapabilityProvider:
    def __init__(
        self,
        endpoint: str,
        context_key: bytes,
        *,
        binding: ToolBinding,
        contract_digest: str,
        authorize_invocation: Callable[[UUID], Invocation],
    ) -> None:
        self.endpoint, self.key, self.binding = endpoint, context_key, binding
        self.digest, self.authorize = contract_digest, authorize_invocation

    def execute(self, contract: CapabilityContract, request: ProviderRequest) -> ProviderResult:
        try:
            invocation = self.authorize(request.invocation_id)
            command = invocation.command
            if (
                invocation.state != "dispatching"
                or contract.digest() != self.digest
                or command.contract.digest() != self.digest
                or contract.environment != "TEST"
                or contract.kind not in ("Query", "Action")
                or self.binding.capability_id != str(command.capability.capability_id)
                or self.binding.capability_version != str(command.capability.version)
                or self.binding.mode != contract.kind.lower()
                or request.input != command.input
                or request.trace_id != command.trace_id
                or request.idempotency_key != str(invocation.id)
            ):
                raise ValueError("dispatch_context_mismatch")
        except Exception:
            return ProviderResult(outcome="failure", code="dsh_dispatch_denied")

        def authorized(value: BusinessCapabilityRequest) -> AuthorizedExecution:
            # Already current-authorized by the caller above. The reference identifies that
            # durable invocation admission, not an invented PermissionDecision or grant.
            return AuthorizedExecution(
                principal_ref=command.service_identity_id,
                request_id=invocation.id,
                trace_id=command.trace_id,
                decision_ref=invocation.id,
            )

        mode: Literal["query", "action"] = "query" if contract.kind == "Query" else "action"
        adapter = DshRuntimeAdapter(
            self.endpoint, self.key, bindings=(self.binding,), authorize=authorized
        )
        result = adapter.execute(
            BusinessCapabilityRequest(
                capability_id=self.binding.capability_id,
                capability_version=self.binding.capability_version,
                mode=mode,
                principal_ref=str(command.service_identity_id),
                context={},
                input=request.input,
                idempotency_key=request.idempotency_key,
            ),
            execution_id=invocation.id,
            request_timeout=min(contract.timeout_seconds + 1, 60),
            runtime_timeout_ms=min(contract.timeout_seconds * 1000, 30000),
        )
        if result.status == "success" and isinstance(result.data, dict):
            return ProviderResult(
                outcome="response",
                code="dsh_structured_result",
                output=result.data,
                external_reference=str(invocation.id),
            )
        return ProviderResult(
            outcome="result_unknown" if mode == "action" else "failure",
            code=result.code or "dsh_non_object_result",
        )
