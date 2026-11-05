from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid4, uuid5

from pydantic import JsonValue

from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.integrations.registry import IntegrationRegistry

from .authorization import capability_resource_id
from .contracts import CapabilityContract, CapabilityReference
from .domain import Capability, CapabilityKind
from .errors import CapabilityConflict, CapabilityNotFound, CapabilityUnavailable
from .management import ManagementAuthorization
from .service import CapabilityRegistry
from .testing import ContractTesting, ContractTestRun

CatalogAction = Literal["review", "publish", "disable", "deprecate", "revise"]


class CapabilityApplication:
    """Authenticated catalog intents; no Provider or Workflow writes inside an HTTP transaction."""

    def __init__(
        self,
        access: AccessApplication,
        registry: CapabilityRegistry,
        sources: IntegrationRegistry,
        testing: ContractTesting | None = None,
    ) -> None:
        self.access, self.registry, self.sources, self.testing = access, registry, sources, testing
        self.authority = ManagementAuthorization(access)

    def require(self, reference: CapabilityReference, action: str) -> None:
        self.authority.require(action, "enterprise_capability", capability_resource_id(reference))

    def tests(self) -> ContractTesting:
        if self.testing is None:
            raise CapabilityUnavailable("capability_testing_unavailable")
        return self.testing

    def detect(
        self, *, name: str, kind: CapabilityKind, source_id: UUID, request_id: UUID | None = None
    ) -> Capability:
        self.authority.require("create", "enterprise_capability", None)
        self.authority.require("read", "data_source", source_id)
        if not self.sources.source(source_id).enabled:
            raise CapabilityConflict("source_disabled")
        return self.registry.detect(
            name=name,
            kind=kind,
            source_id=source_id,
            actor_id=self.access.current_subject().id,
            trace_id=uuid4(),
            identifier=self._creation_id(request_id) if request_id is not None else None,
        )

    def _creation_id(self, request_id: UUID) -> UUID:
        return uuid5(
            self.access.current_subject().id, "enterprise-capability-create:" + str(request_id)
        )

    def creation_request(self, request_id: UUID) -> Capability:
        identifier = self._creation_id(request_id)
        return self.get(CapabilityReference(capability_id=identifier, version=1))

    def get(self, reference: CapabilityReference) -> Capability:
        self.require(reference, "read")
        return self.registry.get(reference.capability_id, reference.version)

    def list(self, limit: int, offset: int) -> tuple[Capability, ...]:
        if not 1 <= limit <= 100 or offset < 0:
            raise CapabilityConflict("invalid_page")
        self.authority.require_query("enterprise_capability")
        visible = tuple(
            value
            for value in self.registry.list()
            if self.authority.decision(
                "read",
                "enterprise_capability",
                capability_resource_id(
                    CapabilityReference(capability_id=value.id, version=value.version)
                ),
            ).allowed
        )
        return visible[offset : offset + limit]

    def configure(
        self,
        reference: CapabilityReference,
        expected_revision: int,
        contract: CapabilityContract,
    ) -> Capability:
        self.require(reference, "update")
        self._revision(reference, expected_revision)
        self.authority.require("read", "data_source", contract.provider.source_id)
        if contract.environment != "TEST":
            raise CapabilityConflict("execution_environment_not_enabled")
        return self.registry.configure(
            reference.capability_id,
            reference.version,
            contract,
            actor_id=self.access.current_subject().id,
            trace_id=uuid4(),
        )

    def transition(
        self,
        reference: CapabilityReference,
        action: CatalogAction,
        expected_revision: int,
    ) -> Capability:
        self.require(reference, "update" if action == "revise" else action)
        self._revision(reference, expected_revision)
        subject, trace = self.access.current_subject(), uuid4()
        if action == "publish":
            return self.tests().publish(reference, actor=subject, trace_id=trace)
        operation = {
            "review": self.registry.review,
            "disable": self.registry.disable,
            "deprecate": self.registry.deprecate,
            "revise": self.registry.revise,
        }[action]
        return operation(
            reference.capability_id, reference.version, actor_id=subject.id, trace_id=trace
        )

    def prepare_test(
        self,
        reference: CapabilityReference,
        inputs: dict[str, JsonValue],
        request_id: UUID,
    ) -> ContractTestRun:
        self.require(reference, "test")
        return self.tests().prepare(
            reference,
            inputs=inputs,
            actor=self.access.current_subject(),
            request_id=request_id,
            trace_id=uuid4(),
        )

    def test_result(self, run_id: UUID) -> ContractTestRun:
        run = self.tests().repository.get(run_id)
        self.require(run.capability, "read")
        return run

    def test_request(self, reference: CapabilityReference, request_id: UUID) -> ContractTestRun:
        """Recover the original actor's receipt without preparing or dispatching a test."""
        self.require(reference, "read")
        run = self.tests().repository.find(request_id)
        if run is None or run.capability != reference or run.actor != self.access.current_subject():
            raise CapabilityNotFound("capability_test_request_not_found")
        return run

    def attach(self, run_id: UUID) -> Capability:
        run = self.tests().repository.get(run_id)
        self.require(run.capability, "test")
        return self.tests().attach(run_id, actor=self.access.current_subject(), trace_id=uuid4())

    def test_event(
        self,
        run_id: UUID,
        body: bytes,
        timestamp: str,
        signature: str,
    ) -> ContractTestRun:
        run = self.tests().repository.get(run_id)
        self.require(run.capability, "test")
        return self.tests().test_event(
            run_id,
            actor=self.access.current_subject(),
            body=body,
            timestamp=timestamp,
            signature=signature,
            now_epoch=int(datetime.now(UTC).timestamp()),
            trace_id=uuid4(),
        )

    def _revision(self, reference: CapabilityReference, expected_revision: int) -> None:
        if (
            self.registry.get(reference.capability_id, reference.version).revision
            != expected_revision
        ):
            raise CapabilityConflict("capability_revision_conflict")
