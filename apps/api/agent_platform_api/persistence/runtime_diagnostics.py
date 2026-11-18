from datetime import UTC, datetime
from uuid import UUID, uuid4

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from agent_platform_api.runtime.diagnostics import DiagnosticScope, RuntimeDiagnostic
from agent_platform_api.runtime.domain import RuntimeEvent
from agent_platform_api.runtime.failures import RuntimeFailure

from .connection import platform_connection, platform_shared_latch
from .runtime_events import PostgresRuntimeEvents
from .runtime_repository import PostgresRuntimeRepository


class PostgresRuntimeDiagnostics:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def current(self, instance_id: UUID) -> tuple[RuntimeDiagnostic, ...]:
        with (
            platform_shared_latch(),
            platform_connection(self._dsn, row_factory=dict_row) as connection,
        ):
            rows = connection.execute(
                """SELECT DISTINCT ON (scope) * FROM platform_runtime.diagnostics
                   WHERE instance_id = %s ORDER BY scope, revision DESC""",
                (instance_id,),
            ).fetchall()
            return tuple(RuntimeDiagnostic.model_validate(row) for row in rows)

    def history(self, instance_id: UUID) -> tuple[RuntimeDiagnostic, ...]:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            rows = connection.execute(
                """SELECT * FROM platform_runtime.diagnostics WHERE instance_id = %s
                   ORDER BY created_at, scope, revision""",
                (instance_id,),
            ).fetchall()
            return tuple(RuntimeDiagnostic.model_validate(row) for row in rows)

    def _decide(
        self, instance_id: UUID, scope: DiagnosticScope, failure: RuntimeFailure | None
    ) -> tuple[bool, RuntimeDiagnostic | None]:
        """Read-only: (True, previous) when record() would return without writing."""
        instance = PostgresRuntimeRepository(self._dsn).instance(instance_id)
        previous = next((item for item in self.current(instance_id) if item.scope == scope), None)
        if (
            scope == "timer_execution"
            and failure is None
            and previous
            and previous.failure
            and instance.workflow_state != "completed"
        ):
            return True, previous
        if previous is None and failure is None or previous and previous.failure == failure:
            return True, previous
        return False, previous

    def record(
        self,
        instance_id: UUID,
        scope: DiagnosticScope,
        failure: RuntimeFailure | None,
        *,
        trace_id: UUID,
    ) -> RuntimeDiagnostic | None:
        with platform_shared_latch():
            settled, unchanged = self._decide(instance_id, scope, failure)
        if settled:
            return unchanged
        with platform_connection(self._dsn) as connection:
            instance = PostgresRuntimeRepository(self._dsn).instance(instance_id)
            previous = next(
                (item for item in self.current(instance_id) if item.scope == scope), None
            )
            if (
                scope == "timer_execution"
                and failure is None
                and previous
                and previous.failure
                and instance.workflow_state != "completed"
            ):
                # Disappearance of a dead-letter job is not proof of a repaired execution.
                return previous
            if previous is None and failure is None or previous and previous.failure == failure:
                return previous
            now, identifier, event_id = datetime.now(UTC), uuid4(), uuid4()
            revision = previous.revision + 1 if previous else 1
            fact = RuntimeDiagnostic(
                id=identifier,
                instance_id=instance_id,
                scope=scope,
                revision=revision,
                failure=failure,
                event_id=event_id,
                created_at=now,
            )
            PostgresRuntimeEvents(self._dsn).append(
                RuntimeEvent(
                    id=event_id,
                    aggregate_id=identifier,
                    instance_id=instance_id,
                    business_id=instance.business_id,
                    version_id=instance.version_id,
                    actor_id=None,
                    event_type="runtime.diagnostic_changed"
                    if failure
                    else "runtime.diagnostic_resolved",
                    revision=revision,
                    command_id=None,
                    trace_id=trace_id,
                    occurred_at=now,
                    source="system",
                    cause_event_id=previous.event_id if previous else None,
                    error_code=failure.code if failure else None,
                ),
                apply_mapping=False,
            )
            connection.execute(
                """INSERT INTO platform_runtime.diagnostics
                   (id, instance_id, scope, revision, failure, event_id, created_at)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                (
                    identifier,
                    instance_id,
                    scope,
                    revision,
                    Jsonb(failure.model_dump(mode="json")) if failure else None,
                    event_id,
                    now,
                ),
            )
            return fact
