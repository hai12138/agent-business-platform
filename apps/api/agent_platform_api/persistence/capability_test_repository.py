from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb

from agent_platform_api.capability.errors import CapabilityConflict, CapabilityNotFound
from agent_platform_api.capability.provider import ProviderResult
from agent_platform_api.capability.testing import ContractTestRun

from .connection import platform_connection, require_standalone_dispatch


class PostgresCapabilityTestRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def require_dispatch_boundary(self) -> None:
        require_standalone_dispatch()

    def pending(self, limit: int = 100) -> tuple[ContractTestRun, ...]:
        if not 1 <= limit <= 100:
            raise ValueError("invalid_test_queue_limit")
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                """SELECT payload FROM platform_capability_test.runs
                WHERE state=%s AND payload->'contract'->>'kind' IN (%s,%s)
                ORDER BY payload->>'created_at',id LIMIT %s""",
                ("queued", "Query", "Action", limit),
            ).fetchall()
        return tuple(ContractTestRun.model_validate(row[0]) for row in rows)

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self._dsn):
            yield

    def get(self, run_id: UUID) -> ContractTestRun:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload FROM platform_capability_test.runs WHERE id=%s FOR UPDATE",
                (run_id,),
            ).fetchone()
        if row is None:
            raise CapabilityNotFound("contract_test_not_found")
        return ContractTestRun.model_validate(row[0])

    def find(self, request_id: UUID) -> ContractTestRun | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload FROM platform_capability_test.runs WHERE request_id=%s FOR UPDATE",
                (request_id,),
            ).fetchone()
        return ContractTestRun.model_validate(row[0]) if row else None

    def save(self, run: ContractTestRun, expected: int | None) -> ContractTestRun:
        run = ContractTestRun.model_validate(run.model_dump(mode="json"))
        try:
            with platform_connection(self._dsn) as connection:
                if expected is None:
                    if run.state != "queued" or run.revision != 1:
                        raise CapabilityConflict("initial_test_required")
                    connection.execute(
                        """INSERT INTO platform_capability_test.runs
                        (id,request_id,revision,state,payload,capability_id,capability_version)
                        VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                        (
                            run.id,
                            run.request_id,
                            run.revision,
                            run.state,
                            Jsonb(run.model_dump(mode="json")),
                            run.capability.capability_id,
                            run.capability.version,
                        ),
                    )
                else:
                    row = connection.execute(
                        """UPDATE platform_capability_test.runs
                        SET revision=%s,state=%s,payload=%s
                        WHERE id=%s AND revision=%s RETURNING id""",
                        (
                            run.revision,
                            run.state,
                            Jsonb(run.model_dump(mode="json")),
                            run.id,
                            expected,
                        ),
                    ).fetchone()
                    if row is None:
                        raise CapabilityConflict("test_revision_conflict")
                connection.execute(
                    """INSERT INTO platform_capability_test.outbox
                    (run_id,revision,operation,payload) VALUES (%s,%s,%s,%s)""",
                    (run.id, run.revision, "test." + run.state, Jsonb(run.model_dump(mode="json"))),
                )
        except psycopg.errors.UniqueViolation:
            raise CapabilityConflict("test_idempotency_conflict") from None
        except psycopg.DatabaseError as error:
            if error.sqlstate == "P1004":
                raise CapabilityConflict("test_history_immutable") from None
            raise
        return run

    def record_late(self, run: ContractTestRun, observation: ProviderResult) -> None:
        observation = ProviderResult.model_validate(observation.model_dump(mode="json"))
        with platform_connection(self._dsn) as connection:
            if self.get(run.id) != run:
                raise CapabilityConflict("test_revision_conflict")
            payload = run.model_copy(update={"observation": observation}).model_dump(mode="json")
            connection.execute(
                """INSERT INTO platform_capability_test.outbox
                (run_id,revision,operation,payload) VALUES (%s,%s,'test.late_observation',%s)""",
                (run.id, run.revision, Jsonb(payload)),
            )

    def events(self, run_id: UUID) -> tuple[ContractTestRun, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                """SELECT payload FROM platform_capability_test.outbox
                WHERE run_id=%s ORDER BY sequence""",
                (run_id,),
            ).fetchall()
        return tuple(ContractTestRun.model_validate(row[0]) for row in rows)
