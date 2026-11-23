from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid4

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from agent_platform_api.capability.errors import CapabilityConflict, CapabilityNotFound
from agent_platform_api.capability.invocation import Invocation
from agent_platform_api.capability.workflow_types import WorkflowCapabilityOccurrence
from agent_platform_api.runtime.domain import BusinessInstance, FieldValue, RuntimeEvent

from .connection import platform_connection
from .invocation_repository import PostgresInvocationRepository
from .runtime_events import PostgresRuntimeEvents
from .runtime_repository import PostgresRuntimeRepository


class PostgresCapabilityWorkflowRepository:
    """Trusted workflow bridge facts and Timeline/Outbox effects in one platform transaction."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self._dsn):
            yield

    def get(self, identifier: UUID) -> WorkflowCapabilityOccurrence:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                "SELECT * FROM platform_capability_workflow.occurrences WHERE id=%s FOR UPDATE",
                (identifier,),
            ).fetchone()
        if row is None:
            raise CapabilityNotFound("workflow_occurrence_not_found")
        return WorkflowCapabilityOccurrence.model_validate(row)

    def find(self, instance_id: UUID, occurrence_id: str) -> WorkflowCapabilityOccurrence | None:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                """SELECT * FROM platform_capability_workflow.occurrences
                WHERE instance_id=%s AND occurrence_id=%s FOR UPDATE""",
                (instance_id, occurrence_id),
            ).fetchone()
        return WorkflowCapabilityOccurrence.model_validate(row) if row else None

    def list(self, instance_id: UUID) -> tuple[WorkflowCapabilityOccurrence, ...]:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            rows = connection.execute(
                """SELECT * FROM platform_capability_workflow.occurrences
                WHERE instance_id=%s ORDER BY created_at,id""",
                (instance_id,),
            ).fetchall()
        return tuple(WorkflowCapabilityOccurrence.model_validate(row) for row in rows)

    def reconciled(
        self, instance_id: UUID, occurrences: tuple[tuple[str, str], ...], *, completed: bool = True
    ) -> bool:
        with self.transaction():
            links = self.list(instance_id)
            expected = set(occurrences)
            if len(expected) != len(occurrences):
                return False
            matched = {
                (link.occurrence_id, link.node_id) for link in links if link.state == "resumed"
            }
            permitted = ("resumed",) if completed else ("resumed", "waiting")
            return expected == matched and all(link.state in permitted for link in links)

    def attach(
        self,
        instance: BusinessInstance,
        invocation: Invocation,
        *,
        occurrence_id: str,
        execution_id: str,
    ) -> WorkflowCapabilityOccurrence:
        with self.transaction():
            current = PostgresRuntimeRepository(self._dsn).instance(instance.id)
            actual = PostgresInvocationRepository(self._dsn).get(invocation.id)
            command = actual.command
            if (
                current != instance
                or actual != invocation
                or (
                    command.instance_id,
                    command.business_id,
                    command.business_version_id,
                    command.deployment_id,
                    command.initiated_by,
                )
                != (
                    instance.id,
                    instance.business_id,
                    instance.version_id,
                    instance.deployment_id,
                    instance.applicant_id,
                )
            ):
                raise CapabilityConflict("workflow_invocation_association")
            prior = self.find(instance.id, occurrence_id)
            if prior:
                if (prior.invocation_id, prior.execution_id, prior.node_id) != (
                    invocation.id,
                    execution_id,
                    command.node_id,
                ):
                    raise CapabilityConflict("workflow_occurrence_conflict")
                return prior
            now = datetime.now(UTC)
            value = WorkflowCapabilityOccurrence(
                id=uuid4(),
                instance_id=instance.id,
                invocation_id=invocation.id,
                occurrence_id=occurrence_id,
                execution_id=execution_id,
                node_id=command.node_id or "",
                state="waiting",
                revision=1,
                created_at=now,
                updated_at=now,
            )
            with platform_connection(self._dsn) as connection:
                connection.execute(
                    """INSERT INTO platform_capability_workflow.occurrences
                    (id,instance_id,invocation_id,occurrence_id,execution_id,node_id,state,revision,created_at,updated_at)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (
                        value.id,
                        value.instance_id,
                        value.invocation_id,
                        value.occurrence_id,
                        value.execution_id,
                        value.node_id,
                        value.state,
                        value.revision,
                        now,
                        now,
                    ),
                )
            self._event(value, "capability.waiting")
            return value

    def claim(
        self, identifier: UUID, *, patch: dict[str, FieldValue]
    ) -> WorkflowCapabilityOccurrence | None:
        with self.transaction():
            value = self.get(identifier)
            instance = PostgresRuntimeRepository(self._dsn).instance(value.instance_id)
            invocation = PostgresInvocationRepository(self._dsn).get(value.invocation_id)
            if (
                value.state != "waiting"
                or invocation.state != "verified"
                or instance.workflow_state != "running"
            ):
                return None
            with platform_connection(self._dsn, row_factory=dict_row) as connection:
                row = connection.execute(
                    """UPDATE platform_capability_workflow.occurrences SET state='resuming',
                    revision=revision+1,updated_at=clock_timestamp()
                    WHERE id=%s AND revision=%s RETURNING *""",
                    (value.id, value.revision),
                ).fetchone()
                if row is None:
                    raise CapabilityConflict("workflow_occurrence_conflict")
                connection.execute(
                    """UPDATE platform_runtime.instances SET fields=fields || %s,
                    revision=revision+1,updated_at=clock_timestamp() WHERE id=%s AND revision=%s""",
                    (Jsonb(patch), instance.id, instance.revision),
                )
            updated = WorkflowCapabilityOccurrence.model_validate(row)
            self._event(updated, "capability.resume_requested")
            return updated

    def advance(
        self, expected: WorkflowCapabilityOccurrence, state: Literal["unknown", "resumed"]
    ) -> WorkflowCapabilityOccurrence:
        with self.transaction():
            current = self.get(expected.id)
            if current != expected or state not in {
                "resuming": {"unknown", "resumed"},
                "unknown": {"resumed"},
            }.get(current.state, set()):
                raise CapabilityConflict("workflow_occurrence_conflict")
            with platform_connection(self._dsn, row_factory=dict_row) as connection:
                row = connection.execute(
                    """UPDATE platform_capability_workflow.occurrences SET state=%s,
                    revision=revision+1,updated_at=clock_timestamp()
                    WHERE id=%s AND revision=%s RETURNING *""",
                    (state, current.id, current.revision),
                ).fetchone()
            updated = WorkflowCapabilityOccurrence.model_validate(row)
            self._event(
                updated, "capability." + ("resumed" if state == "resumed" else "resume_unknown")
            )
            return updated

    def _event(self, value: WorkflowCapabilityOccurrence, event_type: str) -> None:
        invocation = PostgresInvocationRepository(self._dsn).get(value.invocation_id)
        command = invocation.command
        PostgresRuntimeEvents(self._dsn).append(
            RuntimeEvent(
                id=uuid4(),
                aggregate_id=invocation.id,
                instance_id=value.instance_id,
                business_id=command.business_id,
                version_id=command.business_version_id,
                actor_id=None,
                event_type=event_type,
                revision=value.revision,
                command_id=None,
                trace_id=command.trace_id,
                occurred_at=value.updated_at,
                source="system",
                node_id=value.node_id,
                engine_occurrence_id=value.occurrence_id,
            )
        )
