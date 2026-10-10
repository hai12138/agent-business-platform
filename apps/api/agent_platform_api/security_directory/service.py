from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from agent_platform_api.authorization.application import AccessApplication, Operation
from agent_platform_api.identity.domain import IdentityBinding, IdentityProvider
from agent_platform_api.organization.domain import Organization, OrganizationUnit

from .repository import SecurityDirectoryRepository


@dataclass(frozen=True, slots=True)
class Window:
    limit: int = 50
    offset: int = 0

    def __post_init__(self) -> None:
        if type(self.limit) is not int or not 1 <= self.limit <= 100:
            raise ValueError("invalid directory limit")
        if type(self.offset) is not int or not 0 <= self.offset <= 10_000:
            raise ValueError("invalid directory offset")


@dataclass(frozen=True, slots=True)
class Page[T]:
    items: tuple[T, ...]
    next_offset: int | None


class Identified(Protocol):
    @property
    def id(self) -> UUID: ...


class SecurityDirectory:
    """Runs inside AccessMiddleware's authenticated transaction and security latch.

    Parent permission is an additional gate, never child permission. Repository rows
    retain their actual IDs for per-resource decisions, including terminal history.
    """

    def __init__(self, access: AccessApplication, repository: SecurityDirectoryRepository) -> None:
        self.access, self.repository = access, repository

    def providers(self, window: Window) -> Page[IdentityProvider]:
        return self._page("identity_provider", window, self.repository.providers)

    def human_bindings(self, user_id: UUID, window: Window) -> Page[IdentityBinding]:
        # get_user resolves the typed Human record, not a same-shaped Service ID.
        self.access.get_user(user_id)
        return self._page(
            "identity_binding",
            window,
            lambda limit, offset: self.repository.human_bindings(user_id, limit, offset),
            lambda row: row.platform_user_id == user_id,
        )

    def organizations(self, window: Window) -> Page[Organization]:
        return self._page("organization", window, self.repository.organizations)

    def root_units(self, organization_id: UUID, window: Window) -> Page[OrganizationUnit]:
        self.access.require(Operation("read", "organization", organization_id))
        return self._page(
            "organization_unit",
            window,
            lambda limit, offset: self.repository.root_units(organization_id, limit, offset),
            lambda row: row.organization_id == organization_id and row.parent_id is None,
        )

    def _page[T: Identified](
        self,
        resource: str,
        window: Window,
        read: Callable[[int, int], tuple[T, ...]],
        belongs: Callable[[T], bool] = lambda _: True,
    ) -> Page[T]:
        self.access.require_query(Operation("read", resource))
        rows = read(window.limit, window.offset)
        if len(rows) > window.limit or any(not belongs(row) for row in rows):
            raise ValueError("directory source window does not match its boundary")
        ids = tuple(row.id for row in rows)
        if ids != tuple(sorted(set(ids))):
            raise ValueError("directory source window is not uniquely ordered")
        visible = tuple(row for row in rows if self.access.decide("read", resource, row.id).allowed)
        # Full windows cannot prove end-of-data. Values above 10000 are a bounded
        # horizon signal; clients must report incomplete rather than render a total.
        next_offset = window.offset + window.limit if len(rows) == window.limit else None
        return Page(visible, next_offset)
