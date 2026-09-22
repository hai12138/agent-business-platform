from agent_platform_api.authorization.domain import PrincipalFacts, Subject, SubjectKind
from agent_platform_api.business.domain import TaskAssignment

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
                rows = connection.execute(
                    """SELECT DISTINCT assignment.platform_user_id
                       FROM platform_role.business_role_assignments assignment
                       JOIN platform_role.business_roles role ON role.id = assignment.role_id
                       WHERE assignment.role_id = ANY(%s::uuid[]) AND assignment.status = 'active'
                         AND assignment.revoked_at IS NULL AND role.status = 'active'
                       ORDER BY assignment.platform_user_id""",
                    (list(assignment.scope.role_ids),),
                ).fetchall()
                ids = tuple(row[0] for row in rows)
            return tuple(
                self._directory.principal(Subject(user, SubjectKind.HUMAN)) for user in ids
            )
