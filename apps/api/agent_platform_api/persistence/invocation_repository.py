from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb

from agent_platform_api.capability.errors import CapabilityConflict, CapabilityNotFound
from agent_platform_api.capability.invocation import Invocation, InvocationEvent

from .connection import platform_connection, require_standalone_dispatch


class PostgresInvocationRepository:
    def require_dispatch_boundary(self) -> None:
        require_standalone_dispatch()

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self._dsn):
            yield

    def find(self, deployment_id: UUID, key: str) -> Invocation | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                """SELECT payload FROM platform_capability_runtime.invocations
                WHERE deployment_id=%s AND idempotency_key=%s FOR UPDATE""",
                (deployment_id, key),
            ).fetchone()
        return Invocation.model_validate(row[0]) if row else None

    def find_publication_test(self, candidate_id: UUID, request_id: UUID) -> Invocation | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                """SELECT payload FROM platform_capability_runtime.invocations
                WHERE payload->'command'->>'origin'='publication_test'
                AND payload->'command'->>'idempotency_key' NOT LIKE 'verify.%%'
                AND payload->'command'->'publication_test'->>'candidate_id'=%s
                AND payload->'command'->'publication_test'->>'request_id'=%s""",
                (str(candidate_id), str(request_id)),
            ).fetchone()
        return Invocation.model_validate(row[0]) if row else None

    def pending_publication_tests(self, limit: int = 20) -> tuple[UUID, ...]:
        """Queued candidate-test calls, plus verified ones whose evidence was never recorded."""
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                """SELECT i.id FROM platform_capability_runtime.invocations i
                WHERE i.payload->'command'->>'origin'='publication_test'
                AND i.payload->'command'->>'idempotency_key' NOT LIKE 'verify.%%'
                AND i.payload->'command'->'contract'->>'kind'='Query'
                AND (i.state='queued' OR (i.state='verified' AND NOT EXISTS (
                    SELECT 1 FROM platform_publication.tests t WHERE t.id=i.id)))
                ORDER BY i.payload->>'created_at',i.id LIMIT %s""",
                (limit,),
            ).fetchall()
        return tuple(row[0] for row in rows)

    def pending_conversation_actions(self, limit: int = 20) -> tuple[UUID, ...]:
        """Confirmed conversation writes to dispatch, or unknown ones not yet auto-verified."""
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                """SELECT i.id FROM platform_capability_runtime.invocations i
                WHERE i.payload->'command'->>'origin'='conversation_action'
                AND i.idempotency_key NOT LIKE 'verify.%%'
                AND (i.state='queued' OR (i.state='result_unknown' AND NOT EXISTS (
                    SELECT 1 FROM platform_capability_runtime.invocations p
                    WHERE p.deployment_id=i.deployment_id
                    AND p.idempotency_key LIKE 'verify.'||i.id::text||'.%%'
                    AND p.state NOT IN ('queued','dispatching')))
                )
                ORDER BY i.payload->>'created_at',i.id LIMIT %s""",
                (limit,),
            ).fetchall()
        return tuple(row[0] for row in rows)

    def pending_action_tests(self, limit: int = 20) -> tuple[UUID, ...]:
        """Candidate-test Action calls without a recorded test, in any non-final-evidence state."""
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                """SELECT i.id FROM platform_capability_runtime.invocations i
                WHERE i.payload->'command'->>'origin'='publication_test'
                AND i.payload->'command'->>'idempotency_key' NOT LIKE 'verify.%%'
                AND i.payload->'command'->'contract'->>'kind'='Action'
                AND i.state IN ('queued','verified','result_unknown','failed','rejected')
                AND NOT EXISTS (SELECT 1 FROM platform_publication.tests t WHERE t.id=i.id)
                ORDER BY i.payload->>'created_at',i.id LIMIT %s""",
                (limit,),
            ).fetchall()
        return tuple(row[0] for row in rows)

    def get(self, invocation_id: UUID) -> Invocation:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                """SELECT payload FROM platform_capability_runtime.invocations
                WHERE id=%s FOR UPDATE""",
                (invocation_id,),
            ).fetchone()
        if row is None:
            raise CapabilityNotFound("invocation_not_found")
        return Invocation.model_validate(row[0])

    def save(self, value: Invocation, event: InvocationEvent, expected: int | None) -> Invocation:
        value = Invocation.model_validate(value.model_dump(mode="json"))
        if value.fingerprint != value.command.fingerprint():
            raise CapabilityConflict("request_fingerprint_mismatch")
        if (event.invocation_id, event.revision) != (value.id, value.revision):
            raise CapabilityConflict("event_identity_mismatch")
        try:
            with platform_connection(self._dsn) as connection:
                if expected is None:
                    if value.revision != 1 or value.state != "queued":
                        raise CapabilityConflict("initial_invocation_required")
                    connection.execute(
                        """INSERT INTO platform_capability_runtime.invocations
                        (id, deployment_id, idempotency_key, revision, state, payload)
                        VALUES (%s,%s,%s,%s,%s,%s)""",
                        (
                            value.id,
                            value.command.deployment_id,
                            value.command.idempotency_key,
                            value.revision,
                            value.state,
                            Jsonb(value.model_dump(mode="json")),
                        ),
                    )
                else:
                    row = connection.execute(
                        """UPDATE platform_capability_runtime.invocations
                        SET revision=%s, state=%s, payload=%s
                        WHERE id=%s AND revision=%s RETURNING id""",
                        (
                            value.revision,
                            value.state,
                            Jsonb(value.model_dump(mode="json")),
                            value.id,
                            expected,
                        ),
                    ).fetchone()
                    if row is None:
                        raise CapabilityConflict("invocation_conflict")
                self.append(event)
        except psycopg.errors.UniqueViolation:
            raise CapabilityConflict("invocation_conflict") from None
        except psycopg.DatabaseError as error:
            if error.sqlstate == "P1004":
                raise CapabilityConflict("invocation_history_immutable") from None
            raise
        return value

    def append(self, event: InvocationEvent) -> None:
        event = InvocationEvent.model_validate(event.model_dump(mode="json"))
        with platform_connection(self._dsn) as connection:
            connection.execute(
                """INSERT INTO platform_capability_runtime.outbox (id, invocation_id, payload)
                VALUES (%s,%s,%s)""",
                (event.id, event.invocation_id, Jsonb(event.model_dump(mode="json"))),
            )

    def events(self, invocation_id: UUID) -> tuple[InvocationEvent, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                """SELECT payload FROM platform_capability_runtime.outbox
                WHERE invocation_id=%s ORDER BY sequence""",
                (invocation_id,),
            ).fetchall()
        return tuple(InvocationEvent.model_validate(row[0]) for row in rows)
