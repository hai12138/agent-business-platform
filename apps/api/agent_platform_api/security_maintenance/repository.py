from typing import Protocol
from uuid import UUID

from .domain import (
    HumanProfile,
    OrganizationMetadata,
    PersonOrganization,
    PersonRecord,
    ProfileRecord,
    UnitMetadata,
)


class SecurityMaintenanceRepository(Protocol):
    def get_profile(self, user_id: UUID) -> ProfileRecord: ...

    def list_people(self) -> tuple[PersonRecord, ...]: ...

    def list_people_organizations(
        self, user_ids: tuple[UUID, ...]
    ) -> dict[UUID, tuple[PersonOrganization, ...]]: ...

    def member_ids(self, unit_id: UUID | None, include_descendants: bool) -> frozenset[UUID]: ...

    def organization_member_ids(self, organization_id: UUID) -> frozenset[UUID]: ...

    def put_profile(
        self, user_id: UUID, expected_revision: int, profile: HumanProfile
    ) -> ProfileRecord: ...

    def get_organization(self, organization_id: UUID) -> OrganizationMetadata | None: ...

    def put_organization(
        self, organization_id: UUID, expected_revision: int, name: str, code: str
    ) -> OrganizationMetadata: ...

    def get_unit(self, unit_id: UUID) -> UnitMetadata | None: ...

    def put_unit(
        self, unit_id: UUID, expected_revision: int, name: str, code: str, sort_order: int
    ) -> UnitMetadata: ...
