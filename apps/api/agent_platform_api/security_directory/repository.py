from typing import Protocol
from uuid import UUID

from agent_platform_api.identity.domain import IdentityBinding, IdentityProvider
from agent_platform_api.organization.domain import Organization, OrganizationUnit


class SecurityDirectoryRepository(Protocol):
    """Bounded source windows; filtering never changes their continuation offset."""

    def providers(self, limit: int, offset: int) -> tuple[IdentityProvider, ...]: ...

    def human_bindings(
        self, user_id: UUID, limit: int, offset: int
    ) -> tuple[IdentityBinding, ...]: ...

    def organizations(self, limit: int, offset: int) -> tuple[Organization, ...]: ...

    def root_units(
        self, organization_id: UUID, limit: int, offset: int
    ) -> tuple[OrganizationUnit, ...]: ...
