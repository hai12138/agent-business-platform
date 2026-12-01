"""Tenant (root organization) ownership: resolver port, shared-type sets and the request view."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Literal, Protocol
from uuid import UUID

from .domain import ResourceFacts
from .errors import TenantSelectionRequiredError

Unresolved = Literal["unresolved"]
UNRESOLVED: Unresolved = "unresolved"

PLATFORM_SHARED = frozenset(
    {
        "model_registry",
        "model_policy",
        "model_credential",
        "permission_policy",
        "platform_role",
        "business_role",
        "platform_role_assignment",
        "business_role_assignment",
        "audit_event",
        "runtime_observation",
        "identity_provider",
        "menu_models",
        "installation_admin",
        "platform_user",
        "platform_user_profile",
        "identity_binding",
    }
)

STRUCTURE_WRITE_TYPES = frozenset(
    {
        "platform_user",
        "platform_user_profile",
        "identity_binding",
        "organization",
        "organization_unit",
        "organization_membership",
        "external_organization_binding",
    }
)

READ_ACTIONS = frozenset({"read", "query", "discover", "list"})


class TenantResolver(Protocol):
    def tenant_of(self, resource: ResourceFacts) -> UUID | None | Unresolved:
        """None: shared / not tenant-owned / creation. UNRESOLVED: owned type, row not found."""
        ...

    def person_tenants(self, user_id: UUID) -> tuple[UUID, ...]: ...


@dataclass(frozen=True)
class TenantView:
    """Tenants visible to the current request; `allowed` None means every tenant."""

    allowed: frozenset[UUID] | None
    selected: UUID | None = None
    sole: UUID | None = None  # the only enabled root organization, when there is exactly one


_view: ContextVar[TenantView | None] = ContextVar("tenant_view", default=None)


def current_view() -> TenantView | None:
    return _view.get()


def view_filter() -> frozenset[UUID] | None:
    """Tenant ids a list may show: None = no filter (also outside a request)."""
    view = _view.get()
    if view is None:
        return None
    if view.selected is not None:
        return frozenset({view.selected})
    return view.allowed


@contextmanager
def tenant_view(view: TenantView | None) -> Iterator[None]:
    """Enter a request tenant view; None leaves the surrounding view untouched."""
    if view is None:
        yield
        return
    token = _view.set(view)
    try:
        yield
    finally:
        _view.reset(token)


def view_ids() -> list[UUID] | None:
    """`view_filter()` as a SQL array parameter (`%s::uuid[] IS NULL OR tenant_id = ANY(%s)`)."""
    allowed = view_filter()
    return None if allowed is None else sorted(allowed)


_catalog_tenant: ContextVar[UUID | None] = ContextVar("catalog_tenant", default=None)


@contextmanager
def catalog_tenant(tenant: UUID | None) -> Iterator[None]:
    """Restrict modeling resource pickers to one Business's tenant (not the request view)."""
    token = _catalog_tenant.set(tenant)
    try:
        yield
    finally:
        _catalog_tenant.reset(token)


def current_catalog_tenant() -> UUID | None:
    return _catalog_tenant.get()


def creation_tenant(explicit: UUID | None = None) -> UUID:
    """Tenant for a NEW root resource: explicit, selected, the caller's only tenant, or the
    platform's only tenant (all-tenant view). Otherwise the caller must choose one."""
    if explicit is not None:
        return explicit
    view = _view.get()
    if view is None:
        raise TenantSelectionRequiredError()
    if view.selected is not None:
        return view.selected
    if view.allowed is not None:
        if len(view.allowed) == 1:
            return next(iter(view.allowed))
        raise TenantSelectionRequiredError()
    if view.sole is not None:
        return view.sole
    raise TenantSelectionRequiredError()
