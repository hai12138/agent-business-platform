from typing import Literal, Protocol, runtime_checkable
from uuid import UUID

from pydantic import Field

from .domain import Definition, ResourceKind


class RegistryResource(Definition):
    id: UUID
    kind: ResourceKind
    name: str
    version: str = Field(min_length=1)
    usable: bool = True
    published: bool = False
    coverage: tuple[str, ...] = ()
    validity_verified: bool = False
    access_verified: bool = False
    evidence_origin: Literal["authoritative", "synthetic"] = "authoritative"
    contract_digest: str | None = Field(default=None, exclude_if=lambda value: value is None)


class ResourceCatalog(Protocol):
    """Read-only authoritative adapter; no create/assign/execute operation exists."""

    def search(self, kind: ResourceKind, query: str) -> tuple[RegistryResource, ...]: ...
    def get(self, kind: ResourceKind, resource_id: UUID) -> RegistryResource | None: ...


@runtime_checkable
class VersionedResourceCatalog(Protocol):
    def get_version(
        self, kind: ResourceKind, resource_id: UUID, version: str
    ) -> RegistryResource | None: ...


class Resolution(Definition):
    state: Literal[
        "existing_resource",
        "candidate",
        "binding_proposal",
        "missing_dependency",
        "ambiguous_candidate",
        "confirmed_binding",
    ]
    candidates: tuple[RegistryResource, ...] = ()
    resource: RegistryResource | None = None


class ResourceResolver:
    def __init__(self, catalog: ResourceCatalog) -> None:
        self.catalog = catalog

    def search(self, kind: ResourceKind, query: str) -> Resolution:
        candidates = tuple(r for r in self.catalog.search(kind, query) if r.usable)
        if not candidates:
            return Resolution(state="missing_dependency")
        return Resolution(
            state="candidate" if len(candidates) == 1 else "ambiguous_candidate",
            candidates=candidates,
        )

    def confirm(self, kind: ResourceKind, resource_id: UUID, version: str) -> Resolution:
        resource = (
            self.catalog.get_version(kind, resource_id, version)
            if isinstance(self.catalog, VersionedResourceCatalog)
            else self.catalog.get(kind, resource_id)
        )
        if resource is None or not resource.usable or resource.version != version:
            return Resolution(state="missing_dependency")
        return Resolution(state="confirmed_binding", resource=resource)

    def existing(self, kind: ResourceKind, resource_id: UUID) -> Resolution:
        resource = self.catalog.get(kind, resource_id)
        if resource is None or not resource.usable:
            return Resolution(state="missing_dependency")
        return Resolution(state="existing_resource", resource=resource)

    def propose_binding(self, kind: ResourceKind, resource_id: UUID, version: str) -> Resolution:
        resolved = self.confirm(kind, resource_id, version)
        if resolved.resource is None:
            return resolved
        return Resolution(state="binding_proposal", resource=resolved.resource)


class UnavailableResourceCatalog:
    """Explicit fail-closed default, never a preview fallback."""

    def search(self, kind: ResourceKind, query: str) -> tuple[RegistryResource, ...]:
        return ()

    def get(self, kind: ResourceKind, resource_id: UUID) -> RegistryResource | None:
        return None


class StaticResourceCatalog:
    """Explicit synthetic external-system adapter for contract/acceptance tests only.

    Never composed into the production API. Every returned resource is labelled synthetic.
    """

    def __init__(self, resources: tuple[RegistryResource, ...]) -> None:
        self.resources = tuple(
            r.model_copy(update={"evidence_origin": "synthetic"}) for r in resources
        )

    def search(self, kind: ResourceKind, query: str) -> tuple[RegistryResource, ...]:
        return tuple(
            r for r in self.resources if r.kind == kind and query.casefold() in r.name.casefold()
        )

    def get(self, kind: ResourceKind, resource_id: UUID) -> RegistryResource | None:
        return next((r for r in self.resources if (r.kind, r.id) == (kind, resource_id)), None)

    def get_version(
        self, kind: ResourceKind, resource_id: UUID, version: str
    ) -> RegistryResource | None:
        return next(
            (
                r
                for r in self.resources
                if (r.kind, r.id, r.version) == (kind, resource_id, version)
            ),
            None,
        )
