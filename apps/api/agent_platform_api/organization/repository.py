from __future__ import annotations

from datetime import datetime
from typing import Protocol
from uuid import UUID

from .domain import (
    ExternalOrganizationBinding,
    Organization,
    OrganizationMembership,
    OrganizationUnit,
)


class OrganizationRepository(Protocol):
    def add_organization(self, organization: Organization) -> Organization: ...

    def get_organization(self, organization_id: UUID) -> Organization | None: ...

    def update_organization(self, organization: Organization) -> Organization: ...

    def add_unit(self, unit: OrganizationUnit) -> OrganizationUnit: ...

    def get_unit(self, unit_id: UUID) -> OrganizationUnit | None: ...

    def set_unit_leader(self, unit_id: UUID, leader_user_id: UUID | None) -> OrganizationUnit: ...

    def update_unit(self, unit: OrganizationUnit) -> OrganizationUnit: ...

    def delete_unit(self, unit_id: UUID) -> None: ...

    def list_child_units(self, parent_id: UUID) -> tuple[OrganizationUnit, ...]: ...

    def list_units_for_organization(
        self, organization_id: UUID
    ) -> tuple[OrganizationUnit, ...]: ...

    def list_external_bindings_for_organization(
        self, organization_id: UUID
    ) -> tuple[ExternalOrganizationBinding, ...]: ...

    def delete_organization(self, organization_id: UUID) -> None: ...

    def add_membership(self, membership: OrganizationMembership) -> OrganizationMembership: ...

    def get_membership(self, membership_id: UUID) -> OrganizationMembership | None: ...

    def end_membership(self, membership_id: UUID, now: datetime) -> OrganizationMembership: ...

    def transfer_membership(
        self, membership_id: UUID, replacement: OrganizationMembership, now: datetime
    ) -> OrganizationMembership: ...

    def switch_primary_membership(
        self, membership_id: UUID, replaces_id: UUID | None, now: datetime
    ) -> OrganizationMembership: ...

    def list_memberships_for_user(
        self, platform_user_id: UUID
    ) -> tuple[OrganizationMembership, ...]: ...

    def list_memberships_for_unit(
        self, organization_unit_id: UUID
    ) -> tuple[OrganizationMembership, ...]: ...

    def get_active_primary_membership(
        self, platform_user_id: UUID
    ) -> OrganizationMembership | None: ...

    def add_external_binding(
        self, binding: ExternalOrganizationBinding
    ) -> ExternalOrganizationBinding: ...

    def get_external_binding(
        self, source: str, external_id: str
    ) -> ExternalOrganizationBinding | None: ...

    def list_external_bindings_for_unit(
        self, organization_unit_id: UUID
    ) -> tuple[ExternalOrganizationBinding, ...]: ...
