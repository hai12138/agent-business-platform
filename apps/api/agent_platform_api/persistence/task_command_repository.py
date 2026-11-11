from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from uuid import UUID, uuid4

from psycopg import Connection
from psycopg.types.json import Jsonb

from agent_platform_api.runtime.domain import (
    BusinessInstance,
    CommandReceipt,
    RuntimeConflict,
    RuntimeEvent,
    RuntimeNotFound,
)
from agent_platform_api.runtime.task_commands import TaskCommand
from agent_platform_api.runtime.task_lifecycle import OPEN
from agent_platform_api.runtime.tasks import HumanTask

from .connection import platform_connection
from .runtime_events import PostgresRuntimeEvents
from .runtime_repository import PostgresRuntimeRepository
from .task_repository import PostgresTaskRepository


class PostgresTaskCommandRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        self.runtime, self.tasks = PostgresRuntimeRepository(dsn), PostgresTaskRepository(dsn)

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self._dsn):
            yield

    def command(self, command_id: UUID) -> TaskCommand:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload FROM platform_runtime.task_commands WHERE id = %s", (command_id,)
            ).fetchone()
            if row is None:
                raise RuntimeNotFound("task_command_not_found")
            return TaskCommand.model_validate(row[0])

    def participant_origin(self, task_id: UUID, participant_id: UUID) -> str | None:
        """Read immutable successful creation evidence, not a caller-supplied eligibility tag."""
        needle = Jsonb([{"id": str(participant_id)}])
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                """SELECT t.payload->'request'->>'action'
                   FROM platform_runtime.task_commands t
                   JOIN platform_runtime.commands c ON c.id = t.id
                   WHERE t.task_id = %s AND c.state = 'succeeded'
                     AND (t.payload->'after'->'participants') @> %s
                     AND NOT ((t.payload->'before'->'participants') @> %s)
                   LIMIT 2""",
                (task_id, needle, needle),
            ).fetchall()
        if len(rows) > 1:
            raise RuntimeConflict("ambiguous_participant_origin")
        if not rows:
            return None
        origin = rows[0][0]
        if origin not in ("claim", "transfer", "add_participant"):
            raise RuntimeConflict("unverified_participant_origin")
        return str(origin)

    def reserve(self, receipt: CommandReceipt, command: TaskCommand) -> None:
        with platform_connection(self._dsn) as connection:
            current = self.tasks.task(command.before.id)
            instance = self.runtime.instance(command.instance_id)
            if (
                command.id != receipt.id
                or receipt.kind != "task"
                or receipt.state != "pending"
                or receipt.target_id != current.id
                or command.before != current
                or current.pending_command_id is not None
                or current.state in ("completed", "cancelled", "intervention_required")
                or instance.id != current.instance_id
                or instance.revision != command.instance_revision
                or instance.workflow_state != "running"
                or (receipt.business_id, receipt.version_id)
                != (instance.business_id, instance.version_id)
            ):
                raise RuntimeConflict("task_command_reservation_conflict")
            unresolved = connection.execute(
                """SELECT 1 FROM platform_runtime.task_commands t
                   JOIN platform_runtime.commands c ON c.id = t.id
                   WHERE t.instance_id = %s
                     AND c.state IN ('pending', 'dispatching', 'outcome_unknown')
                   LIMIT 1""",
                (instance.id,),
            ).fetchone()
            if unresolved:
                raise RuntimeConflict("instance_command_pending")
            self.runtime.store_receipt(receipt)
            connection.execute(
                """INSERT INTO platform_runtime.task_commands (id, instance_id, task_id, payload)
                   VALUES (%s, %s, %s, %s)""",
                (command.id, instance.id, current.id, Jsonb(command.model_dump(mode="json"))),
            )
            changed = connection.execute(
                """UPDATE platform_runtime.human_tasks SET pending_command_id = %s,
                   revision = revision + 1, updated_at = clock_timestamp()
                   WHERE id = %s AND revision = %s AND pending_command_id IS NULL""",
                (command.id, current.id, current.revision),
            )
            if changed.rowcount != 1:
                raise RuntimeConflict("task_revision_conflict")
            event_id = uuid4()
            connection.execute(
                """INSERT INTO platform_runtime.events
                   (id, aggregate_id, instance_id, business_id, version_id, actor_id, event_type,
                    revision, command_id, trace_id, occurred_at, source)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'human')""",
                (
                    event_id,
                    current.id,
                    instance.id,
                    instance.business_id,
                    instance.version_id,
                    receipt.actor_id,
                    "task.action_requested",
                    current.revision + 1,
                    receipt.id,
                    receipt.trace_id,
                    receipt.created_at,
                ),
            )
            connection.execute(
                "INSERT INTO platform_runtime.outbox (event_id) VALUES (%s)", (event_id,)
            )

    def advance(
        self, receipt: CommandReceipt, state: str, *, error_code: str | None = None
    ) -> CommandReceipt:
        with platform_connection(self._dsn) as connection:
            command = self.command(receipt.id)
            task = self.tasks.task(command.before.id)
            instance = self.runtime.instance(command.instance_id)
            if (
                receipt.kind != "task"
                or receipt.target_id != task.id
                or task.pending_command_id != receipt.id
                or task.revision != command.before.revision + 1
                or instance.revision != command.instance_revision
            ):
                raise RuntimeConflict("task_command_reservation_conflict")
            updated = self.runtime.advance(receipt, state, error_code=error_code)
            if state not in ("succeeded", "failed"):
                return updated
            proposed = command.after if state == "succeeded" else command.before
            final = proposed.model_copy(
                update={
                    "revision": task.revision + 1,
                    "pending_command_id": None,
                    "updated_at": datetime.now(UTC),
                    "error_code": error_code,
                }
            )
            self.save_task(task, final)
            cancelled = state == "succeeded" and command.engine_action == "cancel"
            if state == "succeeded" and (command.fields != instance.fields or cancelled):
                changed = connection.execute(
                    """UPDATE platform_runtime.instances SET fields = %s, revision = revision + 1,
                       workflow_state = CASE WHEN %s THEN 'cancelled' ELSE workflow_state END,
                       updated_at = clock_timestamp() WHERE id = %s AND revision = %s""",
                    (Jsonb(command.fields), cancelled, instance.id, instance.revision),
                )
                if changed.rowcount != 1:
                    raise RuntimeConflict("instance_revision_conflict")
            if cancelled:
                self._cancel_instance_tasks(connection, updated, instance, final.updated_at)
            event = RuntimeEvent(
                id=uuid4(),
                aggregate_id=task.id,
                instance_id=instance.id,
                business_id=instance.business_id,
                version_id=instance.version_id,
                actor_id=receipt.actor_id,
                event_type=command.event_type if state == "succeeded" else "task.action_failed",
                revision=final.revision,
                command_id=receipt.id,
                trace_id=receipt.trace_id,
                occurred_at=final.updated_at,
                source="human",
                node_id=task.node_id,
                outcome=command.outcome if state == "succeeded" else None,
                error_code=error_code,
            )
            events = PostgresRuntimeEvents(self._dsn)
            if state == "succeeded" and event.event_type != "task.action_executed":
                action_event = event.model_copy(
                    update={
                        "id": uuid4(),
                        "event_type": "task.action_executed",
                    }
                )
                events.append(action_event)
                event = event.model_copy(update={"cause_event_id": action_event.id})
            events.append(event)
            return updated

    def _cancel_instance_tasks(
        self, connection: Connection, updated: CommandReceipt, instance: BusinessInstance,
        at: datetime,
    ) -> None:
        """Shared by the task `cancel` action and the admin terminate command."""
        remaining = connection.execute(
            """SELECT id FROM platform_runtime.human_tasks WHERE instance_id = %s
               AND state NOT IN ('completed', 'cancelled') ORDER BY id""",
            (instance.id,),
        ).fetchall()
        for row in remaining:
            before = self.tasks.task(row[0])
            after = before.model_copy(
                update={
                    "state": "cancelled",
                    "revision": before.revision + 1,
                    "pending_command_id": None,
                    "updated_at": at,
                    "participants": tuple(
                        p.model_copy(update={"state": "closed"}) if p.state in OPEN else p
                        for p in before.participants
                    ),
                }
            )
            self.save_task(before, after)
            self.record_cancellation(updated, after.id, instance.id, after.revision)
        self.record_cancellation(updated, instance.id, instance.id, instance.revision + 1)

    def terminate_instance(self, receipt: CommandReceipt) -> CommandReceipt:
        """Engine cancel is proven; close the instance and every non-terminal task."""
        with platform_connection(self._dsn) as connection:
            instance = self.runtime.instance(receipt.target_id)
            updated = self.runtime.advance(receipt, "succeeded")
            changed = connection.execute(
                """UPDATE platform_runtime.instances SET workflow_state = 'cancelled',
                   revision = revision + 1, updated_at = clock_timestamp()
                   WHERE id = %s AND revision = %s""",
                (instance.id, instance.revision),
            )
            if changed.rowcount != 1:
                raise RuntimeConflict("instance_revision_conflict")
            self._cancel_instance_tasks(connection, updated, instance, datetime.now(UTC))
            return updated

    def record_cancellation(
        self, receipt: CommandReceipt, aggregate: UUID, instance_id: UUID, revision: int
    ) -> None:
        with platform_connection(self._dsn) as connection:
            event_id = uuid4()
            connection.execute(
                """INSERT INTO platform_runtime.events
                   (id, aggregate_id, instance_id, business_id, version_id, actor_id, event_type,
                    revision, command_id, trace_id, occurred_at, source)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, clock_timestamp(), 'human')""",
                (
                    event_id,
                    aggregate,
                    instance_id,
                    receipt.business_id,
                    receipt.version_id,
                    receipt.actor_id,
                    "instance.cancelled" if aggregate == instance_id else "task.cancelled",
                    revision,
                    receipt.id,
                    receipt.trace_id,
                ),
            )
            connection.execute(
                "INSERT INTO platform_runtime.outbox (event_id) VALUES (%s)", (event_id,)
            )

    def save_task(self, before: HumanTask, after: HumanTask) -> None:
        """Save an exact trusted transition without deleting closed/completed participant facts."""
        with platform_connection(self._dsn) as connection:
            if self.tasks.task(before.id) != before:
                raise RuntimeConflict("task_revision_conflict")
            immutable = ("id", "instance_id", "engine_task_id", "node_id", "created_at")
            if any(getattr(before, key) != getattr(after, key) for key in immutable):
                raise RuntimeConflict("task_association_conflict")
            if not {p.id for p in before.participants} <= {p.id for p in after.participants}:
                raise RuntimeConflict("participant_history_must_be_retained")
            connection.execute(
                """UPDATE platform_runtime.human_tasks SET state = %s, candidate_ids = %s,
                   pending_command_id = %s, revision = %s, error_code = %s, updated_at = %s
                   WHERE id = %s AND revision = %s""",
                (
                    after.state,
                    list(after.candidate_ids),
                    after.pending_command_id,
                    after.revision,
                    after.error_code,
                    after.updated_at,
                    before.id,
                    before.revision,
                ),
            )
            old = {p.id: p for p in before.participants}
            for work in after.participants:
                previous = old.get(work.id)
                if previous == work:
                    continue
                if previous is None:
                    connection.execute(
                        """INSERT INTO platform_runtime.task_participants
                           (id, task_id, user_id, placement, state, delegate_id, delegated_outcome,
                            outcome, "order") VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                        (
                            work.id,
                            after.id,
                            work.user_id,
                            work.placement,
                            work.state,
                            work.delegate_id,
                            work.delegated_outcome,
                            work.outcome,
                            work.order,
                        ),
                    )
                else:
                    if (previous.user_id, previous.placement, previous.order) != (
                        work.user_id,
                        work.placement,
                        work.order,
                    ):
                        raise RuntimeConflict("participant_identity_conflict")
                    connection.execute(
                        """UPDATE platform_runtime.task_participants
                           SET state = %s, delegate_id = %s,
                           delegated_outcome = %s, outcome = %s WHERE id = %s AND task_id = %s""",
                        (
                            work.state,
                            work.delegate_id,
                            work.delegated_outcome,
                            work.outcome,
                            work.id,
                            after.id,
                        ),
                    )
