import hashlib
import json
from contextlib import AbstractContextManager
from datetime import UTC, datetime
from typing import Literal, Protocol, runtime_checkable
from uuid import UUID, uuid4

from pydantic import Field, JsonValue

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.authorization.errors import AccessDeniedError

from .authorization import CapabilityAuthorization
from .callback_types import CandidateTestEvent
from .candidate_verification import verification_inputs, verification_output
from .contracts import CapabilityContract, CapabilityReference
from .domain import Capability, CapabilityState
from .errors import CapabilityConflict, CapabilityError
from .models import ContractModel
from .ports import ContractTestResult
from .provider import ProviderPort, ProviderRequest, ProviderResult
from .runtime import ProviderFactory
from .schema import validate_payload
from .service import CapabilityRegistry

TestState = Literal["queued", "dispatching", "passed", "failed", "result_unknown", "rejected"]


class ContractTestRun(ContractModel):
    id: UUID
    request_id: UUID
    revision: int = Field(ge=1)
    capability: CapabilityReference
    contract: CapabilityContract
    actor: Subject
    input: dict[str, JsonValue]
    trace_id: UUID
    state: TestState
    created_at: datetime
    updated_at: datetime
    output: dict[str, JsonValue] = Field(default_factory=dict)
    observation: ProviderResult | None = None
    verification_contract: CapabilityContract | None = Field(
        default=None, exclude_if=lambda v: v is None
    )

    def fingerprint(self) -> str:
        payload = self.model_dump(
            mode="json",
            include={
                "request_id",
                "capability",
                "contract",
                "actor",
                "input",
                "verification_contract",
            },
        )
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()


class ContractTestRepository(Protocol):
    def transaction(self) -> AbstractContextManager[None]: ...
    def require_dispatch_boundary(self) -> None: ...
    def get(self, run_id: UUID) -> ContractTestRun: ...
    def find(self, request_id: UUID) -> ContractTestRun | None: ...
    def save(self, run: ContractTestRun, expected: int | None) -> ContractTestRun: ...
    def record_late(self, run: ContractTestRun, observation: ProviderResult) -> None: ...


class CandidateEventVerifier(Protocol):
    @property
    def service_identity_id(self) -> UUID: ...

    def verify_test(
        self,
        *,
        run_id: UUID,
        reference: CapabilityReference,
        contract: CapabilityContract,
        body: bytes,
        timestamp: str,
        signature: str,
        now_epoch: int,
    ) -> CandidateTestEvent: ...


@runtime_checkable
class CandidateEventFactory(Protocol):
    def callback(self, contract: CapabilityContract) -> CandidateEventVerifier: ...


class CompletedTest:
    def __init__(self, run: ContractTestRun) -> None:
        self.run = run

    def test(self, contract: CapabilityContract) -> ContractTestResult:
        if (
            self.run.state not in ("passed", "failed", "result_unknown")
            or contract.digest() != self.run.contract.digest()
        ):
            raise CapabilityConflict("test_evidence_mismatch")
        return ContractTestResult(
            passed=self.run.state == "passed",
            code=self.run.state,
            evidence_ref="capability-test:" + str(self.run.id),
        )


