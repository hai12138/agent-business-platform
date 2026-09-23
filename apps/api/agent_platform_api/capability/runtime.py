from typing import Protocol
from uuid import UUID

from agent_platform_api.authorization.errors import AccessDeniedError

from .authorization import CapabilityAuthorization
from .contracts import CapabilityContract
from .errors import CapabilityConflict, CapabilityError
from .invocation import Invocation, InvocationCommand, InvocationLedger
from .provider import ProviderPort, ProviderRequest, ProviderResult
from .service import CapabilityRegistry


class ProviderFactory(Protocol):
    def resolve(self, contract: CapabilityContract) -> ProviderPort: ...


class CapabilityRuntime:
    """Current admission + durable intent, then I/O outside the platform transaction."""

    def __init__(
        self,
        ledger: InvocationLedger,
        registry: CapabilityRegistry,
        authority: CapabilityAuthorization,
        providers: ProviderFactory,
    ) -> None:
        self.ledger, self.registry = ledger, registry
        self.authority, self.providers = authority, providers

    def _admit(self, command: InvocationCommand) -> ProviderPort:
        if command.contract.environment != "TEST":
            raise CapabilityConflict("execution_environment_not_enabled")
        current = self.registry.resolve(
            command.capability.capability_id, command.capability.version
        )
        if current.contract is None or current.contract.digest() != command.contract.digest():
            raise CapabilityConflict("published_contract_mismatch")
        self.authority.require_execution(command)
        return self.providers.resolve(command.contract)

    def enqueue(self, command: InvocationCommand) -> Invocation:
        command = InvocationCommand.model_validate(command.model_dump(mode="json"))
        error: CapabilityError | AccessDeniedError | None = None
        value: Invocation | None = None
        with self.ledger.repository.transaction():
            try:
                self._admit(command)
            except (CapabilityError, AccessDeniedError) as denied:
                error = denied  # Commit denial audit, but no command or provider effect.
            else:
                value = self.ledger.enqueue(command)
        if error is not None:
            raise error
        assert value is not None
        return value

    def dispatch(self, invocation_id: UUID) -> Invocation:
        self.ledger.repository.require_dispatch_boundary()
        with self.ledger.repository.transaction():
            current = self.ledger.get(invocation_id)
            if current.state != "queued":
                return current
            try:
                provider = self._admit(current.command)
            except (CapabilityError, AccessDeniedError):
                return self.ledger.reject(current.id)
            claimed = self.ledger.begin(current.id)
            assert claimed is not None
        # The admission decision and dispatch intent above are committed before the external call.
        # This is the revocation linearization point, not a promise to undo an in-flight write.
        try:
            result = provider.execute(
                claimed.command.contract,
                ProviderRequest(
                    invocation_id=claimed.id,
                    trace_id=claimed.command.trace_id,
                    idempotency_key=str(claimed.id),
                    input=claimed.command.input,
                ),
            )
        except Exception:
            # No raw provider exception text is persisted or returned.
            result = ProviderResult(outcome="result_unknown", code="provider_interrupted")
        return self.ledger.observe(claimed.id, result)
