"""Cross-tenant reference guard: a resource may only reference resources of its own tenant."""

from collections.abc import Collection, Mapping
from typing import Protocol
from uuid import UUID

from .authorization.errors import CrossTenantReferenceError

# Reference kinds the guard understands (the Postgres port maps each to its owning table).
KINDS = frozenset(
    {
        "data_source",
        "dataset",
        "enterprise_capability",
        "service_identity",
        "knowledge_asset",
        "plugin_manifest",
        "notification_channel",
        "data_egress_policy",
        "business",
        "publication",
        "agent",
        "organization_unit",
        "data_space",
    }
)


class ReferenceTenants(Protocol):
    def tenants_of(self, kind: str, ids: Collection[UUID]) -> dict[UUID, UUID | None]:
        """Tenant per existing id; None = platform-shared. Missing rows are simply absent."""
        ...

    def person_tenants(self, user_id: UUID) -> tuple[UUID, ...]: ...

    def holds_all_tenants(self, user_id: UUID) -> bool:
        """Installation administrators span every tenant (AuthorizationService rule)."""
        ...


def require_same_tenant(owner: UUID | None, references: Mapping[UUID, UUID | None]) -> None:
    """Raise when any existing reference belongs to another tenant (None is shared)."""
    if owner is None:
        return
    for tenant in references.values():
        if tenant is not None and tenant != owner:
            raise CrossTenantReferenceError()


def require_persons_in_tenant(
    owner: UUID | None, persons: Collection[UUID], tenants: ReferenceTenants
) -> None:
    """Every person must hold a live membership in the owner's tenant."""
    if owner is None:
        return
    for person in persons:
        if owner not in tenants.person_tenants(person) and not tenants.holds_all_tenants(person):
            raise CrossTenantReferenceError()


class Guard:
    """Convenience wrapper binding a tenant owner to the reference port."""

    def __init__(self, tenants: ReferenceTenants) -> None:
        self.tenants = tenants

    def check(self, owner: UUID | None, kind: str, ids: Collection[UUID]) -> None:
        if ids:
            require_same_tenant(owner, self.tenants.tenants_of(kind, ids))

    def persons(self, owner: UUID | None, persons: Collection[UUID]) -> None:
        require_persons_in_tenant(owner, persons, self.tenants)
