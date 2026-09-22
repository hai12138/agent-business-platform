from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID, uuid4

from psycopg.rows import dict_row

from agent_platform_api.runtime.domain import RuntimeEvent, RuntimeNotFound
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

    def task(self, task_id: UUID) -> HumanTask:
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
            return HumanTask.model_validate(
                {
                    **row,
                    "participants": tuple(TaskParticipant.model_validate(p) for p in participants),
                }
            )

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
