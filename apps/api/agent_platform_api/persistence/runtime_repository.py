from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID, uuid4

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from agent_platform_api.business.domain import CapabilityDeclarationV4
from agent_platform_api.business.version import BusinessVersion
from agent_platform_api.request_scope import memoized
from agent_platform_api.runtime.admission import DispatchAdmission
from agent_platform_api.runtime.domain import (
    BusinessInstance,
    CommandReceipt,
    RuntimeConflict,
    RuntimeEvent,
    RuntimeNotFound,
    WorkflowDeployment,
)
from agent_platform_api.runtime.event_order import causal_order
from agent_platform_api.runtime.returns import RETURNING_ACTIONS, ReturnCommand

from .business_repository import PostgresBusinessRepository
from .connection import platform_connection, require_standalone_dispatch
from .runtime_events import PostgresRuntimeEvents


class PostgresRuntimeRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def version(self, business_id: UUID, version_id: UUID) -> BusinessVersion:
        return PostgresBusinessRepository(self._dsn).version(business_id, version_id)

    def current_node_ids(self, instance_id: UUID) -> tuple[str, ...]:
        """Nodes with a task still open (not completed or cancelled), in creation order."""
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                """SELECT node_id FROM platform_runtime.human_tasks
                   WHERE instance_id = %s AND state NOT IN ('completed', 'cancelled')
                   ORDER BY created_at, id""",
                (instance_id,),
            ).fetchall()
        return tuple(dict.fromkeys(row[0] for row in rows))

    def start_scope(self, business_id: UUID, version_id: UUID) -> tuple[object, ...]:
        """Subjects the Business allows to start an instance (start capability declarations)."""
        blueprint = self.version(business_id, version_id).blueprint
        return tuple(
            subject
            for declaration in blueprint.capabilities
            if isinstance(declaration, CapabilityDeclarationV4)
            and declaration.authorization_requirement.workflow_operation == "start"
            for subject in declaration.authorization_requirement.any_of_subjects
        )

    def require_dispatch_boundary(self) -> None:
        require_standalone_dispatch()

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self._dsn):
            yield

    def existing(self, actor_id: UUID, key: str) -> CommandReceipt | None:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                "SELECT * FROM platform_runtime.commands WHERE actor_id = %s AND key = %s",
                (actor_id, key),
            ).fetchone()
        return CommandReceipt.model_validate(row) if row else None

    def receipt(self, receipt_id: UUID) -> CommandReceipt:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                "SELECT * FROM platform_runtime.commands WHERE id = %s", (receipt_id,)
            ).fetchone()
        if row is None:
            raise RuntimeNotFound("command_not_found")
        return CommandReceipt.model_validate(row)

    def pending_commands(self, *, after_id: UUID | None = None) -> tuple[CommandReceipt, ...]:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            rows = connection.execute(
                """SELECT * FROM platform_runtime.commands
                   WHERE state IN ('pending', 'dispatching', 'outcome_unknown')
                   AND (%s::uuid IS NULL OR id > %s)
                   ORDER BY id LIMIT %s""",
                (after_id, after_id, 100),
            ).fetchall()
        return tuple(CommandReceipt.model_validate(row) for row in rows)

    def admission(self, command_id: UUID) -> DispatchAdmission | None:
        with platform_connection(self._dsn) as connection:
            installed = connection.execute(
                "SELECT to_regclass(%s)", ("platform_runtime.command_admissions",)
            ).fetchone()
            if installed is None or installed[0] is None:
                # Pre-S5 schemas cannot enqueue guarded intents; legacy S3 remains compatible.
                return None
            row = connection.execute(
                "SELECT authority,reference_id FROM platform_runtime.command_admissions "
                "WHERE command_id=%s",
                (command_id,),
            ).fetchone()
        return DispatchAdmission(authority=row[0], reference_id=row[1]) if row else None

    def bind_admission(self, command_id: UUID, admission: DispatchAdmission) -> None:
        """Trusted enqueue transaction only; not exposed in the public HTTP contract."""
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_runtime.command_admissions "
                "(command_id,authority,reference_id) VALUES (%s,%s,%s)",
                (command_id, admission.authority, admission.reference_id),
            )

    def deployment(self, deployment_id: UUID) -> WorkflowDeployment:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                "SELECT * FROM platform_runtime.deployments WHERE id = %s", (deployment_id,)
            ).fetchone()
        if row is None:
            raise RuntimeNotFound("deployment_not_found")
        return WorkflowDeployment.model_validate(row)

    def store_deployment(self, deployment: WorkflowDeployment, receipt: CommandReceipt) -> None:
        with platform_connection(self._dsn) as connection:
            connection.execute(
                """INSERT INTO platform_runtime.deployments
                   (id, business_id, version_id, environment, snapshot_hash, artifact_hash,
                    process_key, artifact, created_at)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                (
                    deployment.id,
                    deployment.business_id,
                    deployment.version_id,
                    deployment.environment,
                    deployment.snapshot_hash,
                    deployment.artifact_hash,
                    deployment.process_key,
                    deployment.artifact,
                    deployment.created_at,
                ),
            )
            self.store_receipt(receipt)
            self.append_event(receipt, "deployment.requested")

    def list_deployments(
        self, *, business_id: UUID | None = None, after_id: UUID | None = None
    ) -> tuple[WorkflowDeployment, ...]:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            rows = connection.execute(
                """SELECT * FROM platform_runtime.deployments
                   WHERE (%s::uuid IS NULL OR business_id = %s)
                   AND (%s::uuid IS NULL OR id > %s) ORDER BY id LIMIT %s""",
                (business_id, business_id, after_id, after_id, 100),
            ).fetchall()
            return tuple(WorkflowDeployment.model_validate(row) for row in rows)

    def store_receipt(self, receipt: CommandReceipt) -> None:
        with platform_connection(self._dsn) as connection:
            connection.execute(
                """INSERT INTO platform_runtime.commands
                   (id, target_id, business_id, version_id, actor_id, kind, key, request_hash,
                    state, revision, error_code, trace_id, created_at, updated_at)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                (
                    receipt.id,
                    receipt.target_id,
                    receipt.business_id,
                    receipt.version_id,
                    receipt.actor_id,
                    receipt.kind,
                    receipt.key,
                    receipt.request_hash,
                    receipt.state,
                    receipt.revision,
                    receipt.error_code,
                    receipt.trace_id,
                    receipt.created_at,
                    receipt.updated_at,
                ),
            )

    def instance(self, instance_id: UUID) -> BusinessInstance:
        return memoized(
            ("runtime_instance", self._dsn, instance_id), lambda: self._instance(instance_id)
        )

    def _instance(self, instance_id: UUID) -> BusinessInstance:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                "SELECT * FROM platform_runtime.instances WHERE id = %s", (instance_id,)
            ).fetchone()
        if row is None:
            raise RuntimeNotFound("instance_not_found")
        return BusinessInstance.model_validate(row)

    def instance_participants(self, instance_id: UUID) -> tuple[UUID, ...]:
        """Applicant plus actual handlers (assignees, delegates, added); not candidates."""
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                """SELECT applicant_id FROM platform_runtime.instances WHERE id = %s
                   UNION SELECT p.user_id FROM platform_runtime.task_participants p
                   JOIN platform_runtime.human_tasks task ON task.id = p.task_id
                   WHERE task.instance_id = %s AND p.user_id IS NOT NULL
                   UNION SELECT p.delegate_id FROM platform_runtime.task_participants p
                   JOIN platform_runtime.human_tasks task ON task.id = p.task_id
                   WHERE task.instance_id = %s AND p.delegate_id IS NOT NULL""",
                (instance_id, instance_id, instance_id),
            ).fetchall()
        return tuple(sorted(row[0] for row in rows))

    def instance_open_candidates(self, instance_id: UUID) -> tuple[UUID, ...]:
        """Current candidates of the instance's open tasks (they may read it, read-only)."""
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT DISTINCT unnest(candidate_ids) FROM platform_runtime.human_tasks "
                "WHERE instance_id = %s AND state NOT IN ('completed', 'cancelled')",
                (instance_id,),
            ).fetchall()
        return tuple(sorted(row[0] for row in rows))

    def instance_attachment_attached(self, instance_id: UUID, attachment_id: UUID) -> bool:
        """Read-only: the attachment belongs to this instance and has no removal row."""
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT 1 FROM platform_content.instance_attachment a "
                "LEFT JOIN platform_content.instance_attachment_removal r ON r.attachment_id=a.id "
                "WHERE a.instance_id=%s AND a.id=%s AND r.attachment_id IS NULL",
                (instance_id, attachment_id),
            ).fetchone()
        return row is not None

    def active_instances(self, *, after_id: UUID | None = None) -> tuple[BusinessInstance, ...]:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            rows = connection.execute(
                """SELECT * FROM platform_runtime.instances
                   WHERE workflow_state IN ('running', 'intervention_required')
                     AND process_instance_id IS NOT NULL
                     AND (%s::uuid IS NULL OR id > %s) ORDER BY id LIMIT %s""",
                (after_id, after_id, 100),
            ).fetchall()
        return tuple(BusinessInstance.model_validate(row) for row in rows)

    def list_instances(
        self, *, business_id: UUID | None = None, after_id: UUID | None = None
    ) -> tuple[BusinessInstance, ...]:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            rows = connection.execute(
                """SELECT * FROM platform_runtime.instances
                   WHERE (%s::uuid IS NULL OR business_id = %s)
                   AND (%s::uuid IS NULL OR id > %s) ORDER BY id LIMIT %s""",
                (business_id, business_id, after_id, after_id, 100),
            ).fetchall()
            return tuple(BusinessInstance.model_validate(row) for row in rows)

    def has_pending_instance_command(self, instance_id: UUID) -> bool:
        with platform_connection(self._dsn) as connection:
            return (
                connection.execute(
                    """SELECT 1 FROM platform_runtime.task_commands t
                   JOIN platform_runtime.commands c ON c.id = t.id WHERE t.instance_id = %s
                   AND c.state IN ('pending', 'dispatching', 'outcome_unknown') LIMIT 1""",
                    (instance_id,),
                ).fetchone()
                is not None
            )

    def store_instance(self, instance: BusinessInstance, receipt: CommandReceipt) -> None:
        with platform_connection(self._dsn) as connection:
            connection.execute(
                """INSERT INTO platform_runtime.instances
                   (id, business_id, version_id, deployment_id, definition_id, applicant_id, source,
                    fields, business_status_id, workflow_state, integration_status, revision,
                    created_at, updated_at)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                (
                    instance.id,
                    instance.business_id,
                    instance.version_id,
                    instance.deployment_id,
                    instance.definition_id,
                    instance.applicant_id,
                    instance.source,
                    Jsonb(instance.fields),
                    instance.business_status_id,
                    instance.workflow_state,
                    instance.integration_status,
                    instance.revision,
                    instance.created_at,
                    instance.updated_at,
                ),
            )
            self.store_receipt(receipt)
            self.append_event(receipt, "instance.start_requested")

    def append_event(self, receipt: CommandReceipt, event_type: str) -> None:
        automated = receipt.kind == "start" and self.instance(receipt.target_id).source in (
            "event",
            "schedule",
        )
        PostgresRuntimeEvents(self._dsn).append(
            RuntimeEvent(
                id=uuid4(),
                aggregate_id=receipt.target_id,
                instance_id=receipt.target_id if receipt.kind in ("start", "terminate") else None,
                business_id=receipt.business_id,
                version_id=receipt.version_id,
                actor_id=None if automated else receipt.actor_id,
                source="system" if automated else "human",
                event_type=event_type,
                revision=receipt.revision,
                command_id=receipt.id,
                trace_id=receipt.trace_id,
                occurred_at=receipt.updated_at,
            )
        )

    def events(self, aggregate_id: UUID, *, limit: int | None = None) -> tuple[RuntimeEvent, ...]:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            rows = connection.execute(
                """SELECT * FROM platform_runtime.events WHERE aggregate_id = %s OR instance_id = %s
                   ORDER BY occurred_at, id LIMIT %s""",
                (aggregate_id, aggregate_id, limit),
            ).fetchall()
        return causal_order(RuntimeEvent.model_validate(row) for row in rows)

    def command_comments(self, instance_id: UUID) -> dict[UUID, str]:
        """The non-empty handling comment of each task command of one instance."""
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT id, payload->'request'->>'comment' FROM platform_runtime.task_commands "
                "WHERE instance_id = %s AND coalesce(payload->'request'->>'comment', '') <> ''",
                (instance_id,),
            ).fetchall()
        return {row[0]: row[1] for row in rows}

    def return_commands(self, instance_id: UUID) -> tuple[ReturnCommand, ...]:
        """Every succeeded reject/return command of one instance, oldest first."""
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                """SELECT t.task_id, t.payload->'request'->>'action', t.payload->>'event_type',
                          t.payload->>'outcome', t.payload->'request'->>'comment',
                          c.actor_id, c.created_at
                   FROM platform_runtime.task_commands t
                   JOIN platform_runtime.commands c ON c.id = t.id
                   WHERE t.instance_id = %s AND c.state = 'succeeded'
                     AND t.payload->'request'->>'action' = ANY(%s)
                   ORDER BY c.created_at, t.id""",
                (instance_id, list(RETURNING_ACTIONS)),
            ).fetchall()
        return tuple(
            ReturnCommand(row[0], row[1], row[2], row[3], row[4] or "", row[5], row[6])
            for row in rows
        )

    def outbox(self) -> tuple[RuntimeEvent, ...]:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            rows = connection.execute(
                """SELECT e.* FROM platform_runtime.outbox o
                   JOIN platform_runtime.events e ON e.id = o.event_id
                   ORDER BY e.occurred_at, e.id"""
            ).fetchall()
        return causal_order(RuntimeEvent.model_validate(row) for row in rows)

    def advance(
        self,
        receipt: CommandReceipt,
        state: str,
        *,
        error_code: str | None = None,
        deployment_id: str | None = None,
        definition_id: str | None = None,
        process_instance_id: str | None = None,
        ended: bool = False,
    ) -> CommandReceipt:
        allowed = {
            "pending": {"dispatching", "failed"},
            "dispatching": {"succeeded", "failed", "outcome_unknown"},
            "outcome_unknown": {"succeeded"},
        }
        if state not in allowed.get(receipt.state, set()):
            raise RuntimeConflict("invalid_command_transition")
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            if self.receipt(receipt.id) != receipt:
                raise RuntimeConflict("command_revision_conflict")
            row = connection.execute(
                """UPDATE platform_runtime.commands SET state = %s, error_code = %s,
                   revision = revision + 1, updated_at = clock_timestamp()
                   WHERE id = %s AND revision = %s AND state = %s RETURNING *""",
                (state, error_code, receipt.id, receipt.revision, receipt.state),
            ).fetchone()
            if row is None:
                raise RuntimeConflict("command_revision_conflict")
            updated = CommandReceipt.model_validate(row)
            if state == "succeeded" and receipt.kind == "deploy":
                if not deployment_id or not definition_id:
                    raise ValueError("exact deployment and definition required")
                binding = connection.execute(
                    """UPDATE platform_runtime.deployments
                       SET engine_deployment_id = %s, definition_id = %s
                       WHERE id = %s AND engine_deployment_id IS NULL AND definition_id IS NULL""",
                    (deployment_id, definition_id, receipt.target_id),
                )
                if binding.rowcount != 1:
                    raise RuntimeConflict("deployment_binding_conflict")
            if receipt.kind == "start" and state != "dispatching":
                if state == "succeeded" and not process_instance_id:
                    raise ValueError("exact process instance required")
                binding = connection.execute(
                    """UPDATE platform_runtime.instances SET integration_status = %s,
                       process_instance_id = COALESCE(%s, process_instance_id),
                       workflow_state = CASE WHEN %s = 'succeeded' THEN %s ELSE workflow_state END,
                       revision = revision + 1, updated_at = clock_timestamp()
                       WHERE id = %s AND process_instance_id IS NULL""",
                    (
                        state,
                        process_instance_id,
                        state,
                        "completed" if ended else "running",
                        receipt.target_id,
                    ),
                )
                if binding.rowcount != 1:
                    raise RuntimeConflict("instance_binding_conflict")
            event = (
                "instance.started"
                if receipt.kind == "start" and state == "succeeded"
                else receipt.kind + "." + state
            )
            self.append_event(updated, event)
            if receipt.kind == "start" and state == "succeeded" and ended:
                self.append_event(updated, "instance.completed")
            return updated
