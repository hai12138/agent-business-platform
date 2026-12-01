"""Current dependency availability for exact, already-published Business bindings.

This trusted application seam is neither a catalog API nor an authorization grant. The
owning service loads the stored Frozen Business Version and holds its platform transaction;
Human Business, S3, machine-execution and egress authority remain independent checks.
"""

import re
from dataclasses import dataclass
from typing import Any, Protocol
from uuid import UUID

from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import CapabilityDeclaration, ResourceKind
from agent_platform_api.business.plugin_qualification import PluginQualificationPort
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
from agent_platform_api.business.tenant_references import check_blueprint
from agent_platform_api.business.version import BusinessVersion, snapshot_hash
from agent_platform_api.capability.contracts import CapabilityReference
from agent_platform_api.capability.egress import EgressPolicy
from agent_platform_api.capability.errors import CapabilityError
from agent_platform_api.capability.runtime import ProviderFactory
from agent_platform_api.capability.service import CapabilityRegistry
from agent_platform_api.capability.testing import ContractTestRepository
from agent_platform_api.events.context import current_event_context
from agent_platform_api.notification_channels.domain import ChannelError
from agent_platform_api.plugins.domain import PluginError
from agent_platform_api.tenancy_references import Guard

from .errors import PublicationError


class EgressPolicies(Protocol):
    def policies(self) -> tuple[EgressPolicy, ...]: ...


class FrozenEgressCatalog:
    """Trusted exact egress reads for a Frozen snapshot; never a subject permission check.

    Only `ResourceKind.EGRESS` is answered here, and only for current, enabled TEST policies
    that apply to this Business (platform scope, or its own Business scope). There is no
    discovery. Every other kind is delegated unchanged.
    """

    def __init__(self, base: ResourceCatalog, egress: EgressPolicies, business_id: UUID) -> None:
        self.base, self.egress, self.business_id = base, egress, business_id

    def search(self, kind: ResourceKind, query: str) -> tuple[RegistryResource, ...]:
        return () if kind == ResourceKind.EGRESS else self.base.search(kind, query)

    def _current(self, resource_id: UUID) -> RegistryResource | None:
        for policy in self.egress.policies():
            if policy.id != resource_id:
                continue
            if (
                policy.environment != "TEST"
                or not policy.enabled
                or policy.scope == "deployment"
                or (policy.scope == "business" and policy.business_id != self.business_id)
            ):
                return None
            return RegistryResource(
                id=policy.id,
                kind=ResourceKind.EGRESS,
                name="出域策略 " + str(policy.id),
                version=str(policy.revision),
            )
        return None

    def get(self, kind: ResourceKind, resource_id: UUID) -> RegistryResource | None:
        return (
            self._current(resource_id)
            if kind == ResourceKind.EGRESS
            else self.base.get(kind, resource_id)
        )

    def get_version(
        self, kind: ResourceKind, resource_id: UUID, version: str
    ) -> RegistryResource | None:
        if kind == ResourceKind.EGRESS:
            value = self._current(resource_id)
            if value is None:
                return None
            # A platform-scope policy is followed by id; the reference version is authoring
            # evidence only and the decision always uses the current revision.
            platform = any(
                p.id == resource_id and p.scope == "platform" for p in self.egress.policies()
            )
            return (
                value.model_copy(update={"version": version})
                if platform
                else (value if value.version == version else None)
            )
        if isinstance(self.base, VersionedResourceCatalog):
            return self.base.get_version(kind, resource_id, version)
        value = self.base.get(kind, resource_id)
        return value if value is not None and value.version == version else None


class PublishedReader(Protocol):
    def published(self, identity: UUID, version: int) -> Any: ...


@dataclass(frozen=True)
class PublishedResources:
    """Trusted exact reads of published Plugin Manifest and Channel versions.

    Like egress, these answer only whether an exact published version exists and is not
    disabled; they never consult the publisher's catalog visibility.
    """

    plugins: PublishedReader
    channels: PublishedReader


