from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

from .domain import (
    ExternalOrganizationBinding,
    MembershipStatus,
    Organization,
    OrganizationMembership,
    OrganizationStatus,
    OrganizationUnit,
)
from .errors import (
    MembershipNotActiveError,
    OrganizationConflictError,
    OrganizationHasUnitsError,
    OrganizationHierarchyError,
    OrganizationNotFoundError,
    UnitHasActiveMembersError,
    UnitHasChildrenError,
)
from .repository import OrganizationRepository


class OrganizationService:
    def __init__(self, repository: OrganizationRepository) -> None:
        self._repository = repository

    def create_organization(self, *, name: str, code: str) -> Organization:
        now = datetime.now(UTC)
        return self._repository.add_organization(
            Organization(
                id=uuid4(),
                name=name,
                code=code,
                status=OrganizationStatus.ENABLED,
                created_at=now,
                updated_at=now,
            )
        )

    def set_organization_status(
        self, organization_id: UUID, status: OrganizationStatus
    ) -> Organization:
        organization = self._require_organization(organization_id)
        return self._repository.update_organization(
            replace(organization, status=status, updated_at=datetime.now(UTC))
        )

    def create_organization_unit(
        self,
        *,
        organization_id: UUID,
        parent_id: UUID | None,
        name: str,
        code: str,
        sort_order: int,
    ) -> OrganizationUnit:
        organization = self._require_organization(organization_id)
        if organization.status is not OrganizationStatus.ENABLED:
            raise OrganizationConflictError("organization is not enabled")
        if parent_id is not None:
            parent = self._repository.get_unit(parent_id)
            if parent is None:
                raise OrganizationNotFoundError("parent organization unit not found")
            if parent.organization_id != organization_id:
                raise OrganizationHierarchyError("parent belongs to another organization")
        now = datetime.now(UTC)
        return self._repository.add_unit(
            OrganizationUnit(
                id=uuid4(),
                organization_id=organization_id,
                parent_id=parent_id,
                name=name,
                code=code,
                status=OrganizationStatus.ENABLED,
                sort_order=sort_order,
                created_at=now,
                updated_at=now,
            )
        )

    def get_unit_path(self, unit_id: UUID) -> tuple[OrganizationUnit, ...]:
        path: list[OrganizationUnit] = []
        seen: set[UUID] = set()
        current = self._require_unit(unit_id)
        while True:
            if current.id in seen:
                raise OrganizationHierarchyError("organization hierarchy contains a cycle")
            seen.add(current.id)
            path.append(current)
            if current.parent_id is None:
                break
            current = self._require_unit(current.parent_id)
        path.reverse()
        return tuple(path)

    def move_organization_unit(self, unit_id: UUID, new_parent_id: UUID | None) -> OrganizationUnit:
        unit = self._require_unit(unit_id)
        if new_parent_id == unit.id:
            raise OrganizationHierarchyError("organization unit cannot parent itself")
        if new_parent_id is not None:
            parent = self._require_unit(new_parent_id)
            if parent.organization_id != unit.organization_id:
                raise OrganizationHierarchyError("parent belongs to another organization")
            descendant_ids = {descendant.id for descendant in self.list_descendants(unit.id)}
            if new_parent_id in descendant_ids:
                raise OrganizationHierarchyError("organization hierarchy cycle rejected")
        return self._repository.update_unit(
            replace(
                unit,
                parent_id=new_parent_id,
                updated_at=datetime.now(UTC),
            )
        )

    def set_organization_unit_status(
        self, unit_id: UUID, status: OrganizationStatus
    ) -> OrganizationUnit:
        unit = self._require_unit(unit_id)
        return self._repository.update_unit(
            replace(unit, status=status, updated_at=datetime.now(UTC))
        )

    def set_unit_leader(self, unit_id: UUID, leader_user_id: UUID | None) -> OrganizationUnit:
        """The repository rejects a leader who is not an enabled person."""
        self._require_unit(unit_id)
        return self._repository.set_unit_leader(unit_id, leader_user_id)

    def list_ancestors(self, unit_id: UUID) -> tuple[OrganizationUnit, ...]:
        return self.get_unit_path(unit_id)[:-1]

    def list_descendants(self, unit_id: UUID) -> tuple[OrganizationUnit, ...]:
        self._require_unit(unit_id)
        descendants: list[OrganizationUnit] = []
        pending = list(self._repository.list_child_units(unit_id))
        while pending:
            current = pending.pop(0)
            descendants.append(current)
            pending[0:0] = self._repository.list_child_units(current.id)
        return tuple(descendants)

    def add_membership(
        self,
        *,
        platform_user_id: UUID,
        organization_unit_id: UUID,
        membership_type: str,
        is_primary: bool,
    ) -> OrganizationMembership:
        unit = self._require_unit(organization_unit_id)
        organization = self._require_organization(unit.organization_id)
        if (
            unit.status is not OrganizationStatus.ENABLED
            or organization.status is not OrganizationStatus.ENABLED
        ):
            raise OrganizationConflictError("organization unit is not enabled")
        active_memberships = tuple(
            membership
            for membership in self._repository.list_memberships_for_user(platform_user_id)
            if membership.status is MembershipStatus.ACTIVE
        )
        if any(
            membership.organization_unit_id == organization_unit_id
            for membership in active_memberships
        ):
            raise OrganizationConflictError("active membership already exists")
        if (
            is_primary
            and self._repository.get_active_primary_membership(platform_user_id) is not None
        ):
            raise OrganizationConflictError("primary membership already exists")
        now = datetime.now(UTC)
        return self._repository.add_membership(
            OrganizationMembership(
                id=uuid4(),
                platform_user_id=platform_user_id,
                organization_unit_id=organization_unit_id,
                membership_type=membership_type,
                status=MembershipStatus.ACTIVE,
                is_primary=is_primary,
                effective_from=now,
                effective_to=None,
                created_at=now,
                updated_at=now,
            )
        )

    def end_membership(self, membership_id: UUID) -> OrganizationMembership:
        return self._repository.end_membership(membership_id, datetime.now(UTC))

    def transfer_membership(
        self, membership_id: UUID, organization_unit_id: UUID
    ) -> OrganizationMembership:
        current = self._require_membership(membership_id)
        if current.status is not MembershipStatus.ACTIVE:
            raise MembershipNotActiveError("membership is not active")
        if current.organization_unit_id == organization_unit_id:
            raise OrganizationConflictError("membership already in target unit")
        unit = self._require_unit(organization_unit_id)
        organization = self._require_organization(unit.organization_id)
        if (
            unit.status is not OrganizationStatus.ENABLED
            or organization.status is not OrganizationStatus.ENABLED
        ):
            raise OrganizationConflictError("organization unit is not enabled")
        now = datetime.now(UTC)
        return self._repository.transfer_membership(
            membership_id,
            OrganizationMembership(
                id=uuid4(),
                platform_user_id=current.platform_user_id,
                organization_unit_id=organization_unit_id,
                membership_type=current.membership_type,
                status=MembershipStatus.ACTIVE,
                is_primary=current.is_primary,
                effective_from=now,
                effective_to=None,
                created_at=now,
                updated_at=now,
            ),
            now,
        )

    def set_primary_membership(
        self, membership_id: UUID, replaces_primary_membership_id: UUID | None
    ) -> OrganizationMembership:
        return self._repository.switch_primary_membership(
            membership_id, replaces_primary_membership_id, datetime.now(UTC)
        )

    def get_membership(self, membership_id: UUID) -> OrganizationMembership:
        return self._require_membership(membership_id)

    def _require_membership(self, membership_id: UUID) -> OrganizationMembership:
        membership = self._repository.get_membership(membership_id)
        if membership is None:
            raise OrganizationNotFoundError("organization membership not found")
        return membership

    def list_memberships(self, platform_user_id: UUID) -> tuple[OrganizationMembership, ...]:
        return self._repository.list_memberships_for_user(platform_user_id)

    def bind_external_reference(
        self,
        *,
        source: str,
        external_id: str,
        organization_id: UUID | None = None,
        organization_unit_id: UUID | None = None,
    ) -> ExternalOrganizationBinding:
        if (organization_id is None) == (organization_unit_id is None):
            raise OrganizationConflictError(
                "external binding must target one organization or organization unit"
            )
        if self._repository.get_external_binding(source, external_id) is not None:
            raise OrganizationConflictError("external organization binding already exists")
        if organization_id is not None:
            self._require_organization(organization_id)
        if organization_unit_id is not None:
            self._require_unit(organization_unit_id)
        return self._repository.add_external_binding(
            ExternalOrganizationBinding(
                id=uuid4(),
                source=source,
                external_id=external_id,
                organization_id=organization_id,
                organization_unit_id=organization_unit_id,
                created_at=datetime.now(UTC),
            )
        )

    def delete_organization_unit(self, unit_id: UUID) -> None:
        self._require_unit(unit_id)
        if self._repository.list_child_units(unit_id):
            raise OrganizationConflictError("organization unit has child units")
        if self._repository.list_memberships_for_unit(unit_id):
            raise OrganizationConflictError("organization unit has memberships")
        if self._repository.list_external_bindings_for_unit(unit_id):
            raise OrganizationConflictError("organization unit has external bindings")
        self._repository.delete_unit(unit_id)

    def remove_organization_unit(self, unit_id: UUID) -> str:
        unit = self._require_unit(unit_id)
        children = self._repository.list_child_units(unit_id)
        if any(child.status is not OrganizationStatus.ARCHIVED for child in children):
            raise UnitHasChildrenError("organization unit has child units")
        memberships = self._repository.list_memberships_for_unit(unit_id)
        if any(row.status is MembershipStatus.ACTIVE for row in memberships):
            raise UnitHasActiveMembersError("organization unit has active members")
        bindings = self._repository.list_external_bindings_for_unit(unit_id)
        if not children and not memberships and not bindings:
            self._repository.delete_unit(unit_id)
            return "deleted"
        if unit.status is not OrganizationStatus.ARCHIVED:
            self._repository.update_unit(
                replace(unit, status=OrganizationStatus.ARCHIVED, updated_at=datetime.now(UTC))
            )
        return "archived"

    def remove_organization(self, organization_id: UUID) -> str:
        organization = self._require_organization(organization_id)
        units = self._repository.list_units_for_organization(organization_id)
        if any(unit.status is not OrganizationStatus.ARCHIVED for unit in units):
            raise OrganizationHasUnitsError("organization has units")
        bindings = self._repository.list_external_bindings_for_organization(organization_id)
        if not units and not bindings:
            self._repository.delete_organization(organization_id)
            return "deleted"
        if organization.status is not OrganizationStatus.ARCHIVED:
            self._repository.update_organization(
                replace(
                    organization,
                    status=OrganizationStatus.ARCHIVED,
                    updated_at=datetime.now(UTC),
                )
            )
        return "archived"

    def _require_unit(self, unit_id: UUID) -> OrganizationUnit:
        unit = self._repository.get_unit(unit_id)
        if unit is None:
            raise OrganizationNotFoundError("organization unit not found")
        return unit

    def _require_organization(self, organization_id: UUID) -> Organization:
        organization = self._repository.get_organization(organization_id)
        if organization is None:
            raise OrganizationNotFoundError("organization not found")
        return organization
