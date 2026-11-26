"""Three fixed account types derived from stored facts: super administrator, administrator, user."""

from __future__ import annotations

from enum import StrEnum
from uuid import UUID

from agent_platform_api.persistence.connection import platform_connection

from .errors import AccountTypeError

ADMIN_ROLE_CODE = "installation_super_admin"


class AccountType(StrEnum):
    SUPER_ADMIN = "super_admin"
    ADMIN = "admin"
    MEMBER = "member"


class AccountTypes:
    """Read model plus the rules for who may change or remove whom."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def super_admin_id(self) -> UUID | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT platform_user_id FROM platform_access.super_admin"
            ).fetchone()
        return None if row is None else UUID(str(row[0]))

    def admin_ids(self) -> frozenset[UUID]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                """SELECT DISTINCT a.platform_user_id
                   FROM platform_role.platform_role_assignments a
                   JOIN platform_role.platform_roles r ON r.id = a.role_id
                   WHERE r.code = %s AND r.status = 'active' AND a.status = 'active'
                     AND a.revoked_at IS NULL""",
                (ADMIN_ROLE_CODE,),
            ).fetchall()
        return frozenset(UUID(str(row[0])) for row in rows)

    def classify(self, user_id: UUID) -> AccountType:
        if user_id == self.super_admin_id():
            return AccountType.SUPER_ADMIN
        return AccountType.ADMIN if user_id in self.admin_ids() else AccountType.MEMBER

    def classify_many(self, user_ids: list[UUID]) -> dict[UUID, AccountType]:
        super_id, admins = self.super_admin_id(), self.admin_ids()
        return {
            user: AccountType.SUPER_ADMIN
            if user == super_id
            else AccountType.ADMIN
            if user in admins
            else AccountType.MEMBER
            for user in user_ids
        }

    def check_lifecycle(self, actor_id: UUID, target_id: UUID) -> None:
        """Disable/delete: never self or the super admin; an admin only by the super admin."""
        if actor_id == target_id:
            raise AccountTypeError("cannot_operate_on_self")
        target = self.classify(target_id)
        if target is AccountType.SUPER_ADMIN:
            raise AccountTypeError("super_admin_protected")
        if target is AccountType.ADMIN and self.classify(actor_id) is not AccountType.SUPER_ADMIN:
            raise AccountTypeError("super_admin_required")

    def check_change(self, actor_id: UUID, target_id: UUID, new_type: AccountType) -> None:
        """Promote/demote: never self or the super admin; demotion is super-admin only."""
        if new_type is AccountType.SUPER_ADMIN:
            raise AccountTypeError("super_admin_unique")
        if actor_id == target_id:
            raise AccountTypeError("cannot_operate_on_self")
        if self.classify(target_id) is AccountType.SUPER_ADMIN:
            raise AccountTypeError("super_admin_protected")
        actor = self.classify(actor_id)
        if actor is AccountType.MEMBER:
            raise AccountTypeError("administrator_required")
        if new_type is AccountType.MEMBER and actor is not AccountType.SUPER_ADMIN:
            raise AccountTypeError("super_admin_required")
