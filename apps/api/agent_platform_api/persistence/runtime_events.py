"""One transaction for the runtime fact, its explicit status effect, and Outbox."""

from uuid import uuid4

from psycopg.rows import dict_row

from agent_platform_api.runtime.domain import BusinessInstance, RuntimeConflict, RuntimeEvent
from agent_platform_api.runtime.status import resolve_business_status

from .business_repository import PostgresBusinessRepository
from .connection import platform_connection


class PostgresRuntimeEvents:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def append(self, event: RuntimeEvent, *, apply_mapping: bool = True) -> None:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            instance = None
            if event.instance_id is not None:
                row = connection.execute(
                    "SELECT * FROM platform_runtime.instances WHERE id = %s FOR UPDATE",
                    (event.instance_id,),
                ).fetchone()
                if row is None:
                    raise RuntimeConflict("event_instance_not_found")
                instance = BusinessInstance.model_validate(row)
                if (instance.business_id, instance.version_id) != (
                    event.business_id,
                    event.version_id,
                ):
                    raise RuntimeConflict("event_version_conflict")
            connection.execute(
                """INSERT INTO platform_runtime.events
                   (id, aggregate_id, instance_id, business_id, version_id, actor_id, event_type,
                    revision, command_id, trace_id, occurred_at, source, node_id, outcome,
                    cause_event_id, from_status_id, to_status_id, error_code, engine_occurrence_id)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                           %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                (
                    event.id,
                    event.aggregate_id,
                    event.instance_id,
                    event.business_id,
                    event.version_id,
                    event.actor_id,
                    event.event_type,
                    event.revision,
                    event.command_id,
                    event.trace_id,
                    event.occurred_at,
                    event.source,
                    event.node_id,
                    event.outcome,
                    event.cause_event_id,
                    event.from_status_id,
                    event.to_status_id,
                    event.error_code,
                    event.engine_occurrence_id,
                ),
            )
            connection.execute(
                "INSERT INTO platform_runtime.outbox (event_id) VALUES (%s)", (event.id,)
            )
            if instance is None or not apply_mapping:
                return
            version = PostgresBusinessRepository(self._dsn).version(
                instance.business_id, instance.version_id
            )
            result = resolve_business_status(
                version.blueprint,
                instance.business_status_id,
                event.event_type,
                event.node_id,
                event.outcome,
                instance.fields,
            )
            if result.error_code is None and result.status_id == instance.business_status_id:
                return
            revision = instance.revision
            if result.error_code is None:
                connection.execute(
                    """UPDATE platform_runtime.instances SET business_status_id = %s,
                       revision = revision + 1, updated_at = clock_timestamp() WHERE id = %s""",
                    (result.status_id, instance.id),
                )
                revision += 1
            derived = event.model_copy(
                update={
                    "id": uuid4(),
                    "aggregate_id": instance.id,
                    "actor_id": None,
                    "source": "system",
                    "revision": revision,
                    "cause_event_id": event.id,
                    "engine_occurrence_id": None,
                    "event_type": "intervention.required"
                    if result.error_code
                    else "business.status_changed",
                    "from_status_id": instance.business_status_id,
                    "to_status_id": result.status_id,
                    "error_code": result.error_code,
                }
            )
            # Derived diagnostics never recursively manufacture another diagnosis or transition.
            self.append(derived, apply_mapping=False)
