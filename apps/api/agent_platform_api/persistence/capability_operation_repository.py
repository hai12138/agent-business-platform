from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb

from agent_platform_api.capability.errors import CapabilityConflict, CapabilityNotFound
from agent_platform_api.capability.operations import CapabilityOperation

from .connection import platform_connection, require_standalone_dispatch


class PostgresCapabilityOperationRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def require_dispatch_boundary(self) -> None:
        require_standalone_dispatch()

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self._dsn):
            yield

    def get(self, operation_id: UUID) -> CapabilityOperation:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload FROM platform_capability_operation.operations "
                "WHERE id=%s FOR UPDATE",
                (operation_id,),
            ).fetchone()
        if row is None:
            raise CapabilityNotFound("capability_operation_not_found")
        return CapabilityOperation.model_validate(row[0])

    def find(self, request_id: UUID) -> CapabilityOperation | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload FROM platform_capability_operation.operations "
                "WHERE request_id=%s FOR UPDATE",
                (request_id,),
            ).fetchone()
        return CapabilityOperation.model_validate(row[0]) if row else None

    def pending(
        self, limit: int = 100, *, invocation_ids: tuple[UUID, ...] | None = None
    ) -> tuple[CapabilityOperation, ...]:
        if not 1 <= limit <= 100:
            raise ValueError("invalid_operation_queue_limit")
        if invocation_ids == ():
            return ()
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT payload FROM platform_capability_operation.operations WHERE state=%s "
                "AND (%s::uuid[] IS NULL OR invocation_id=ANY(%s::uuid[])) "
                "ORDER BY payload->>'created_at', id LIMIT %s",
                (
                    "queued",
                    list(invocation_ids) if invocation_ids is not None else None,
                    list(invocation_ids) if invocation_ids is not None else None,
                    limit,
                ),
            ).fetchall()
        return tuple(CapabilityOperation.model_validate(row[0]) for row in rows)

    def save(self, value: CapabilityOperation, expected: int | None) -> CapabilityOperation:
        value = CapabilityOperation.model_validate(value.model_dump(mode="json"))
        try:
            with platform_connection(self._dsn) as connection:
                if expected is None:
                    if value.state != "queued" or value.revision != 1:
                        raise CapabilityConflict("initial_operation_required")
                    connection.execute(
                        "INSERT INTO platform_capability_operation.operations "
                        "(id,request_id,invocation_id,revision,state,payload) "
                        "VALUES (%s,%s,%s,%s,%s,%s)",
                        (
                            value.id,
                            value.request_id,
                            value.invocation_id,
                            value.revision,
                            value.state,
                            Jsonb(value.model_dump(mode="json")),
                        ),
                    )
                else:
                    row = connection.execute(
                        "UPDATE platform_capability_operation.operations "
                        "SET revision=%s,state=%s,payload=%s "
                        "WHERE id=%s AND revision=%s RETURNING id",
                        (
                            value.revision,
                            value.state,
                            Jsonb(value.model_dump(mode="json")),
                            value.id,
                            expected,
                        ),
                    ).fetchone()
                    if row is None:
                        raise CapabilityConflict("operation_revision_conflict")
                connection.execute(
                    "INSERT INTO platform_capability_operation.outbox "
                    "(operation_id,revision,payload) VALUES (%s,%s,%s)",
                    (value.id, value.revision, Jsonb(value.model_dump(mode="json"))),
                )
        except psycopg.errors.UniqueViolation:
            raise CapabilityConflict("operation_idempotency_conflict") from None
        except psycopg.DatabaseError as error:
            if error.sqlstate == "P1004":
                raise CapabilityConflict("operation_history_immutable") from None
            raise
        return value

    def events(self, operation_id: UUID) -> tuple[CapabilityOperation, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT payload FROM platform_capability_operation.outbox "
                "WHERE operation_id=%s ORDER BY sequence",
                (operation_id,),
            ).fetchall()
        return tuple(CapabilityOperation.model_validate(row[0]) for row in rows)
