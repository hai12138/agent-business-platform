from typing import Protocol
from uuid import UUID

from agent_platform_api.identity.domain import IdentityBinding, IdentityProvider, ServiceIdentity
from agent_platform_api.organization.domain import Organization, OrganizationUnit

from .projection import DirectoryTarget, IdProjection


class SecurityDirectoryRepository(Protocol):
    """Current classes and pages of the already-authorized UUID sequence."""

    def candidates(
        self, target: DirectoryTarget, exception_ids: tuple[UUID, ...]
    ) -> tuple[tuple[UUID, ...], UUID | None]: ...

    def read_page(
        self, target: DirectoryTarget, projection: IdProjection, limit: int, offset: int
    ) -> tuple[
        IdentityProvider | IdentityBinding | Organization | OrganizationUnit | ServiceIdentity, ...
    ]: ...

    def providers(self, limit: int, offset: int) -> tuple[IdentityProvider, ...]: ...

    def human_bindings(
        self, user_id: UUID, limit: int, offset: int
    ) -> tuple[IdentityBinding, ...]: ...

    def organizations(self, limit: int, offset: int) -> tuple[Organization, ...]: ...

    def root_units(
        self, organization_id: UUID, limit: int, offset: int
    ) -> tuple[OrganizationUnit, ...]: ...