class ContractTesting:
    """Manual TEST fixtures, not Business invocations or borrowed machine identity."""

    def __init__(
        self,
        repository: ContractTestRepository,
        registry: CapabilityRegistry,
        authority: CapabilityAuthorization,
        providers: ProviderFactory,
    ) -> None:
        self.repository, self.registry = repository, registry
        self.authority, self.providers = authority, providers

    def _admit(self, run: ContractTestRun) -> ProviderPort:
        value = self.registry.get(run.capability.capability_id, run.capability.version)
        if (
            value.state not in (CapabilityState.REVIEW, CapabilityState.TEST)
            or value.contract is None
        ):
            raise CapabilityConflict("review_required")
        if value.contract.digest() != run.contract.digest():
            raise CapabilityConflict("test_contract_changed")
        if run.contract.environment != "TEST":
            raise CapabilityConflict("execution_environment_not_enabled")
        self.authority.require_catalog(run.capability, run.actor, "test", "TEST", run.trace_id)
        self.authority.require_test_egress(run.contract)
        query = self._verification_query(run.contract, run.actor, run.trace_id)
        if query != run.verification_contract:
            raise CapabilityConflict("candidate_verification_contract_changed")
        if query is not None:
            verification_inputs(run.id, run.input, run.contract, query)
        if run.contract.kind == "Event":
            self._event_verifier(run.contract)
        return self.providers.resolve(run.contract)

    def _verification_query(
        self,
        contract: CapabilityContract,
        actor: Subject,
        trace_id: UUID,
        *,
        authorize: bool = True,
    ) -> CapabilityContract | None:
        predicate = contract.verification
        if predicate is None or predicate.query is None:
            return None
        reference = predicate.query
        value = self.registry.resolve(reference.capability_id, reference.version, for_binding=True)
        query = value.contract
        evidence = value.test_evidence
        if (
            query is None
            or query.kind != "Query"
            or query.environment != "TEST"
            or evidence is None
            or not evidence.passed
            or not evidence.evidence_ref.startswith("capability-test:")
        ):
            raise CapabilityConflict("candidate_verification_query_unavailable")
        tested = self.repository.get(UUID(evidence.evidence_ref.removeprefix("capability-test:")))
        if tested.state != "passed" or tested.capability != reference or tested.contract != query:
            raise CapabilityConflict("candidate_verification_evidence_mismatch")
        if authorize:
            self.authority.require_catalog(reference, actor, "test", "TEST", trace_id)
        self.authority.require_test_egress(
            query, additional_classifications=(contract.classification,)
        )
        self.providers.resolve(query)
        return query

    def _event_verifier(self, contract: CapabilityContract) -> CandidateEventVerifier:
        if not isinstance(self.providers, CandidateEventFactory):
            raise CapabilityConflict("event_test_provider_unavailable")
        verifier = self.providers.callback(contract)
        self.authority.require_test_source(verifier.service_identity_id)
        return verifier

    def test_event(
        self,
        run_id: UUID,
        *,
        actor: Subject,
        body: bytes,
        timestamp: str,
        signature: str,
        now_epoch: int,
        trace_id: UUID,
    ) -> ContractTestRun:
        """Human-authorized signed TEST specimen; no runtime receipt or machine grant.

        The entry facade supplies current server time and verified Human identity. This inbound
        verification performs no Provider I/O, so it can share the authenticated HTTP transaction.
        Raw evidence never becomes a Business invocation; caller-supplied success is not accepted.
        """
        error: CapabilityError | AccessDeniedError | None = None
        claimed: ContractTestRun | None = None
        with self.repository.transaction():
            run = self.repository.get(run_id)
            try:
                self.authority.require_catalog(run.capability, actor, "test", "TEST", trace_id)
                if run.contract.kind != "Event" or run.state != "queued":
                    raise CapabilityConflict("event_test_state_conflict")
                self._admit(run)
                verifier = self._event_verifier(run.contract)
                claimed = self._transition(run, "dispatching")
            except (CapabilityError, AccessDeniedError) as denied:
                error = denied
        if error is not None:
            raise error
        assert claimed is not None
        state: TestState = "failed"
        try:
            event = verifier.verify_test(
                run_id=run_id,
                reference=claimed.capability,
                contract=claimed.contract,
                body=body,
                timestamp=timestamp,
                signature=signature,
                now_epoch=now_epoch,
            )
            predicate = claimed.contract.verification
            if predicate is not None:
                current_value: JsonValue = event.output
                for part in predicate.field_path:
                    current_value = (
                        current_value.get(part) if isinstance(current_value, dict) else None
                    )
                if (
                    predicate.query is not None
                    or type(current_value) is not type(predicate.expected)
                    or current_value != predicate.expected
                ):
                    raise CapabilityConflict("event_test_result_unverified")
            observation = ProviderResult(
                outcome="response",
                code="event_test_verified",
                output=event.output,
                external_reference=hashlib.sha256(body).hexdigest(),
            )
            state = "passed"
        except Exception:
            observation = ProviderResult(outcome="failure", code="event_test_invalid")
        with self.repository.transaction():
            current = self.repository.get(run_id)
            if current.state != "dispatching" or current.revision != claimed.revision:
                self.repository.record_late(current, observation)
                return current
            try:
                self._admit(current)
                self.authority.require_catalog(current.capability, actor, "test", "TEST", trace_id)
            except (CapabilityError, AccessDeniedError):
                state = "failed"
                observation = ProviderResult(outcome="failure", code="event_test_admission_changed")
            return self._transition(current, state, observation)

    def prepare(
        self,
        reference: CapabilityReference,
        *,
        inputs: dict[str, JsonValue],
        actor: Subject,
        request_id: UUID,
        trace_id: UUID,
    ) -> ContractTestRun:
        error: CapabilityError | AccessDeniedError | None = None
        result: ContractTestRun | None = None
        with self.repository.transaction():
            value = self.registry.get(reference.capability_id, reference.version)
            if value.contract is None:
                raise CapabilityConflict("review_required")
            now = datetime.now(UTC)
            run = ContractTestRun(
                id=uuid4(),
                request_id=request_id,
                revision=1,
                capability=reference,
                contract=value.contract,
                actor=actor,
                input=inputs,
                trace_id=trace_id,
                state="queued",
                created_at=now,
                updated_at=now,
            )
            try:
                run = run.model_copy(
                    update={
                        "verification_contract": self._verification_query(
                            value.contract, actor, trace_id
                        )
                    }
                )
                self._admit(run)
                validate_payload(run.contract.input_schema, run.input)
                previous = self.repository.find(request_id)
                if previous is not None:
                    if previous.fingerprint() != run.fingerprint():
                        raise CapabilityConflict("test_idempotency_conflict")
                    result = previous
                else:
                    result = self.repository.save(run, None)
            except (CapabilityError, AccessDeniedError) as denied:
                error = denied
        if error is not None:
            raise error
        assert result is not None
        return result

    def dispatch(self, run_id: UUID) -> ContractTestRun:
        self.repository.require_dispatch_boundary()
        with self.repository.transaction():
            run = self.repository.get(run_id)
            if run.state != "queued":
                return run
            try:
                provider = self._admit(run)
            except (CapabilityError, AccessDeniedError):
                return self._transition(run, "rejected")
            claimed = self._transition(run, "dispatching")
        try:
            result = provider.execute(
                claimed.contract,
                ProviderRequest(
                    invocation_id=claimed.id,
                    trace_id=claimed.trace_id,
                    idempotency_key=str(claimed.id),
                    input=claimed.input,
                ),
            )
        except Exception:
            result = ProviderResult(outcome="result_unknown", code="provider_interrupted")
        query_result = None
        if claimed.verification_contract is not None:
            query_result = self._readback(claimed)
        return self.observe(
            claimed.id, expected_revision=claimed.revision, result=result, query_result=query_result
        )

    def _readback(self, claimed: ContractTestRun) -> ProviderResult:
        try:
            with self.repository.transaction():
                current = self.repository.get(claimed.id)
                if current.state != "dispatching" or current.revision != claimed.revision:
                    return ProviderResult(
                        outcome="failure", code="candidate_verification_interrupted"
                    )
                try:
                    self._admit(current)
                except (CapabilityError, AccessDeniedError):
                    return ProviderResult(outcome="failure", code="candidate_verification_denied")
                query = current.verification_contract
                assert query is not None
                inputs = verification_inputs(current.id, current.input, current.contract, query)
                provider = self.providers.resolve(query)
            result = provider.execute(
                query,
                ProviderRequest(
                    invocation_id=claimed.id,
                    trace_id=claimed.trace_id,
                    idempotency_key="verify-test." + str(claimed.id),
                    input=inputs,
                ),
            )
            if result.outcome == "response":
                validate_payload(query.output_schema, result.output)
            return result
        except Exception:
            return ProviderResult(outcome="failure", code="candidate_verification_unavailable")

    def observe(
        self,
        run_id: UUID,
        *,
        expected_revision: int,
        result: ProviderResult,
        query_result: ProviderResult | None = None,
    ) -> ContractTestRun:
        """Trusted provider observation seam, never a caller-supplied HTTP success assertion."""
        result = ProviderResult.model_validate(result.model_dump(mode="json"))
        claimed = self.repository.get(run_id)
        state: TestState = "result_unknown" if claimed.contract.kind == "Action" else "failed"
        verified_output: dict[str, JsonValue] | None = None
        if claimed.verification_contract is not None:
            result = query_result or ProviderResult(
                outcome="failure", code="candidate_verification_missing"
            )
            result = ProviderResult.model_validate(result.model_dump(mode="json"))
            try:
                verified_output = verification_output(
                    claimed.id, claimed.contract, claimed.verification_contract, result
                )
                if verified_output is not None:
                    state = "passed"
            except CapabilityError:
                result = ProviderResult(outcome="failure", code="candidate_verification_invalid")
        elif result.outcome == "response":
            try:
                validate_payload(claimed.contract.output_schema, result.output)
                predicate = claimed.contract.verification
                if predicate is None and claimed.contract.kind == "Query":
                    state = "passed"
                elif predicate is not None and predicate.query is None:
                    current: JsonValue = result.output
                    for part in predicate.field_path:
                        current = current.get(part) if isinstance(current, dict) else None
                    if type(current) is type(predicate.expected) and current == predicate.expected:
                        state = "passed"
            except CapabilityError:
                result = ProviderResult(outcome="failure", code="invalid_output")
        with self.repository.transaction():
            run = self.repository.get(run_id)
            if run.state != "dispatching" or run.revision != expected_revision:
                self.repository.record_late(run, result)
                return run
            if run.verification_contract is not None:
                try:
                    self._admit(run)
                except (CapabilityError, AccessDeniedError):
                    state, verified_output = "result_unknown", None
            return self._transition(
                run,
                state,
                result,
                output=(verified_output or {}) if run.verification_contract is not None else None,
            )

    def recover(
        self, run_id: UUID, *, actor: Subject, expected_revision: int, trace_id: UUID
    ) -> ContractTestRun:
        error: CapabilityError | AccessDeniedError | None = None
        result: ContractTestRun | None = None
        with self.repository.transaction():
            run = self.repository.get(run_id)
            try:
                self.authority.require_catalog(run.capability, actor, "test", "TEST", trace_id)
                if run.state != "dispatching" or run.revision != expected_revision:
                    raise CapabilityConflict("test_recovery_conflict")
                result = self._transition(
                    run,
                    "result_unknown",
                    ProviderResult(
                        outcome="result_unknown",
                        code="test_interrupted",
                    ),
                )
            except (CapabilityError, AccessDeniedError) as denied:
                error = denied
        if error is not None:
            raise error
        assert result is not None
        return result

    def attach(self, run_id: UUID, *, actor: Subject, trace_id: UUID) -> Capability:
        error: CapabilityError | AccessDeniedError | None = None
        result: Capability | None = None
        with self.repository.transaction():
            run = self.repository.get(run_id)
            try:
                self.authority.require_catalog(run.capability, actor, "test", "TEST", trace_id)
                self._admit(run)
                registry = CapabilityRegistry(self.registry.repository, CompletedTest(run))
                result = registry.test(
                    run.capability.capability_id,
                    run.capability.version,
                    actor_id=actor.id,
                    trace_id=trace_id,
                )
            except (CapabilityError, AccessDeniedError) as denied:
                error = denied
        if error is not None:
            raise error
        assert result is not None
        return result

    def publish(
        self, reference: CapabilityReference, *, actor: Subject, trace_id: UUID
    ) -> Capability:
        error: CapabilityError | AccessDeniedError | None = None
        result: Capability | None = None
        with self.repository.transaction():
            value = self.registry.get(reference.capability_id, reference.version)
            try:
                self.authority.require_catalog(reference, actor, "publish", "TEST", trace_id)
                evidence = value.test_evidence
                if evidence is None or not evidence.evidence_ref.startswith("capability-test:"):
                    raise CapabilityConflict("durable_test_evidence_required")
                run = self.repository.get(
                    UUID(evidence.evidence_ref.removeprefix("capability-test:"))
                )
                if run.capability != reference or run.state != "passed":
                    raise CapabilityConflict("test_evidence_mismatch")
                if value.contract is None or run.contract.digest() != value.contract.digest():
                    raise CapabilityConflict("test_contract_changed")
                if (
                    self._verification_query(run.contract, run.actor, trace_id, authorize=False)
                    != run.verification_contract
                ):
                    raise CapabilityConflict("candidate_verification_contract_changed")
                self.authority.require_test_egress(run.contract)
                self.providers.resolve(run.contract)
                if run.contract.kind == "Event":
                    self._event_verifier(run.contract)
                result = self.registry.publish(
                    reference.capability_id, reference.version, actor_id=actor.id, trace_id=trace_id
                )
            except (CapabilityError, AccessDeniedError) as denied:
                error = denied
        if error is not None:
            raise error
        assert result is not None
        return result

    def _transition(
        self,
        run: ContractTestRun,
        state: TestState,
        observation: ProviderResult | None = None,
        *,
        output: dict[str, JsonValue] | None = None,
    ) -> ContractTestRun:
        return self.repository.save(
            run.model_copy(
                update={
                    "revision": run.revision + 1,
                    "state": state,
                    "updated_at": datetime.now(UTC),
                    "observation": observation,
                    "output": output
                    if output is not None
                    else (observation.output if observation else {}),
                }
            ),
            run.revision,
        )
