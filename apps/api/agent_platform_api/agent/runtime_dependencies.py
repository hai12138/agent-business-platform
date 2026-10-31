"""Current dependency availability for exact, already-published Business bindings.

This trusted application seam is neither a catalog API nor an authorization grant. The
owning service loads the stored Frozen Business Version and holds its platform transaction;
Human Business, S3, machine-execution and egress authority remain independent checks.
"""

from uuid import UUID

from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import CapabilityDeclaration, ResourceKind
from agent_platform_api.business.policy_resolution import (
    BusinessPolicyResolution,
    FrozenPolicyCatalog,
    policy_references,
)
from agent_platform_api.business.readiness import evaluate
from agent_platform_api.business.resources import (
    RegistryResource,
    ResourceCatalog,
    ResourceResolver,
    VersionedResourceCatalog,
)
from agent_platform_api.business.version import BusinessVersion, snapshot_hash
from agent_platform_api.capability.contracts import CapabilityReference
from agent_platform_api.capability.errors import CapabilityError
from agent_platform_api.capability.runtime import ProviderFactory
from agent_platform_api.capability.service import CapabilityRegistry
from agent_platform_api.capability.testing import ContractTestRepository
from agent_platform_api.events.context import current_event_context

from .errors import PublicationError


class RuntimeDependencyValidator:
    def __init__(
        self,
        base: ResourceCatalog,
        *,
        policies: BusinessPolicyResolution | None = None,
        registry: CapabilityRegistry | None = None,
        tests: ContractTestRepository | None = None,
        providers: ProviderFactory | None = None,
    ) -> None:
        self.policies = policies
        self.resolver = ResourceResolver(_RuntimeCatalog(base, registry, tests, providers))

    def require(self, version: BusinessVersion) -> None:
        """Require current exact dependencies, never the publisher's identity or permissions."""
        if snapshot_hash(version.model_dump(mode="json")) != version.integrity_hash:
            raise PublicationError("authoritative_dependencies_required")
        resolver = self.resolver
        if policy_references(version.blueprint):
            if self.policies is None:
                raise PublicationError("authoritative_dependencies_required")
            try:
                resolver = ResourceResolver(
                    FrozenPolicyCatalog(resolver.catalog, self.policies, version)
                )
            except ValueError as error:
                context = current_event_context()
                if context is not None and context.actor_kind == "human":
                    for capability in version.blueprint.capabilities:
                        if isinstance(capability, CapabilityDeclaration):
                            self.policies.audit(
                                version,
                                capability,
                                actor_id=context.actor_id,
                                trace_id=context.trace_id,
                                allowed=False,
                                code="policy_dependency_denied",
                            )
                raise PublicationError("authoritative_dependencies_required") from error
        readiness = evaluate(version.blueprint, resolver)
        if not readiness.test_ready or readiness.evidence_origin != "authoritative":
            raise PublicationError("authoritative_dependencies_required")


class _RuntimeCatalog:
    def __init__(
        self,
        base: ResourceCatalog,
        registry: CapabilityRegistry | None,
        tests: ContractTestRepository | None,
        providers: ProviderFactory | None,
    ) -> None:
        self.base, self.registry, self.tests, self.providers = base, registry, tests, providers

    def search(self, kind: ResourceKind, query: str) -> tuple[RegistryResource, ...]:
        return ()  # No discovery or authoring visibility is exposed by this seam.

    def get(self, kind: ResourceKind, resource_id: UUID) -> RegistryResource | None:
        if kind not in (ResourceKind.ROLE, ResourceKind.SERVICE, ResourceKind.KNOWLEDGE):
            return None  # Unimplemented registries cannot supply runtime authority.
        return self.base.get(kind, resource_id)

    def get_version(
        self, kind: ResourceKind, resource_id: UUID, version: str
    ) -> RegistryResource | None:
        if kind != ResourceKind.CAPABILITY:
            value = (
                self.base.get_version(kind, resource_id, version)
                if (kind == ResourceKind.KNOWLEDGE
                    and isinstance(self.base, VersionedResourceCatalog))
                else self.get(kind, resource_id)
            )
            return value if value and value.version == version else None
        if self.registry is None or self.tests is None or self.providers is None:
            return None
        try:
            number = int(version)
            if str(number) != version or number < 1:
                return None
            # Existing bindings retain Deprecated versions; Disabled always fails closed.
            capability = self.registry.resolve(resource_id, number)
            contract, evidence = capability.contract, capability.test_evidence
            if (
                contract is None
                or contract.environment != "TEST"
                or capability.published_at is None
                or evidence is None
                or not evidence.passed
                or not evidence.evidence_ref.startswith("capability-test:")
            ):
                return None
            run = self.tests.get(UUID(evidence.evidence_ref.removeprefix("capability-test:")))
            digest = contract.digest()
            if (
                run.state != "passed"
                or run.capability != CapabilityReference(capability_id=resource_id, version=number)
                or run.contract.digest() != digest
                or evidence.contract_digest != digest
                or capability.contract_digest != digest
            ):
                return None
            # The composed governed factory checks current source/binding/permit facts only.
            # It constructs a provider without resolving credentials or making provider I/O.
            self.providers.resolve(contract)
            return RegistryResource(
                id=resource_id,
                kind=kind,
                name=capability.name,
                version=version,
                published=True,
                validity_verified=True,
                # Readiness availability only, not Human/machine execution authorization.
                access_verified=True,
                contract_digest=digest,
            )
        except (CapabilityError, AccessDeniedError, ValueError):
            return None
