from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from pydantic import TypeAdapter

from agent_platform_api.authorization.domain import PrincipalFacts, Subject, SubjectKind
from agent_platform_api.business.domain import (
    Subject as SubjectModel,
)
from agent_platform_api.business.domain import TaskAssignment
from agent_platform_api.runtime.assignment import SubjectContext, subject_matches

from .access_facts import PostgresPrincipalDirectory
from .connection import platform_connection


class PostgresRuntimePeople:
    """Platform-owned candidate discovery; eligibility still requires current S1 decisions."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        self._directory = PostgresPrincipalDirectory(dsn)

    def principals(self, assignment: TaskAssignment) -> tuple[PrincipalFacts, ...]:
        with platform_connection(self._dsn) as connection:
            ids = assignment.user_ids or tuple(
                selection.user_id for selection in assignment.selections or ()
            )
            if assignment.scope is not None:
                found: set[UUID] = set()
                if assignment.scope.role_ids:
                    rows = connection.execute(
                        """SELECT DISTINCT assignment.platform_user_id
                           FROM platform_role.business_role_assignments assignment
                           JOIN platform_role.business_roles role ON role.id = assignment.role_id
                           WHERE assignment.role_id = ANY(%s::uuid[])
                             AND assignment.status = 'active'
                             AND assignment.revoked_at IS NULL AND role.status = 'active'""",
                        (list(assignment.scope.role_ids),),
                    ).fetchall()
                    found |= {row[0] for row in rows}
                for subject in assignment.scope.subjects:
                    if subject.kind == "person":
                        found |= set(subject.user_ids)
                    elif subject.kind == "org_unit":
                        found |= self._unit_members(
                            connection, list(subject.unit_ids), subject.include_descendants
                        )
                    # unit_leader candidates depend on the instance; see subject_context().
                ids = tuple(sorted(found))
            return tuple(
                self._directory.principal(Subject(user, SubjectKind.HUMAN)) for user in ids
            )

    @staticmethod
    def _unit_members(connection: Any, unit_ids: list[UUID], descendants: bool) -> set[UUID]:
        rows = connection.execute(
            """WITH RECURSIVE tree(id) AS (
                   SELECT id FROM platform_organization.organization_units
                   WHERE id = ANY(%s::uuid[])
                   UNION SELECT child.id FROM platform_organization.organization_units child
                   JOIN tree ON %s AND child.parent_id = tree.id)
               SELECT DISTINCT platform_user_id FROM platform_organization.organization_memberships
               WHERE organization_unit_id IN (SELECT id FROM tree) AND status = 'active'""",
            (unit_ids, descendants),
        ).fetchall()
        return {row[0] for row in rows}

    def test_operator(self, business_id: UUID, source: str, user_id: UUID) -> bool:
        """Admins and the business owner operate every node of a publication-test instance."""
        if source != "admin_test":
            return False
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                """SELECT EXISTS (
                       SELECT 1 FROM platform_business.businesses
                       WHERE id = %s AND owner_id = %s)
                   OR EXISTS (
                       SELECT 1 FROM platform_role.platform_role_assignments assignment
                       JOIN platform_role.platform_roles role ON role.id = assignment.role_id
                       WHERE assignment.platform_user_id = %s AND assignment.status = 'active'
                         AND assignment.revoked_at IS NULL AND role.status = 'active'
                         AND role.code = 'installation_super_admin')""",
                (business_id, user_id, user_id),
            ).fetchone()
        return bool(row and row[0])

    def field_scope(self, business_id: UUID, user_id: UUID, version_id: UUID | None = None) -> str:
        """own_nodes unless a matching configured read rule grants all_nodes."""
        with platform_connection(self._dsn) as connection:
            present = connection.execute(
                "SELECT to_regclass('platform_access.business_subject_policies') IS NOT NULL"
            ).fetchone()
            if not present or not present[0]:
                return "own_nodes"
            rows = connection.execute(
                """SELECT subject, field_scope FROM platform_access.business_subject_policies
                   WHERE business_id = %s AND resource_type = 'business_resource'
                     AND action = 'read' AND effect = 'allow' AND field_scope IS NOT NULL
                     AND valid_until_version IS NULL
                     AND (business_version_id IS NULL OR %s::uuid IS NULL
                          OR business_version_id = %s)""",
                (business_id, version_id, version_id),
            ).fetchall()
        principal = self._directory.principal(Subject(user_id, SubjectKind.HUMAN))
        now = datetime.now(UTC)
        scopes = {
            scope
            for subject, scope in rows
            if subject_matches(principal, _subject_model(subject), now, None)
        }
        return "all_nodes" if "all_nodes" in scopes else "own_nodes"

    def person_name(self, user_id: UUID) -> str | None:
        with platform_connection(self._dsn) as connection:
            present = connection.execute(
                "SELECT to_regclass('platform_identity.human_profiles') IS NOT NULL"
            ).fetchone()
            if not present or not present[0]:
                return None
            row = connection.execute(
                "SELECT name FROM platform_identity.human_profiles WHERE platform_user_id = %s",
                (user_id,),
            ).fetchone()
        return str(row[0]) if row else None

    def handled_nodes(self, instance_id: UUID, user_id: UUID) -> frozenset[str]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                """SELECT DISTINCT task.node_id FROM platform_runtime.human_tasks task
                   JOIN platform_runtime.task_participants participant
                     ON participant.task_id = task.id
                   WHERE task.instance_id = %s
                     AND (participant.user_id = %s OR participant.delegate_id = %s)""",
                (instance_id, user_id, user_id),
            ).fetchall()
        return frozenset(row[0] for row in rows)

    def leader_chain(self, user_id: UUID | None) -> tuple[UUID, ...]:
        """Leaders from the person's primary unit upward, nearest first, without repeats."""
        if user_id is None:
            return ()
        with platform_connection(self._dsn) as connection:
            if not _has_leader(connection):
                return ()
            rows = connection.execute(
                """WITH RECURSIVE chain(id, parent_id, leader, depth) AS (
                       SELECT unit.id, unit.parent_id, unit.leader_user_id, 0
                       FROM platform_organization.organization_memberships membership
                       JOIN platform_organization.organization_units unit
                         ON unit.id = membership.organization_unit_id
                       WHERE membership.platform_user_id = %s AND membership.status = 'active'
                         AND membership.is_primary
                       UNION ALL
                       SELECT parent.id, parent.parent_id, parent.leader_user_id, chain.depth + 1
                       FROM platform_organization.organization_units parent
                       JOIN chain ON parent.id = chain.parent_id)
                   SELECT leader FROM chain WHERE leader IS NOT NULL ORDER BY depth""",
                (user_id,),
            ).fetchall()
        seen: list[UUID] = []
        for row in rows:
            if row[0] not in seen:
                seen.append(row[0])
        return tuple(seen)

    def subject_context(
        self, applicant_id: UUID | None, previous_handler_ids: tuple[UUID, ...] = ()
    ) -> SubjectContext:
        return SubjectContext(
            applicant_leaders=self.leader_chain(applicant_id),
            previous_leaders=tuple(self.leader_chain(user) for user in previous_handler_ids),
        )

    def previous_handlers(self, instance_id: UUID, task_id: UUID) -> tuple[UUID, ...]:
        """Handlers of the latest other completed human task of the instance."""
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                """SELECT DISTINCT participant.user_id
                   FROM platform_runtime.task_participants participant
                   WHERE participant.task_id = (
                       SELECT id FROM platform_runtime.human_tasks
                       WHERE instance_id = %s AND id <> %s AND state = 'completed'
                       ORDER BY updated_at DESC LIMIT 1)
                     AND participant.user_id IS NOT NULL""",
                (instance_id, task_id),
            ).fetchall()
        return tuple(row[0] for row in rows)


_SUBJECT: TypeAdapter[Any] = TypeAdapter(SubjectModel)


def _subject_model(value: Any) -> Any:
    return _SUBJECT.validate_python(value)


def _has_leader(connection: Any) -> bool:
    row = connection.execute(
        "SELECT EXISTS (SELECT 1 FROM pg_attribute WHERE "
        "attrelid = 'platform_organization.organization_units'::regclass "
        "AND attname = 'leader_user_id' AND NOT attisdropped)"
    ).fetchone()
    return bool(row and row[0])
