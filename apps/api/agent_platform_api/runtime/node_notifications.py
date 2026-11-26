# ruff: noqa: E501
"""Native node-completion notifications (R7): resolve recipients and write inbox rows.

Delivery is asynchronous and idempotent per (task, terminal revision, recipient); a failure in one
task never touches the workflow and the task is retried by the next cycle.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from agent_platform_api.persistence.connection import platform_connection

logger = logging.getLogger(__name__)

PENDING_SQL = """
SELECT task.id, task.revision FROM platform_runtime.human_tasks task
WHERE task.state = 'completed'
  AND NOT EXISTS (SELECT 1 FROM platform_runtime.node_notification_runs run
                  WHERE run.task_id = task.id AND run.terminal_revision = task.revision)
ORDER BY task.updated_at, task.id LIMIT %s
"""


class NodeNotificationWorker:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def run_once(self, limit: int = 20) -> list[tuple[UUID, int]]:
        with platform_connection(self._dsn) as connection:
            pending = [(row[0], int(row[1])) for row in connection.execute(PENDING_SQL, (limit,))]
        done: list[tuple[UUID, int]] = []
        for task_id, revision in pending:
            try:
                self.deliver(task_id, revision)
                done.append((task_id, revision))
            except Exception:  # noqa: BLE001 - isolated; retried on the next cycle
                logger.exception("node notification delivery failed")
        return done

    def deliver(self, task_id: UUID, revision: int) -> int:
        with platform_connection(self._dsn) as connection:
            task = connection.execute(
                """SELECT task.node_id, task.instance_id, instance.applicant_id,
                          instance.version_id, task.revision
                   FROM platform_runtime.human_tasks task
                   JOIN platform_runtime.instances instance ON instance.id = task.instance_id
                   WHERE task.id = %s AND task.state = 'completed' AND task.revision = %s""",
                (task_id, revision),
            ).fetchone()
            if task is None:
                return 0
            node_id, instance_id, applicant, version_id = task[0], task[1], task[2], task[3]
            blueprint = connection.execute(
                "SELECT snapshot->'blueprint' FROM platform_business.versions WHERE id = %s",
                (version_id,),
            ).fetchone()
            blueprint = blueprint[0] if blueprint and blueprint[0] else {}
            config = _node_config(blueprint, node_id)
            delivered = 0
            if config and config.get("enabled"):
                delivered = self._insert(
                    connection,
                    task_id,
                    revision,
                    instance_id,
                    applicant,
                    blueprint,
                    node_id,
                    config,
                )
            connection.execute(
                """INSERT INTO platform_runtime.node_notification_runs
                   (task_id, terminal_revision, processed_at, delivered)
                   VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING""",
                (task_id, revision, datetime.now(UTC), delivered),
            )
            return delivered

    def _insert(
        self,
        connection: Any,
        task_id: UUID,
        revision: int,
        instance_id: UUID,
        applicant: UUID | None,
        blueprint: dict[str, Any],
        node_id: str,
        config: dict[str, Any],
    ) -> int:
        actor_row = connection.execute(
            """SELECT command.actor_id FROM platform_runtime.task_commands link
               JOIN platform_runtime.commands command ON command.id = link.id
               WHERE link.task_id = %s ORDER BY command.created_at DESC LIMIT 1""",
            (task_id,),
        ).fetchone()
        actor = actor_row[0] if actor_row else None
        recipients = self._resolve(connection, instance_id, applicant, config["recipients"])
        recipients.discard(actor)
        if applicant is None:
            recipients.discard(None)
        enabled = {
            row[0]
            for row in connection.execute(
                "SELECT id FROM platform_identity.platform_users WHERE id = ANY(%s) AND status = 'enabled'",
                (list(recipients),),
            )
        }
        if not enabled:
            return 0
        names = dict(
            connection.execute(
                "SELECT platform_user_id, coalesce(nullif(btrim(name), ''), nullif(btrim(username), '')) FROM platform_identity.human_profiles WHERE platform_user_id = ANY(%s)",
                ([*enabled, *([actor] if actor else [])],),
            ).fetchall()
        )
        outcome = connection.execute(
            """SELECT outcome FROM platform_runtime.task_participants
               WHERE task_id = %s AND state = 'completed' AND outcome IS NOT NULL
               ORDER BY "order" DESC LIMIT 1""",
            (task_id,),
        ).fetchone()
        business = str((blueprint.get("metadata") or {}).get("name", "业务"))
        node_name = next(
            (
                str(n.get("name"))
                for n in (blueprint.get("workflow") or {}).get("nodes", [])
                if n.get("id") == node_id
            ),
            node_id,
        )
        message = format_message(
            business, instance_id, node_name, names.get(actor), outcome[0] if outcome else None
        )
        now = datetime.now(UTC)
        count = 0
        for recipient in sorted(enabled, key=str):
            count += connection.execute(
                """INSERT INTO platform_runtime.node_notifications
                   (id, task_id, terminal_revision, recipient_id, instance_id, business_name, node_name, message, created_at)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING""",
                (
                    uuid4(),
                    task_id,
                    revision,
                    recipient,
                    instance_id,
                    business,
                    node_name,
                    message,
                    now,
                ),
            ).rowcount
        return count

    @staticmethod
    def _resolve(
        connection: Any, instance_id: UUID, applicant: UUID | None, recipients: list[dict[str, Any]]
    ) -> set[UUID]:
        result: set[UUID] = set()

        def handlers(nodes: list[str] | None) -> set[UUID]:
            rows = connection.execute(
                """SELECT participant.user_id, participant.delegate_id
                   FROM platform_runtime.task_participants participant
                   JOIN platform_runtime.human_tasks task ON task.id = participant.task_id
                   WHERE task.instance_id = %s AND participant.state IN ('active','completed')
                     AND (%s::text[] IS NULL OR task.node_id = ANY(%s::text[]))""",
                (instance_id, nodes, nodes),
            ).fetchall()
            return {value for row in rows for value in row if value is not None}

        for recipient in recipients:
            kind = recipient["kind"]
            if kind == "applicant" and applicant is not None:
                result.add(applicant)
            elif kind == "applicant_unit_leader" and applicant is not None:
                row = connection.execute(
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
                       SELECT leader FROM chain WHERE leader IS NOT NULL ORDER BY depth LIMIT 1""",
                    (applicant,),
                ).fetchone()
                if row is not None:
                    result.add(row[0])
            elif kind == "participants":
                result |= handlers(None)
                if applicant is not None:
                    result.add(applicant)
            elif kind == "node_handlers":
                result |= handlers(list(recipient["node_ids"]))
            elif kind == "person":
                result |= {UUID(str(value)) for value in recipient["user_ids"]}
            elif kind == "org_unit":
                units = [str(value) for value in recipient["unit_ids"]]
                query = (
                    """WITH RECURSIVE tree(id) AS (
                           SELECT id FROM platform_organization.organization_units WHERE id = ANY(%s::uuid[])
                           UNION SELECT child.id FROM platform_organization.organization_units child
                           JOIN tree ON child.parent_id = tree.id)
                       SELECT DISTINCT platform_user_id FROM platform_organization.organization_memberships
                       WHERE organization_unit_id IN (SELECT id FROM tree) AND status = 'active'"""
                    if recipient.get("include_descendants")
                    else """SELECT DISTINCT platform_user_id FROM platform_organization.organization_memberships
                       WHERE organization_unit_id = ANY(%s::uuid[]) AND status = 'active'"""
                )
                result |= {row[0] for row in connection.execute(query, (units,)).fetchall()}
        return result


OUTCOME_LABELS = {
    "approved": "通过",
    "approve": "通过",
    "rejected": "驳回",
    "reject": "驳回",
    "returned": "退回",
    "return": "退回",
    "completed": "完成",
    "complete": "完成",
    "submitted": "提交",
    "submit": "提交",
}


def outcome_label(outcome: object) -> str:
    return OUTCOME_LABELS.get(str(outcome).lower(), "处理") if outcome else "处理"


def format_message(
    business: str, instance_id: UUID, node_name: str, actor_name: str | None, outcome: object
) -> str:
    return (
        f"{business}：流程「编号 {str(instance_id)[:8]}」的节点「{node_name}」"
        f"已由{actor_name or '未命名用户'}{outcome_label(outcome)}"
    )


def _node_config(blueprint: dict[str, Any] | None, node_id: str) -> dict[str, Any] | None:
    if not blueprint:
        return None
    for task in (blueprint.get("runtime_definition") or {}).get("human_tasks", []):
        if task.get("node_id") == node_id:
            value = task.get("completion_notification")
            return value if isinstance(value, dict) else None
    return None
