"""Read-only S4 resources for authoring; visibility is not machine execution authority."""

from uuid import UUID

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import ResourceKind
from agent_platform_api.business.resources import (
    RegistryResource,
    ResourceCatalog,
    VersionedResourceCatalog,
)
from agent_platform_api.events.context import current_event_context

from .authorization import CapabilityAuthorization
from .contracts import CapabilityReference
from .errors import CapabilityError
from .runtime import ProviderFactory
from .service import CapabilityRegistry
from .testing import ContractTestRepository


class EnterpriseResourceCatalog:
    def __init__(
        self,
        base: ResourceCatalog,
        registry: CapabilityRegistry,
        tests: ContractTestRepository,
        authority: CapabilityAuthorization,
        providers: ProviderFactory,
    ) -> None:
        self.base, self.registry, self.tests = base, registry, tests
        self.authority, self.providers = authority, providers

    def search(self, kind: ResourceKind, query: str) -> tuple[RegistryResource, ...]:
        if kind != ResourceKind.CAPABILITY:
            return self.base.search(kind, query)
        return tuple(
            resource
            for value in self.registry.list()
            if query.casefold() in value.name.casefold()
            if (resource := self.get_version(kind, value.id, str(value.version))) is not None
        )

    def get(self, kind: ResourceKind, resource_id: UUID) -> RegistryResource | None:
        if kind != ResourceKind.CAPABILITY:
            return self.base.get(kind, resource_id)
        matches = [
            resource
            for value in self.registry.versions(resource_id)
            if (resource := self.get_version(kind, value.id, str(value.version))) is not None
        ]
        return max(matches, key=lambda value: int(value.version)) if matches else None

    def get_version(
        self, kind: ResourceKind, resource_id: UUID, version: str
    ) -> RegistryResource | None:
        if kind != ResourceKind.CAPABILITY:
            if isinstance(self.base, VersionedResourceCatalog):
                return self.base.get_version(kind, resource_id, version)
            resource = self.base.get(kind, resource_id)
            return resource if resource and resource.version == version else None
        context = current_event_context()
        if context is None or context.actor_kind != "human":
            return None
        try:
            number = int(version)
            if str(number) != version or number < 1:
                return None
            value = self.registry.resolve(resource_id, number, for_binding=True)
            reference = CapabilityReference(capability_id=resource_id, version=number)
            self.authority.require_catalog(
                reference,
                Subject(context.actor_id, SubjectKind.HUMAN),
                "read",
                "TEST",
                context.trace_id,
            )
            if value.contract is None or value.test_evidence is None:
                return None
            evidence = value.test_evidence
            if not evidence.passed or not evidence.evidence_ref.startswith("capability-test:"):
                return None
            run = self.tests.get(UUID(evidence.evidence_ref.removeprefix("capability-test:")))
            if (
                run.state != "passed"
                or run.capability != reference
                or (
                    run.contract.digest() != value.contract.digest()
                    or evidence.contract_digest != value.contract.digest()
                )
            ):
                return None
            self.providers.resolve(value.contract)
            return RegistryResource(
                id=value.id,
                kind=kind,
                name=value.name,
                version=str(value.version),
                usable=True,
                published=True,
                validity_verified=True,
                access_verified=True,
                contract_digest=value.contract.digest(),
            )
        except (CapabilityError, AccessDeniedError, ValueError):
            return None
