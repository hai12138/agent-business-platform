from __future__ import annotations

from datetime import datetime
from uuid import UUID

from .connection import platform_connection

OPEN_TASK_STATES = ("unclaimed", "assigned", "in_progress", "intervention_required")


class PostgresPersonRemovalRepository:
    """Cleanup statements that run inside the caller's single platform transaction."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def open_task_count(self, user_id: UUID) -> int:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                """
                SELECT count(*) FROM platform_runtime.human_tasks task
                WHERE task.state = ANY(%s)
                  AND (
                    %s = ANY(task.candidate_ids)
                    OR EXISTS (
                        SELECT 1 FROM platform_runtime.task_participants participant
                        WHERE participant.task_id = task.id
                          AND participant.user_id = %s
                          AND participant.state = 'active'
                    )
                  )
                """,
                (list(OPEN_TASK_STATES), user_id, user_id),
            ).fetchone()
        return int(row[0]) if row else 0

    def end_memberships(self, user_id: UUID, now: datetime) -> int:
        with platform_connection(self._dsn, exclusive=True) as connection:
            return connection.execute(
                """
                UPDATE platform_organization.organization_memberships
                SET status = 'inactive', effective_to = %s, updated_at = %s
                WHERE platform_user_id = %s AND status = 'active'
                """,
                (now, now, user_id),
            ).rowcount

    def revoke_roles(self, user_id: UUID) -> tuple[int, int]:
        counts: list[int] = []
        with platform_connection(self._dsn, exclusive=True) as connection:
            for table in ("business_role_assignments", "platform_role_assignments"):
                counts.append(
                    connection.execute(
                        f"""
                        UPDATE platform_role.{table}
                        SET status = 'disabled', updated_at = statement_timestamp(),
                            revoked_at = statement_timestamp()
                        WHERE platform_user_id = %s AND status = 'active'
                        """,  # noqa: S608
                        (user_id,),
                    ).rowcount
                )
        return counts[0], counts[1]
