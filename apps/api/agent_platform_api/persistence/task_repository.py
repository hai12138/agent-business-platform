from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from typing import Any
from uuid import UUID, uuid4

from psycopg.rows import dict_row

from agent_platform_api.request_scope import memoized
from agent_platform_api.runtime.domain import RuntimeConflict, RuntimeEvent, RuntimeNotFound
from agent_platform_api.runtime.tasks import HumanTask, TaskParticipant

from .connection import platform_connection
from .runtime_events import PostgresRuntimeEvents
from .runtime_repository import PostgresRuntimeRepository


class PostgresTaskRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self._dsn):
            yield

    def find_engine_task(self, engine_task_id: str) -> HumanTask | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT id FROM platform_runtime.human_tasks WHERE engine_task_id = %s",
                (engine_task_id,),
            ).fetchone()
            return self.task(row[0]) if row else None

    @staticmethod
    def _task(row: dict[str, Any], participants: Iterable[dict[str, Any]]) -> HumanTask:
        return HumanTask.model_validate(
            {
                **row,
                "participants": tuple(TaskParticipant.model_validate(p) for p in participants),
            }
        )

    def task(self, task_id: UUID) -> HumanTask:
        return memoized(("human_task", self._dsn, task_id), lambda: self._task_by_id(task_id))

    def _task_by_id(self, task_id: UUID) -> HumanTask:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                "SELECT * FROM platform_runtime.human_tasks WHERE id = %s", (task_id,)
            ).fetchone()
            if row is None:
                raise RuntimeNotFound("task_not_found")
            participants = connection.execute(
                """SELECT id, user_id, placement, state, delegate_id, delegated_outcome,
                          outcome, "order" FROM platform_runtime.task_participants
                   WHERE task_id = %s ORDER BY "order", id""",
                (task_id,),
            ).fetchall()
            return self._task(row, participants)

    def store_task(self, task: HumanTask, *, trace_id: UUID) -> None:
        with platform_connection(self._dsn) as connection:
            connection.execute(
                """INSERT INTO platform_runtime.human_tasks
                   (id, instance_id, engine_task_id, node_id, state, candidate_ids,
                    pending_command_id, revision, error_code, created_at, updated_at)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                (
                    task.id,
                    task.instance_id,
                    task.engine_task_id,
                    task.node_id,
                    task.state,
                    list(task.candidate_ids),
                    task.pending_command_id,
                    task.revision,
                    task.error_code,
                    task.created_at,
                    task.updated_at,
                ),
            )
            for participant in task.participants:
                connection.execute(
                    """INSERT INTO platform_runtime.task_participants
                       (id, task_id, user_id, placement, state, delegate_id,
                        delegated_outcome, outcome, "order")
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                    (
                        participant.id,
                        task.id,
                        participant.user_id,
                        participant.placement,
                        participant.state,
                        participant.delegate_id,
                        participant.delegated_outcome,
                        participant.outcome,
                        participant.order,
                    ),
                )

            instance = PostgresRuntimeRepository(self._dsn).instance(task.instance_id)
            event = RuntimeEvent(
                id=uuid4(),
                aggregate_id=task.id,
                instance_id=instance.id,
                business_id=instance.business_id,
                version_id=instance.version_id,
                actor_id=None,
                event_type="task.created",
                revision=task.revision,
                command_id=None,
                trace_id=trace_id,
                occurred_at=task.created_at,
                source="engine",
                node_id=task.node_id,
            )
            events = PostgresRuntimeEvents(self._dsn)
            events.append(event)
            if task.participants or task.error_code:
                events.append(
                    event.model_copy(
                        update={
                            "id": uuid4(),
                            "source": "system",
                            "cause_event_id": event.id,
                            "event_type": "intervention.required"
                            if task.error_code
                            else "task.assigned",
                            "error_code": task.error_code,
                        }
                    )
                )

    def list_tasks(
        self,
        *,
        business_id: UUID | None = None,
        instance_id: UUID | None = None,
        after_id: UUID | None = None,
        open_only: bool = False,
    ) -> tuple[HumanTask, ...]:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            selected = connection.execute(
                """SELECT t.id FROM platform_runtime.human_tasks t
                   JOIN platform_runtime.instances i ON i.id = t.instance_id
                   WHERE (%s::uuid IS NULL OR i.business_id = %s)
                   AND (%s::uuid IS NULL OR i.id = %s)
                   AND (%s::uuid IS NULL OR t.id > %s)
                   AND (NOT %s OR t.state NOT IN ('completed', 'cancelled'))
                   ORDER BY t.id LIMIT %s""",
                (
                    business_id, business_id, instance_id, instance_id, after_id, after_id,
                    open_only, 100,
                ),  # fmt: skip
            ).fetchall()
            ids = [row["id"] for row in selected]
            if not ids:
                return ()
            rows = connection.execute(
                "SELECT * FROM platform_runtime.human_tasks WHERE id = ANY(%s::uuid[])",
                (ids,),
            ).fetchall()
            participants = connection.execute(
                """SELECT task_id, id, user_id, placement, state, delegate_id,
                          delegated_outcome, outcome, "order"
                   FROM platform_runtime.task_participants
                   WHERE task_id = ANY(%s::uuid[]) ORDER BY task_id, "order", id""",
                (ids,),
            ).fetchall()
            by_id = {row["id"]: row for row in rows}
            grouped: dict[UUID, list[dict[str, Any]]] = {}
            for participant in participants:
                grouped.setdefault(participant["task_id"], []).append(
                    {key: value for key, value in participant.items() if key != "task_id"}
                )
            return tuple(
                self._task(by_id[task_id], grouped.get(task_id, ())) for task_id in ids
            )

    def resolve_assignment(self, before: HumanTask, after: HumanTask, *, trace_id: UUID) -> None:
        with platform_connection(self._dsn) as connection:
            immutable = ("id", "instance_id", "engine_task_id", "node_id", "created_at")
            runtime = PostgresRuntimeRepository(self._dsn)
            instance = runtime.instance(before.instance_id)
            if (
                self.task(before.id) != before
                or before.state != "intervention_required"
                or before.participants
                or before.candidate_ids
                or before.pending_command_id
                or after.pending_command_id
                or after.error_code
                or after.revision != before.revision + 1
                or instance.workflow_state not in ("running", "intervention_required")
                or runtime.has_pending_instance_command(instance.id)
                or any(getattr(before, key) != getattr(after, key) for key in immutable)
                or not (
                    after.state == "assigned"
                    and after.participants
                    and not after.candidate_ids
                    or after.state == "unclaimed"
                    and after.candidate_ids
                    and not after.participants
                )
            ):
                raise RuntimeConflict("assignment_recovery_conflict")
            cause = connection.execute(
                """SELECT id FROM platform_runtime.events WHERE aggregate_id = %s
                   AND event_type = 'intervention.required'
                   ORDER BY occurred_at DESC, id DESC LIMIT 1""",
                (before.id,),
            ).fetchone()
            if cause is None:
                raise RuntimeConflict("assignment_intervention_evidence_missing")
            connection.execute(
                """UPDATE platform_runtime.human_tasks SET state = %s, candidate_ids = %s,
                   revision = %s, error_code = NULL, updated_at = %s WHERE id = %s""",
                (
                    after.state,
                    list(after.candidate_ids),
                    after.revision,
                    after.updated_at,
                    after.id,
                ),
            )
            for work in after.participants:
                if (
                    work.state != "active"
                    or work.placement != "original"
                    or work.delegate_id
                    or work.outcome
                ):
                    raise RuntimeConflict("assignment_recovery_participant_conflict")
                connection.execute(
                    """INSERT INTO platform_runtime.task_participants
                       (id, task_id, user_id, placement, state, "order")
                       VALUES (%s, %s, %s, %s, %s, %s)""",
                    (work.id, after.id, work.user_id, work.placement, work.state, work.order),
                )
            resolved = RuntimeEvent(
                id=uuid4(),
                aggregate_id=after.id,
                instance_id=instance.id,
                business_id=instance.business_id,
                version_id=instance.version_id,
                actor_id=None,
                event_type="intervention.resolved",
                revision=after.revision,
                command_id=None,
                trace_id=trace_id,
                occurred_at=after.updated_at,
                source="system",
                node_id=after.node_id,
                cause_event_id=cause[0],
            )
            events = PostgresRuntimeEvents(self._dsn)
            events.append(resolved)
            events.append(
                resolved.model_copy(
                    update={
                        "id": uuid4(),
                        "event_type": "task.assigned"
                        if after.participants
                        else "task.candidates_resolved",
                        "cause_event_id": resolved.id,
                    }
                )
            )