class RuntimeDependencyValidator:
    def __init__(
        self,
        base: ResourceCatalog,
        *,
        policies: BusinessPolicyResolution | None = None,
        registry: CapabilityRegistry | None = None,
        tests: ContractTestRepository | None = None,
        providers: ProviderFactory | None = None,
        egress: EgressPolicies | None = None,
        published: PublishedResources | None = None,
        references: Guard | None = None,
    ) -> None:
        self.references = references
        self.policies = policies
        self.egress = egress
        self._runtime = _RuntimeCatalog(base, registry, tests, providers, published)
        self.resolver = ResourceResolver(self._runtime)

    @property
    def published(self) -> PublishedResources | None:
        return self._runtime.published

    @published.setter
    def published(self, value: PublishedResources | None) -> None:
        self._runtime.published = value

    def frozen_resolver(self, version: BusinessVersion) -> ResourceResolver:
        """Egress dependencies resolve by exact trusted reads; unset egress fails closed."""
        if self.egress is None:
            return self.resolver
        return ResourceResolver(
            FrozenEgressCatalog(self.resolver.catalog, self.egress, version.business_id)
        )

    def require(
        self,
        version: BusinessVersion,
        plugin_qualification: PluginQualificationPort | None = None,
    ) -> None:
        """Require current exact dependencies, never the publisher's identity or permissions.

        Plugin-runtime (schema 5) versions also require the installed plugin profile to
        qualify, exactly as Business readiness and runtime deployment do.
        """
        if snapshot_hash(version.model_dump(mode="json")) != version.integrity_hash:
            raise PublicationError("authoritative_dependencies_required")
        if self.references is not None:
            owner = self.references.tenants.tenants_of("business", (version.business_id,)).get(
                version.business_id
            )
            check_blueprint(self.references, owner, version.blueprint)
        resolver = self.frozen_resolver(version)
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
        readiness = evaluate(version.blueprint, resolver, plugin_qualification)
        if not readiness.test_ready or readiness.evidence_origin != "authoritative":
            raise PublicationError("authoritative_dependencies_required")


class _RuntimeCatalog:
    def __init__(
        self,
        base: ResourceCatalog,
        registry: CapabilityRegistry | None,
        tests: ContractTestRepository | None,
        providers: ProviderFactory | None,
        published: PublishedResources | None = None,
    ) -> None:
        self.base, self.registry, self.tests, self.providers = base, registry, tests, providers
        self.published = published

    def search(self, kind: ResourceKind, query: str) -> tuple[RegistryResource, ...]:
        return ()  # No discovery or authoring visibility is exposed by this seam.

    def get(self, kind: ResourceKind, resource_id: UUID) -> RegistryResource | None:
        if kind not in (ResourceKind.ROLE, ResourceKind.SERVICE, ResourceKind.KNOWLEDGE):
            return None  # Unimplemented registries cannot supply runtime authority.
        return self.base.get(kind, resource_id)

    def _published(
        self, kind: ResourceKind, resource_id: UUID, version: str
    ) -> RegistryResource | None:
        if self.published is None or re.fullmatch(r"[1-9][0-9]{0,9}", version) is None:
            return None
        reader = self.published.plugins if kind == ResourceKind.PLUGIN else self.published.channels
        try:
            value = reader.published(resource_id, int(version))
        except (PluginError, ChannelError):
            return None
        return RegistryResource(
            id=value.id,
            kind=kind,
            name=value.configuration.name,
            version=str(value.version),
            usable=not value.disabled,
            published=True,
            validity_verified=False,
            access_verified=False,
            contract_digest=value.configuration_digest,
        )

    def get_version(
        self, kind: ResourceKind, resource_id: UUID, version: str
    ) -> RegistryResource | None:
        if kind in (ResourceKind.PLUGIN, ResourceKind.CHANNEL):
            return self._published(kind, resource_id, version)
        if kind != ResourceKind.CAPABILITY:
            value = (
                self.base.get_version(kind, resource_id, version)
                if (
                    kind == ResourceKind.KNOWLEDGE
                    and isinstance(self.base, VersionedResourceCatalog)
                )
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
