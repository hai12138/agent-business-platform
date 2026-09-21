from __future__ import annotations

from uuid import UUID

from .domain import (
    ExternalOrganizationBinding,
    MembershipStatus,
    Organization,
    OrganizationMembership,
    OrganizationUnit,
)


class InMemoryOrganizationRepository:
    def __init__(self) -> None:
        self._organizations: dict[UUID, Organization] = {}
        self._units: dict[UUID, OrganizationUnit] = {}
        self._memberships: dict[UUID, OrganizationMembership] = {}
        self._external_bindings: dict[tuple[str, str], ExternalOrganizationBinding] = {}

    def add_organization(self, organization: Organization) -> Organization:
        self._organizations[organization.id] = organization
        return organization

    def get_organization(self, organization_id: UUID) -> Organization | None:
        return self._organizations.get(organization_id)

    def update_organization(self, organization: Organization) -> Organization:
        self._organizations[organization.id] = organization
        return organization

    def add_unit(self, unit: OrganizationUnit) -> OrganizationUnit:
        self._units[unit.id] = unit
        return unit

    def get_unit(self, unit_id: UUID) -> OrganizationUnit | None:
        return self._units.get(unit_id)

    def update_unit(self, unit: OrganizationUnit) -> OrganizationUnit:
        self._units[unit.id] = unit
        return unit

    def delete_unit(self, unit_id: UUID) -> None:
        self._units.pop(unit_id, None)

    def list_child_units(self, parent_id: UUID) -> tuple[OrganizationUnit, ...]:
        children = [unit for unit in self._units.values() if unit.parent_id == parent_id]
        return tuple(sorted(children, key=lambda unit: (unit.sort_order, unit.code)))

    def add_membership(
        self, membership: OrganizationMembership
    ) -> OrganizationMembership:
        self._memberships[membership.id] = membership
        return membership

    def list_memberships_for_user(
        self, platform_user_id: UUID
    ) -> tuple[OrganizationMembership, ...]:
        return tuple(
            membership
            for membership in self._memberships.values()
            if membership.platform_user_id == platform_user_id
        )

    def list_memberships_for_unit(
        self, organization_unit_id: UUID
    ) -> tuple[OrganizationMembership, ...]:
        return tuple(
            membership
            for membership in self._memberships.values()
            if membership.organization_unit_id == organization_unit_id
        )

    def get_active_primary_membership(
        self, platform_user_id: UUID
    ) -> OrganizationMembership | None:
        return next(
            (
                membership
                for membership in self._memberships.values()
                if membership.platform_user_id == platform_user_id
                and membership.status is MembershipStatus.ACTIVE
                and membership.is_primary
            ),
            None,
        )

    def add_external_binding(
        self, binding: ExternalOrganizationBinding
    ) -> ExternalOrganizationBinding:
        self._external_bindings[(binding.source, binding.external_id)] = binding
        return binding

    def get_external_binding(
        self, source: str, external_id: str
    ) -> ExternalOrganizationBinding | None:
        return self._external_bindings.get((source, external_id))

    def list_external_bindings_for_unit(
        self, organization_unit_id: UUID
    ) -> tuple[ExternalOrganizationBinding, ...]:
        return tuple(
            binding
            for binding in self._external_bindings.values()
            if binding.organization_unit_id == organization_unit_id
        )
