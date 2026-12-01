from datetime import UTC, datetime
from uuid import UUID, uuid4

from .contracts import CapabilityContract
from .domain import Capability, CapabilityEvent, CapabilityKind, CapabilityState, TestEvidence
from .errors import CapabilityConflict, CapabilityNotFound
from .ports import ContractTestPort
from .repository import CapabilityRepository


class CapabilityRegistry:
    """Trusted application service; authentication/authorization belongs to its entry facade."""

    def __init__(
        self, repository: CapabilityRepository, test_provider: ContractTestPort | None = None
    ) -> None:
        self.repository = repository
        self.test_provider = test_provider

    def detect(
        self,
        *,
        name: str,
        kind: CapabilityKind,
        source_id: UUID,
        actor_id: UUID,
        trace_id: UUID,
        identifier: UUID | None = None,
    ) -> Capability:
        now = datetime.now(UTC)
        value = Capability(
            id=identifier or uuid4(),
            version=1,
            revision=1,
            name=name,
            kind=kind,
            source_id=source_id,
            state=CapabilityState.DETECTED,
            created_at=now,
            updated_at=now,
        )
        event = CapabilityEvent(
            id=uuid4(),
            capability_id=value.id,
            version=value.version,
            operation="detected",
            actor_id=actor_id,
            trace_id=trace_id,
            occurred_at=now,
        )
        if identifier is None:
            return self.repository.save(value, event, None)

        def existing() -> Capability:
            saved = self.repository.get(identifier, 1)
            events = self.repository.events(identifier)
            if (saved.name, saved.kind, saved.source_id) != (name, kind, source_id) or not any(
                e.operation == "detected" and e.actor_id == actor_id for e in events
            ):
                raise CapabilityConflict("capability_creation_request_conflict")
            return saved

        try:
            return existing()
        except CapabilityNotFound:
            pass
        try:
            return self.repository.save(value, event, None)
        except CapabilityConflict:
            return existing()

    def get(self, capability_id: UUID, version: int = 1) -> Capability:
        return self.repository.get(capability_id, version)

    def versions(self, capability_id: UUID) -> tuple[Capability, ...]:
        return self.repository.versions(capability_id)

    def list(self) -> tuple[Capability, ...]:
        return self.repository.list()

    def resolve(
        self, capability_id: UUID, version: int, *, for_binding: bool = False
    ) -> Capability:
        value = self.get(capability_id, version)
        if for_binding and value.state is not CapabilityState.PUBLISHED:
            raise CapabilityConflict("binding_requires_published")
        if not value.invocable or value.contract is None:
            raise CapabilityConflict("capability_not_invocable")
        return value

    def revise(
        self, capability_id: UUID, version: int, *, actor_id: UUID, trace_id: UUID
    ) -> Capability:
        previous = self.get(capability_id, version)
        if previous.published_at is None:
            raise CapabilityConflict("published_version_required")
        versions = self.repository.versions(capability_id)
        if any(v.published_at is None for v in versions):
            raise CapabilityConflict("candidate_version_exists")
        now = datetime.now(UTC)
        value = previous.model_copy(
            update={
                "version": max(v.version for v in versions) + 1,
                "revision": 1,
                "state": CapabilityState.CANDIDATE,
                "test_evidence": None,
                "published_at": None,
                "created_at": now,
                "updated_at": now,
            }
        )
        event = CapabilityEvent(
            id=uuid4(),
            capability_id=value.id,
            version=value.version,
            operation="revised",
            actor_id=actor_id,
            trace_id=trace_id,
            occurred_at=now,
        )
        return self.repository.save(value, event, None)

    def disable(
        self, capability_id: UUID, version: int, *, actor_id: UUID, trace_id: UUID
    ) -> Capability:
        value = self.resolve(capability_id, version)
        return self._save(
            value,
            value.model_copy(update={"state": CapabilityState.DISABLED}),
            "disabled",
            actor_id,
            trace_id,
        )

    def deprecate(
        self, capability_id: UUID, version: int, *, actor_id: UUID, trace_id: UUID
    ) -> Capability:
        value = self.resolve(capability_id, version, for_binding=True)
        return self._save(
            value,
            value.model_copy(update={"state": CapabilityState.DEPRECATED}),
            "deprecated",
            actor_id,
            trace_id,
        )

    def _save(
        self,
        previous: Capability,
        next_value: Capability,
        operation: str,
        actor_id: UUID,
        trace_id: UUID,
    ) -> Capability:
        now = datetime.now(UTC)
        value = next_value.model_copy(update={"revision": previous.revision + 1, "updated_at": now})
        event = CapabilityEvent(
            id=uuid4(),
            capability_id=value.id,
            version=value.version,
            operation=operation,
            actor_id=actor_id,
            trace_id=trace_id,
            occurred_at=now,
        )
        return self.repository.save(value, event, previous.revision)

    def configure(
        self,
        capability_id: UUID,
        version: int,
        contract: CapabilityContract,
        *,
        actor_id: UUID,
        trace_id: UUID,
    ) -> Capability:
        value = self.get(capability_id, version)
        if value.published_at is not None:
            raise CapabilityConflict("published_contract_immutable")
        # Revalidate even trusted Python objects; model_copy must not bypass the public contract.
        contract = CapabilityContract.model_validate(contract.model_dump(mode="json"))
        if contract.kind != value.kind or contract.provider.source_id != value.source_id:
            raise CapabilityConflict("contract_identity_mismatch")
        next_value = value.model_copy(
            update={
                "contract": contract,
                "contract_digest": contract.digest(),
                "state": CapabilityState.CANDIDATE,
                "test_evidence": None,
            }
        )
        return self._save(value, next_value, "configured", actor_id, trace_id)

    def review(
        self, capability_id: UUID, version: int, *, actor_id: UUID, trace_id: UUID
    ) -> Capability:
        value = self.get(capability_id, version)
        if value.state is not CapabilityState.CANDIDATE or value.contract is None:
            raise CapabilityConflict("candidate_required")
        return self._save(
            value,
            value.model_copy(update={"state": CapabilityState.REVIEW}),
            "reviewed",
            actor_id,
            trace_id,
        )

    def test(
        self, capability_id: UUID, version: int, *, actor_id: UUID, trace_id: UUID
    ) -> Capability:
        value = self.get(capability_id, version)
        if value.state not in (CapabilityState.REVIEW, CapabilityState.TEST) or not value.contract:
            raise CapabilityConflict("review_required")
        if self.test_provider is None:
            raise CapabilityConflict("test_provider_unavailable")
        result = self.test_provider.test(value.contract.model_copy(deep=True))
        evidence = TestEvidence(
            passed=result.passed,
            code=result.code,
            evidence_ref=result.evidence_ref,
            contract_digest=value.contract.digest(),
            tested_at=datetime.now(UTC),
        )
        return self._save(
            value,
            value.model_copy(
                update={
                    "state": CapabilityState.TEST,
                    "test_evidence": evidence,
                }
            ),
            "tested",
            actor_id,
            trace_id,
        )

    def publish(
        self, capability_id: UUID, version: int, *, actor_id: UUID, trace_id: UUID
    ) -> Capability:
        value = self.get(capability_id, version)
        evidence = value.test_evidence
        if (
            value.state is not CapabilityState.TEST
            or not evidence
            or not evidence.passed
            or not value.contract
            or evidence.contract_digest != value.contract.digest()
        ):
            raise CapabilityConflict("review_and_test_required")
        return self._save(
            value,
            value.model_copy(
                update={
                    "state": CapabilityState.PUBLISHED,
                    "published_at": datetime.now(UTC),
                }
            ),
            "published",
            actor_id,
            trace_id,
        )
