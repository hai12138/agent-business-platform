from dataclasses import dataclass
from typing import cast
from uuid import UUID

from agent_platform_api.authorization.application import AccessApplication, Operation
from agent_platform_api.identity.domain import IdentityBinding, IdentityProvider, ServiceIdentity
from agent_platform_api.organization.domain import Organization, OrganizationUnit

from .projection import DirectoryProjection, DirectoryTarget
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


DirectoryRow = (
    IdentityProvider | IdentityBinding | Organization | OrganizationUnit | ServiceIdentity
)


class SecurityDirectory:
    """Authorize finite real fact classes, then page the authorized UUID sequence."""

    def __init__(self, access: AccessApplication, repository: SecurityDirectoryRepository) -> None:
        self.access, self.repository = access, repository

    def services(self, window: Window) -> Page[ServiceIdentity]:
        return cast(Page[ServiceIdentity], self._page(DirectoryTarget("service_identity"), window))

    def providers(self, window: Window) -> Page[IdentityProvider]:
        return cast(
            Page[IdentityProvider], self._page(DirectoryTarget("identity_provider"), window)
        )

    def human_bindings(self, user_id: UUID, window: Window) -> Page[IdentityBinding]:
        return cast(
            Page[IdentityBinding], self._page(DirectoryTarget("identity_binding", user_id), window)
        )

    def organizations(self, window: Window) -> Page[Organization]:
        return cast(Page[Organization], self._page(DirectoryTarget("organization"), window))

    def root_units(self, organization_id: UUID, window: Window) -> Page[OrganizationUnit]:
        return cast(
            Page[OrganizationUnit],
            self._page(DirectoryTarget("organization_unit", organization_id), window),
        )

    def _page(self, target: DirectoryTarget, window: Window) -> Page[DirectoryRow]:
        projection = DirectoryProjection(self.access, target)
        if target.resource == "identity_binding":
            assert target.parent_id is not None
            # Same typed lookup as get_user, with its parent decision timestamp retained.
            projection.require_parent(Operation("read", "platform_user", target.parent_id))
            if self.access.repository.user(target.parent_id) is None:
                raise ValueError("platform user not found")
        elif target.resource == "organization_unit":
            projection.require_parent(Operation("read", "organization", target.parent_id))
        self.access.require_query(Operation("read", target.resource))
        ids, representative = self.repository.candidates(target, projection.exception_ids)
        plan = projection.plan(ids, representative)
        rows = self.repository.read_page(target, plan, window.limit + 1, window.offset)
        ids = tuple(row.id for row in rows)
        if len(rows) > window.limit + 1 or ids != tuple(sorted(set(ids))):
            raise ValueError("directory authorized page is not bounded and uniquely ordered")
        for row in rows:
            if target.resource == "identity_binding" and (
                not isinstance(row, IdentityBinding) or row.platform_user_id != target.parent_id
            ):
                raise ValueError("directory binding parent mismatch")
            if target.resource == "organization_unit" and (
                not isinstance(row, OrganizationUnit)
                or row.organization_id != target.parent_id
                or row.parent_id is not None
            ):
                raise ValueError("directory root parent mismatch")
            if not plan.allows(row.id) or not projection.decide(row.id):
                # Includes lookahead: postfiltering would recreate sparse-page disclosure.
                raise ValueError("directory authorization projection changed")
        projection.finish()
        return Page(
            rows[: window.limit], window.offset + window.limit if len(rows) > window.limit else None
        )
