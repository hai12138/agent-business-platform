from dataclasses import replace
from uuid import UUID

from agent_platform_api.authorization.application import AccessApplication, Operation
from agent_platform_api.authorization.domain import DecisionEffect, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.identity.domain import LifecycleStatus

from .domain import (
    HumanProfile,
    MaintenanceConflictError,
    MaintenanceNotFoundError,
    OrganizationMetadata,
    ProfileRecord,
    UnitMetadata,
    label,
    revision,
    sort_order,
)
from .repository import SecurityMaintenanceRepository


class SecurityMaintenance:
    """Runs under the existing authenticated transaction and security latch.

    New contact actions are independently granted; a role name, basic-user read,
    organization membership or existing administrator grant never implies them.
    """

    def __init__(
        self, access: AccessApplication, repository: SecurityMaintenanceRepository
    ) -> None:
        self.access, self.repository = access, repository

    def profile(self, user_id: UUID) -> ProfileRecord:
        self._require_human("read", "platform_user_profile", user_id)
        self.access.get_user(user_id)
        self.access.require(Operation("read", "platform_user_profile", user_id))
        return self.repository.get_profile(user_id)

    def put_profile(
        self, user_id: UUID, expected_revision: int, profile: HumanProfile
    ) -> ProfileRecord:
        self._require_human("update", "platform_user_profile", user_id)
        user = self.access.get_user(user_id)
        self.access.require(Operation("update", "platform_user_profile", user_id))
        if user.status is not LifecycleStatus.ENABLED:
            raise MaintenanceConflictError("target unavailable for editing")
        return self.repository.put_profile(
            user_id, revision(expected_revision, initial=True), profile.validated()
        )

    def _require_human(self, action: str, resource: str, target_id: UUID) -> None:
        if self.access.current_subject().kind is not SubjectKind.HUMAN:
            decision = self.access.decide(action, resource, target_id)
            # The authenticated boundary rolls back any provisional audit and persists
            # this explicit denial. No catalog or role name can bypass Human-only access.
            raise AccessDeniedError(
                replace(
                    decision,
                    decision=DecisionEffect.DENY,
                    decision_code="human_required",
                    reason="Access denied.",
                )
            )

    def organization(self, organization_id: UUID) -> OrganizationMetadata:
        self._require_human("read", "organization", organization_id)
        self.access.require(Operation("read", "organization", organization_id))
        result = self.repository.get_organization(organization_id)
        if result is None:
            raise MaintenanceNotFoundError("target not found")
        return result

    def put_organization(
        self, organization_id: UUID, expected_revision: int, name: str, code: str
    ) -> OrganizationMetadata:
        self._require_human("update", "organization", organization_id)
        self.access.require(Operation("read", "organization", organization_id))
        self.access.require(Operation("update", "organization", organization_id))
        return self.repository.put_organization(
            organization_id, revision(expected_revision), label(name), label(code)
        )

    def unit(self, unit_id: UUID) -> UnitMetadata:
        self._require_human("read", "organization_unit", unit_id)
        self.access.require(Operation("read", "organization_unit", unit_id))
        result = self.repository.get_unit(unit_id)
        if result is None:
            raise MaintenanceNotFoundError("target not found")
        return result

    def put_unit(
        self, unit_id: UUID, expected_revision: int, name: str, code: str, order: int
    ) -> UnitMetadata:
        self._require_human("update", "organization_unit", unit_id)
        self.access.require(Operation("read", "organization_unit", unit_id))
        self.access.require(Operation("update", "organization_unit", unit_id))
        return self.repository.put_unit(
            unit_id, revision(expected_revision), label(name), label(code), sort_order(order)
        )
