from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb

from agent_platform_api.capability.errors import CapabilityConflict, CapabilityNotFound
from agent_platform_api.integrations.discovery_jobs import DiscoveryJob

from .connection import platform_connection, require_standalone_dispatch


class PostgresDiscoveryJobRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def require_dispatch_boundary(self) -> None:
        require_standalone_dispatch()

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self._dsn):
            yield

    def get(self, job_id: UUID) -> DiscoveryJob:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload FROM platform_discovery_job.jobs WHERE id=%s FOR UPDATE",
                (job_id,),
            ).fetchone()
        if row is None:
            raise CapabilityNotFound("discovery_job_not_found")
        return DiscoveryJob.model_validate(row[0])

    def find(self, request_id: UUID) -> DiscoveryJob | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload FROM platform_discovery_job.jobs WHERE request_id=%s FOR UPDATE",
                (request_id,),
            ).fetchone()
        return DiscoveryJob.model_validate(row[0]) if row else None

    def pending(self, limit: int = 100) -> tuple[DiscoveryJob, ...]:
        if not 1 <= limit <= 100:
            raise ValueError("invalid_discovery_queue_limit")
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT payload FROM platform_discovery_job.jobs WHERE state=%s "
                "ORDER BY payload->>'created_at',id LIMIT %s",
                ("queued", limit),
            ).fetchall()
        return tuple(DiscoveryJob.model_validate(row[0]) for row in rows)

    def save(self, value: DiscoveryJob, expected: int | None) -> DiscoveryJob:
        value = DiscoveryJob.model_validate(value.model_dump(mode="json"))
        try:
            with platform_connection(self._dsn) as connection:
                if expected is None:
                    if value.state != "queued" or value.revision != 1:
                        raise CapabilityConflict("initial_discovery_job_required")
                    connection.execute(
                        "INSERT INTO platform_discovery_job.jobs "
                        "(id,request_id,binding_id,binding_revision,revision,state,payload) "
                        "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                        (
                            value.id,
                            value.request_id,
                            value.binding.binding_id,
                            value.binding.revision,
                            value.revision,
                            value.state,
                            Jsonb(value.model_dump(mode="json")),
                        ),
                    )
                else:
                    row = connection.execute(
                        "UPDATE platform_discovery_job.jobs SET revision=%s,state=%s,payload=%s "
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
                        raise CapabilityConflict("discovery_job_revision_conflict")
                connection.execute(
                    "INSERT INTO platform_discovery_job.outbox (job_id,revision,payload) "
                    "VALUES (%s,%s,%s)",
                    (value.id, value.revision, Jsonb(value.model_dump(mode="json"))),
                )
        except psycopg.errors.UniqueViolation:
            raise CapabilityConflict("discovery_request_conflict") from None
        except psycopg.DatabaseError as error:
            if error.sqlstate == "P1004":
                raise CapabilityConflict("discovery_job_history_immutable") from None
            raise
        return value

    def events(self, job_id: UUID) -> tuple[DiscoveryJob, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT payload FROM platform_discovery_job.outbox "
                "WHERE job_id=%s ORDER BY sequence",
                (job_id,),
            ).fetchall()
        return tuple(DiscoveryJob.model_validate(row[0]) for row in rows)
