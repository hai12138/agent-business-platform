from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from uuid import UUID

from .domain import (
    ExternalOrganizationBinding,
    MembershipStatus,
    Organization,
    OrganizationMembership,
    OrganizationUnit,
)
from .errors import (
    MembershipNotActiveError,
    OrganizationConflictError,
    OrganizationNotFoundError,
    PrimaryMembershipChangedError,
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

    def set_unit_leader(self, unit_id: UUID, leader_user_id: UUID | None) -> OrganizationUnit:
        unit = replace(self._units[unit_id], leader_user_id=leader_user_id)
        self._units[unit_id] = unit
        return unit

    def update_unit(self, unit: OrganizationUnit) -> OrganizationUnit:
        self._units[unit.id] = unit
        return unit

    def delete_unit(self, unit_id: UUID) -> None:
        self._units.pop(unit_id, None)

    def list_child_units(self, parent_id: UUID) -> tuple[OrganizationUnit, ...]:
        children = [unit for unit in self._units.values() if unit.parent_id == parent_id]
        return tuple(sorted(children, key=lambda unit: (unit.sort_order, unit.code)))

    def list_units_for_organization(self, organization_id: UUID) -> tuple[OrganizationUnit, ...]:
        return tuple(
            unit for unit in self._units.values() if unit.organization_id == organization_id
        )

    def list_external_bindings_for_organization(
        self, organization_id: UUID
    ) -> tuple[ExternalOrganizationBinding, ...]:
        return tuple(
            binding
            for binding in self._external_bindings.values()
            if binding.organization_id == organization_id
        )

    def delete_organization(self, organization_id: UUID) -> None:
        if organization_id not in self._organizations:
            raise OrganizationNotFoundError("organization not found")
        del self._organizations[organization_id]

    def add_membership(self, membership: OrganizationMembership) -> OrganizationMembership:
        self._memberships[membership.id] = membership
        return membership

    def get_membership(self, membership_id: UUID) -> OrganizationMembership | None:
        return self._memberships.get(membership_id)

    def _active(self, membership_id: UUID) -> OrganizationMembership:
        membership = self._memberships.get(membership_id)
        if membership is None:
            raise OrganizationNotFoundError("organization membership not found")
        if membership.status is not MembershipStatus.ACTIVE:
            raise MembershipNotActiveError("membership is not active")
        return membership

    def end_membership(self, membership_id: UUID, now: datetime) -> OrganizationMembership:
        ended = replace(
            self._active(membership_id),
            status=MembershipStatus.INACTIVE,
            effective_to=now,
            updated_at=now,
        )
        self._memberships[membership_id] = ended
        return ended

    def transfer_membership(
        self, membership_id: UUID, replacement: OrganizationMembership, now: datetime
    ) -> OrganizationMembership:
        current = self._active(membership_id)
        if any(
            row.platform_user_id == current.platform_user_id
            and row.status is MembershipStatus.ACTIVE
            and row.organization_unit_id == replacement.organization_unit_id
            for row in self._memberships.values()
        ):
            raise OrganizationConflictError("active membership already exists")
        self.end_membership(membership_id, now)
        self._memberships[replacement.id] = replacement
        return replacement

    def switch_primary_membership(
        self, membership_id: UUID, replaces_id: UUID | None, now: datetime
    ) -> OrganizationMembership:
        target = self._active(membership_id)
        if target.is_primary:
            raise OrganizationConflictError("membership is already primary")
        current = self.get_active_primary_membership(target.platform_user_id)
        if (None if current is None else current.id) != replaces_id:
            raise PrimaryMembershipChangedError("primary membership changed")
        if current is not None:
            self._memberships[current.id] = replace(current, is_primary=False, updated_at=now)
        promoted = replace(target, is_primary=True, updated_at=now)
        self._memberships[membership_id] = promoted
        return promoted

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
