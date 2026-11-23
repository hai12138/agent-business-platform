from collections.abc import Callable
from typing import Protocol
from uuid import UUID, uuid5

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.authorization.errors import AccessDeniedError

from .authorization import CapabilityAuthorization
from .compensation import CompensationPlan
from .contracts import CapabilityContract
from .errors import CapabilityConflict, CapabilityError
from .invocation import Invocation, InvocationCommand, InvocationLedger
from .provider import ProviderPort, ProviderRequest, ProviderResult
from .service import CapabilityRegistry
from .verification import VerificationPlan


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

    def require_current(self, invocation_id: UUID) -> Invocation:
        """Recheck exact stored command before a downstream effect; evidence is not authority."""
        error: CapabilityError | AccessDeniedError | None = None
        with self.ledger.repository.transaction():
            value = self.ledger.get(invocation_id)
            try:
                self._admit(value.command)
            except (CapabilityError, AccessDeniedError) as denied:
                error = denied
        if error is not None:
            raise error
        return value

    def dispatch(
        self,
        invocation_id: UUID,
        *,
        context_guard: Callable[[InvocationCommand], None] | None = None,
    ) -> Invocation:
        self.ledger.repository.require_dispatch_boundary()
        with self.ledger.repository.transaction():
            current = self.ledger.get(invocation_id)
            if current.state != "queued":
                return current
            try:
                if context_guard is not None:
                    context_guard(current.command)
                provider = self._admit(current.command)
            except (CapabilityError, AccessDeniedError):
                return self.ledger.reject(current.id)
            claimed = self.ledger.begin(current.id)
            assert claimed is not None
        # The admission decision and dispatch intent above are committed before the external call.
        # This is the revocation linearization point, not a promise to undo an in-flight write.
        while True:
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
            if claimed.command.contract.kind != "Query" or result.outcome != "retryable_failure":
                return self.ledger.observe(claimed.id, result)
            with self.ledger.repository.transaction():
                try:
                    if context_guard is not None:
                        context_guard(claimed.command)
                    provider = self._admit(claimed.command)
                except (CapabilityError, AccessDeniedError):
                    return self.ledger.observe(
                        claimed.id,
                        ProviderResult(
                            outcome="failure",
                            code="query_retry_denied",
                        ),
                    )
                if not self.ledger.retry_query(claimed.id, result):
                    return self.ledger.observe(claimed.id, result)

    def reconcile(
        self,
        invocation_id: UUID,
        *,
        actor: Subject,
        expected_revision: int,
        attempt_id: UUID,
        trace_id: UUID,
    ) -> Invocation:
        self.ledger.repository.require_dispatch_boundary()
        error: CapabilityError | AccessDeniedError | None = None
        proof: Invocation | None = None
        with self.ledger.repository.transaction():
            current = self.ledger.get(invocation_id)
            try:
                self.authority.require_operation(current, actor, "reconcile", trace_id)
                if current.revision != expected_revision:
                    raise CapabilityConflict("verification_revision_conflict")
                self._admit(current.command)
                predicate = current.command.contract.verification
                if predicate is None or predicate.query is None:
                    raise CapabilityConflict("verification_query_unavailable")
                declared = self.registry.resolve(
                    predicate.query.capability_id, predicate.query.version
                )
                if declared.contract is None:
                    raise CapabilityConflict("verification_query_unavailable")
                command = VerificationPlan().command(
                    current, declared.contract, attempt_id=attempt_id
                )
                command = command.model_copy(update={"trace_id": trace_id})
                proof = self.enqueue(command)
            except (CapabilityError, AccessDeniedError) as denied:
                error = denied
        if error is not None:
            raise error
        assert proof is not None
        self.dispatch(proof.id)
        resolved: Invocation | None = None
        with self.ledger.repository.transaction():
            current = self.ledger.get(invocation_id)
            try:
                # Read-back is evidence, not authority. Recheck current grants/egress before use.
                self.authority.require_operation(current, actor, "reconcile", trace_id)
                self._admit(current.command)
                self._admit(proof.command)
                resolved = self.ledger.verify(
                    current.id, proof.id, expected_revision=expected_revision
                )
            except (CapabilityError, AccessDeniedError) as denied:
                error = denied
        if error is not None:
            raise error
        assert resolved is not None
        return resolved

    def verify_once(self, invocation_id: UUID, *, trace_id: UUID) -> Invocation:
        """Platform automatic single read-back of an unknown write; never retries or compensates.

        Unlike `reconcile` no human operator grant is required, but the original command and
        the verification command are both admitted again (service identity grants, egress and
        published contract). The attempt id is deterministic, so one invocation is verified at
        most once even across restarts.
        """
        self.ledger.repository.require_dispatch_boundary()
        error: CapabilityError | AccessDeniedError | None = None
        proof: Invocation | None = None
        with self.ledger.repository.transaction():
            current = self.ledger.get(invocation_id)
            if current.state != "result_unknown":
                return current
            try:
                self._admit(current.command)
                predicate = current.command.contract.verification
                if predicate is None or predicate.query is None:
                    raise CapabilityConflict("verification_query_unavailable")
                declared = self.registry.resolve(
                    predicate.query.capability_id, predicate.query.version
                )
                if declared.contract is None:
                    raise CapabilityConflict("verification_query_unavailable")
                command = VerificationPlan().command(
                    current,
                    declared.contract,
                    attempt_id=uuid5(invocation_id, "auto-verify"),
                )
                command = command.model_copy(update={"trace_id": trace_id})
                previous = self.ledger.repository.find(
                    command.deployment_id, command.idempotency_key
                )
                proof = previous if previous is not None else self.enqueue(command)
            except (CapabilityError, AccessDeniedError) as denied:
                error = denied
        if error is not None:
            raise error
        assert proof is not None
        if proof.state == "queued":
            self.dispatch(proof.id)
        resolved: Invocation | None = None
        with self.ledger.repository.transaction():
            current = self.ledger.get(invocation_id)
            try:
                self._admit(current.command)
                self._admit(proof.command)
                resolved = self.ledger.verify(
                    current.id, proof.id, expected_revision=current.revision
                )
            except (CapabilityError, AccessDeniedError) as denied:
                error = denied
        if error is not None:
            raise error
        assert resolved is not None
        return resolved

    def compensate(
        self, invocation_id: UUID, *, actor: Subject, expected_revision: int, trace_id: UUID
    ) -> Invocation:
        self.ledger.repository.require_dispatch_boundary()
        error: CapabilityError | AccessDeniedError | None = None
        counter: Invocation | None = None
        with self.ledger.repository.transaction():
            original = self.ledger.get(invocation_id)
            try:
                self.authority.require_operation(original, actor, "compensate", trace_id)
                if original.revision != expected_revision:
                    raise CapabilityConflict("compensation_revision_conflict")
                self._admit(original.command)
                reference = original.command.contract.compensation
                if reference is None:
                    raise CapabilityConflict("compensation_unavailable")
                target = self.registry.resolve(reference.capability_id, reference.version)
                if target.contract is None:
                    raise CapabilityConflict("compensation_unavailable")
                command = (
                    CompensationPlan()
                    .command(original, target.contract)
                    .model_copy(update={"trace_id": trace_id})
                )
                counter = self.enqueue(command)
                self.ledger.link_compensation(original.id, counter.id)
            except (CapabilityError, AccessDeniedError) as denied:
                error = denied
        if error is not None:
            raise error
        assert counter is not None
        return self.dispatch(counter.id)
