"""Trusted exact policy constraints; never management authority or an execution grant."""

from dataclasses import dataclass
from uuid import UUID

from agent_platform_api.persistence.business_policy_repository import (
    PostgresBusinessPolicyRepository,
)
from agent_platform_api.persistence.business_resources import PostgresModelingResourceCatalog

from .domain import Blueprint, CapabilityDeclaration, ResourceKind, ResourceReference
from .errors import ModelingError
from .policy_definition import PolicyHead, PolicyReference, PolicyVersion
from .readiness import Dependency, references
from .resources import RegistryResource, ResourceCatalog
from .version import BusinessVersion, snapshot_hash


def policy_references(blueprint: Blueprint) -> tuple[Dependency, ...]:
    if blueprint.schema_version not in ("4", "5"):
        return ()
    return tuple(d for d in references(blueprint) if d.kind == ResourceKind.POLICY)


def unsupported_positions(blueprint: Blueprint) -> tuple[object, ...]:
    if blueprint.schema_version not in ("4", "5"):
        return ()
    return (
        (
            *blueprint.permission_policies,
            *((n.id, n.permission_policy) for n in blueprint.workflow.nodes if n.permission_policy),
        )
        if blueprint.workflow
        else tuple(blueprint.permission_policies)
    )


@dataclass(frozen=True)
class ResolvedPolicy:
    head: PolicyHead
    selected: PolicyVersion


class BusinessPolicyResolution:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        self.reader = PostgresBusinessPolicyRepository(dsn)
        self.roles = PostgresModelingResourceCatalog(dsn)

    def resolve(self, business_id: UUID, reference: ResourceReference) -> ResolvedPolicy:
        ref = PolicyReference.model_validate(reference.model_dump())
        head = self.reader.head(business_id, ref.resource_id)
        selected = self.reader.version(business_id, ref.resource_id, int(ref.version))
        if head is None or selected is None or not head.enabled:
            raise ModelingError("missing_dependency")
        for role in selected.definition.any_of_roles:
            current = self.roles.get(ResourceKind.ROLE, role.resource_id)
            if current is None or not current.usable or current.version != role.version:
                raise ModelingError("missing_dependency")
        return ResolvedPolicy(head, selected)

    def dependencies(self, business_id: UUID, blueprint: Blueprint) -> tuple[Dependency, ...]:
        if unsupported_positions(blueprint):
            raise ModelingError("unsupported_policy_consumer")
        direct = references(blueprint)
        extra: list[Dependency] = []
        for dep in policy_references(blueprint):
            selected = self.resolve(
                business_id, ResourceReference(resource_id=dep.resource_id, version=dep.version)
            ).selected
            extra.extend(
                Dependency(
                    kind=ResourceKind.ROLE,
                    resource_id=r.resource_id,
                    version=r.version,
                    path=f"{dep.path}/roles/{r.resource_id}",
                )
                for r in selected.definition.any_of_roles
            )
        for capability in blueprint.capabilities:
            if isinstance(capability, CapabilityDeclaration) and blueprint.schema_version in (
                "4",
                "5",
            ):
                selected = self.resolve(business_id, capability.authorization).selected
                if selected.definition.action != capability.kind.lower():
                    raise ModelingError("missing_dependency")
        return (*direct, *extra)

    def frozen(self, version: BusinessVersion) -> None:
        if snapshot_hash(
            version.model_dump(mode="json")
        ) != version.integrity_hash or version.dependencies != self.dependencies(
            version.business_id, version.blueprint
        ):
            raise ModelingError("missing_dependency")

    def audit(
        self,
        version: BusinessVersion,
        capability: CapabilityDeclaration,
        *,
        actor_id: UUID,
        trace_id: UUID,
        allowed: bool,
        code: str,
    ) -> None:
        from datetime import UTC, datetime
        from uuid import uuid4

        from agent_platform_api.persistence.business_policy_runtime_audit import append_policy_audit
        from agent_platform_api.persistence.connection import platform_connection

        from .policy_audit import PolicyRuntimeAudit, current_policy_admission

        ref = capability.authorization
        head = self.reader.head(version.business_id, ref.resource_id)
        selected = None
        if (
            ref.version.isdecimal()
            and str(int(ref.version)) == ref.version
            and 0 < int(ref.version) <= 2147483647
        ):
            selected = self.reader.version(version.business_id, ref.resource_id, int(ref.version))
        with platform_connection(self._dsn) as connection:
            authority = connection.execute(
                "SELECT policy_version FROM platform_access.state"
            ).fetchone()
            if authority is None:
                raise ModelingError("missing_dependency")
            command_id, phase = current_policy_admission()
            record = PolicyRuntimeAudit(
                id=uuid4(),
                actor_id=actor_id,
                business_id=version.business_id,
                business_version_id=version.id,
                capability_id=capability.id,
                policy_id=ref.resource_id,
                requested_version=ref.version,
                definition_version=selected.version if selected else None,
                head_etag=head.etag if head else None,
                authority_version=authority[0],
                command_id=command_id,
                phase=phase,
                decision="allow" if allowed else "deny",
                decision_code=code,
                trace_id=trace_id,
                observed_at=datetime.now(UTC),
            )
            append_policy_audit(self._dsn, record)

    def requirement(self, version: BusinessVersion, capability: CapabilityDeclaration):
        if (
            version.blueprint.schema_version not in ("4", "5")
            or capability not in version.blueprint.capabilities
        ):
            raise ModelingError("missing_dependency")
        self.frozen(version)
        return self.resolve(version.business_id, capability.authorization).selected.definition


class FrozenPolicyCatalog:
    """Bound to one verified Frozen snapshot, with no discovery or management reads."""

    def __init__(
        self, base: ResourceCatalog, policies: BusinessPolicyResolution, version: BusinessVersion
    ) -> None:
        policies.frozen(version)
        self.base, self.policies, self.version = base, policies, version

    def search(self, kind: ResourceKind, query: str) -> tuple[RegistryResource, ...]:
        return ()

    def get(self, kind: ResourceKind, resource_id: UUID) -> RegistryResource | None:
        return None if kind == ResourceKind.POLICY else self.base.get(kind, resource_id)

    def get_version(
        self, kind: ResourceKind, resource_id: UUID, version: str
    ) -> RegistryResource | None:
        if kind != ResourceKind.POLICY:
            from .resources import VersionedResourceCatalog

            if isinstance(self.base, VersionedResourceCatalog):
                return self.base.get_version(kind, resource_id, version)
            value = self.base.get(kind, resource_id)
            return value if value and value.version == version else None
        if not any(
            d.kind == kind and d.resource_id == resource_id and d.version == version
            for d in self.version.dependencies
        ):
            return None
        resolved = self.policies.resolve(
            self.version.business_id, ResourceReference(resource_id=resource_id, version=version)
        )
        return RegistryResource(
            id=resource_id, kind=kind, version=version, name=resolved.selected.definition.name
        )
