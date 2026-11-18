from datetime import UTC, datetime
from uuid import UUID, uuid4

from agent_platform_api.runtime.domain import BusinessInstance, RuntimeConflict, RuntimeEvent
from agent_platform_api.runtime.observation import TimerOccurrence

from .connection import platform_connection, platform_shared_latch
from .runtime_events import PostgresRuntimeEvents
from .runtime_repository import PostgresRuntimeRepository


class PostgresRuntimeObservations:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def observe(
        self,
        expected: BusinessInstance,
        timers: tuple[TimerOccurrence, ...],
        *,
        completed: bool,
        trace_id: UUID,
        human_tasks: tuple[tuple[str, str], ...] = (),
    ) -> bool:
        if self._nothing_to_write(
            expected, timers, completed=completed, human_tasks=human_tasks
        ):
            return False
        with platform_connection(self._dsn) as connection:
            runtime = PostgresRuntimeRepository(self._dsn)
            if runtime.instance(expected.id) != expected:
                return False
            seen: set[str] = set()
            for engine_task_id, node_id in human_tasks:
                row = connection.execute(
                    """SELECT 1 FROM platform_runtime.human_tasks WHERE engine_task_id = %s
                       AND instance_id = %s AND node_id = %s AND state = 'completed'
                       AND pending_command_id IS NULL""",
                    (engine_task_id, expected.id, node_id),
                ).fetchone()
                if row is None or engine_task_id in seen:
                    raise RuntimeConflict("engine_human_history_unverified")
                seen.add(engine_task_id)
            if connection.execute(
                """SELECT 1 FROM platform_runtime.task_commands t
                   JOIN platform_runtime.commands c ON c.id = t.id WHERE t.instance_id = %s
                   AND c.state IN ('pending', 'dispatching', 'outcome_unknown') LIMIT 1""",
                (expected.id,),
            ).fetchone():
                return False
            applied = False
            for timer in timers:
                prior = connection.execute(
                    """SELECT node_id FROM platform_runtime.events WHERE instance_id = %s
                       AND event_type = 'timer.fired' AND engine_occurrence_id = %s""",
                    (expected.id, timer.id),
                ).fetchone()
                if prior:
                    if prior[0] != timer.node_id:
                        raise RuntimeConflict("engine_occurrence_conflict")
                    continue
                instance = runtime.instance(expected.id)
                PostgresRuntimeEvents(self._dsn).append(
                    RuntimeEvent(
                        id=uuid4(),
                        aggregate_id=instance.id,
                        instance_id=instance.id,
                        business_id=instance.business_id,
                        version_id=instance.version_id,
                        actor_id=None,
                        event_type="timer.fired",
                        revision=instance.revision,
                        command_id=None,
                        trace_id=trace_id,
                        occurred_at=timer.ended_at,
                        source="engine",
                        engine_occurrence_id=timer.id,
                        node_id=timer.node_id,
                    )
                )
                applied = True
            if completed:
                applied = self.complete(runtime.instance(expected.id), trace_id=trace_id) or applied
            return applied

    def _nothing_to_write(
        self,
        expected: BusinessInstance,
        timers: tuple[TimerOccurrence, ...],
        *,
        completed: bool,
        human_tasks: tuple[tuple[str, str], ...],
    ) -> bool:
        """Read-only, shared latch: True only when observe() would return False without writing.

        Anything that could write or raise (an unverified human task, a conflicting or new timer
        occurrence, a possible completion) is left to the exclusive path unchanged.
        """
        with platform_shared_latch(), platform_connection(self._dsn) as connection:
            if PostgresRuntimeRepository(self._dsn).instance(expected.id) != expected:
                return True
            seen: set[str] = set()
            for engine_task_id, node_id in human_tasks:
                row = connection.execute(
                    """SELECT 1 FROM platform_runtime.human_tasks WHERE engine_task_id = %s
                       AND instance_id = %s AND node_id = %s AND state = 'completed'
                       AND pending_command_id IS NULL""",
                    (engine_task_id, expected.id, node_id),
                ).fetchone()
                if row is None or engine_task_id in seen:
                    return False
                seen.add(engine_task_id)
            if connection.execute(
                """SELECT 1 FROM platform_runtime.task_commands t
                   JOIN platform_runtime.commands c ON c.id = t.id WHERE t.instance_id = %s
                   AND c.state IN ('pending', 'dispatching', 'outcome_unknown') LIMIT 1""",
                (expected.id,),
            ).fetchone():
                return True
            for timer in timers:
                prior = connection.execute(
                    """SELECT node_id FROM platform_runtime.events WHERE instance_id = %s
                       AND event_type = 'timer.fired' AND engine_occurrence_id = %s""",
                    (expected.id, timer.id),
                ).fetchone()
                if prior is None or prior[0] != timer.node_id:
                    return False
            if completed and expected.workflow_state in ("running", "intervention_required"):
                return False
            return True

    def complete(self, expected: BusinessInstance, *, trace_id: UUID) -> bool:
        with platform_connection(self._dsn) as connection:
            instance = PostgresRuntimeRepository(self._dsn).instance(expected.id)
            if instance != expected or instance.workflow_state not in (
                "running",
                "intervention_required",
            ):
                return False
            if connection.execute(
                """SELECT 1 FROM platform_runtime.human_tasks WHERE instance_id = %s
                   AND state NOT IN ('completed', 'cancelled') LIMIT 1""",
                (instance.id,),
            ).fetchone():
                return False
            if connection.execute(
                """SELECT 1 FROM platform_runtime.task_commands t
                   JOIN platform_runtime.commands c ON c.id = t.id WHERE t.instance_id = %s
                   AND c.state IN ('pending', 'dispatching', 'outcome_unknown') LIMIT 1""",
                (instance.id,),
            ).fetchone():
                return False
            connection.execute(
                """UPDATE platform_runtime.instances SET workflow_state = 'completed',
                   revision = revision + 1, updated_at = clock_timestamp() WHERE id = %s""",
                (instance.id,),
            )
            PostgresRuntimeEvents(self._dsn).append(
                RuntimeEvent(
                    id=uuid4(),
                    aggregate_id=instance.id,
                    instance_id=instance.id,
                    business_id=instance.business_id,
                    version_id=instance.version_id,
                    actor_id=None,
                    event_type="instance.completed",
                    revision=instance.revision + 1,
                    command_id=None,
                    trace_id=trace_id,
                    occurred_at=datetime.now(UTC),
                    source="engine",
                    engine_occurrence_id=instance.process_instance_id,
                )
            )
            return True
