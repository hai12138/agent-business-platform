from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from agent_platform_api.model_approvals.domain import ApprovalError

from .connection import platform_connection


class PostgresModelApprovalRepository:
    def __init__(self, dsn: str) -> None:
        self.dsn = dsn

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self.dsn):
            yield

    @contextmanager
    def attempt(self) -> Iterator[None]:
        """A savepoint: a failure inside rolls back only this attempt."""
        with platform_connection(self.dsn) as connection, connection.transaction():
            yield

    def get(self, registry_id: UUID) -> dict[str, Any] | None:
        with platform_connection(self.dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                "SELECT * FROM platform_provider_execution.model_approval WHERE registry_id=%s",
                (registry_id,),
            ).fetchone()
        return dict(row) if row is not None else None

    def put(
        self,
        fields: dict[str, Any],
        *,
        expected: int,
        actor: UUID,
        trace: UUID,
    ) -> int:
        """Optimistic per-registry write; returns the new approval revision."""
        registry_id = fields["registry_id"]
        now = datetime.now(UTC)
        with platform_connection(self.dsn) as connection:
            row = connection.execute(
                "SELECT revision FROM platform_provider_execution.model_approval "
                "WHERE registry_id=%s FOR UPDATE",
                (registry_id,),
            ).fetchone()
            current = int(row[0]) if row else 0
            if current != expected:
                raise ApprovalError("model_approval_revision_conflict")
            latest = connection.execute(
                "SELECT COALESCE(MAX(revision),0)+1 FROM "
                "platform_provider_execution.model_approval_revision "
                "WHERE registry_id=%s",
                (registry_id,),
            ).fetchone()
            assert latest is not None
            revision = int(latest[0])
            columns = (
                "registry_revision",
                "protocol",
                "endpoint",
                "allowed_addresses",
                "currency",
                "input_minor_units_per_million",
                "output_minor_units_per_million",
                "price_reference",
                "valid_until",
                "purposes",
                "destination_id",
                "approved_by",
                "approved_at",
                "reason",
                "revoked",
            )
            values = [fields[name] for name in columns]
            connection.execute(
                "INSERT INTO platform_provider_execution.model_approval_revision "
                "(registry_id,revision," + ",".join(columns) + ",actor_id,trace_id,created_at) "
                "VALUES (%s,%s," + ",".join(["%s"] * len(columns)) + ",%s,%s,%s)",
                (registry_id, revision, *values, actor, trace, now),
            )
            assignments = ",".join(f"{name}=%s" for name in columns)
            connection.execute(
                "INSERT INTO platform_provider_execution.model_approval "
                "(registry_id,revision," + ",".join(columns) + ",trace_id) "
                "VALUES (%s,%s," + ",".join(["%s"] * len(columns)) + ",%s) "
                "ON CONFLICT (registry_id) DO UPDATE SET revision=%s,"
                + assignments
                + ",trace_id=%s",
                (
                    registry_id,
                    revision,
                    *values,
                    trace,
                    revision,
                    *values,
                    trace,
                ),
            )
            operation = "approval.revoked" if fields["revoked"] else "approval.set"
            event_id = uuid4()
            event = {
                "schema": "model-approvals.v1",
                "id": str(event_id),
                "aggregate_type": "model_approval",
                "aggregate_id": str(registry_id),
                "revision": revision,
                "operation": operation,
                "actor_id": str(actor),
                "trace_id": str(trace),
            }
            connection.execute(
                "INSERT INTO platform_provider_execution.model_approval_outbox "
                "(id,aggregate_id,revision,operation,actor_id,trace_id,occurred_at,payload) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    event_id,
                    registry_id,
                    revision,
                    operation,
                    actor,
                    trace,
                    now,
                    Jsonb(event),
                ),
            )
            return revision
