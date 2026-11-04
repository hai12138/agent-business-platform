from collections.abc import Iterator
from contextlib import contextmanager
from typing import TypeVar
from uuid import UUID

from psycopg import sql
from psycopg.types.json import Jsonb

from agent_platform_api.business.domain import Definition
from agent_platform_api.release_governance.domain import (
    Candidate,
    Channel,
    Deployment,
    Environment,
    Operation,
    Preflight,
    Receipt,
    ReleaseError,
)
from agent_platform_api.release_governance.repository import Kind

from .connection import platform_connection

T = TypeVar("T", bound=Definition)


class PostgresReleaseRepository:
    def __init__(self, dsn: str) -> None:
        self.dsn = dsn

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self.dsn):
            yield

    def _get(self, table: str, identifier: UUID, model: type[T]) -> T:
        with platform_connection(self.dsn) as connection:
            row = connection.execute(
                sql.SQL("SELECT payload FROM platform_release.{} WHERE id=%s").format(
                    sql.Identifier(table)
                ),
                (identifier,),
            ).fetchone()
        if row is None:
            raise ReleaseError("release_" + table + "_not_found")
        return model.model_validate(row[0])

    def candidate(self, identifier: UUID) -> Candidate:
        return self._get("candidate", identifier, Candidate)

    def preflight(self, identifier: UUID) -> Preflight:
        return self._get("preflight", identifier, Preflight)

    def deployment(self, identifier: UUID) -> Deployment:
        return self._get("deployment", identifier, Deployment)

    def channel(self, identifier: UUID) -> Channel:
        return self._get("channel", identifier, Channel)

    def add_candidate(self, value: Candidate) -> None:
        with platform_connection(self.dsn) as connection:
            connection.execute(
                "INSERT INTO platform_release.candidate "
                "(id,owner_id,environment,agent_version_id,configuration_id,"
                "configuration_revision,availability_revision,content_hash,payload) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    value.id,
                    value.owner_id,
                    value.environment,
                    value.source.version.id,
                    value.source.configuration.id,
                    value.source.configuration.revision,
                    value.source.availability.revision,
                    value.content_hash,
                    Jsonb(value.model_dump(mode="json")),
                ),
            )

    def add_preflight(self, value: Preflight) -> None:
        with platform_connection(self.dsn) as connection:
            connection.execute(
                "INSERT INTO platform_release.preflight "
                "(id,candidate_id,payload) VALUES (%s,%s,%s)",
                (value.id, value.candidate_id, Jsonb(value.model_dump(mode="json"))),
            )

    def save_deployment(self, value: Deployment, expected: int) -> None:
        with platform_connection(self.dsn) as connection:
            payload = Jsonb(value.model_dump(mode="json"))
            if expected == 0:
                connection.execute(
                    "INSERT INTO platform_release.deployment "
                    "(id,candidate_id,agent_id,agent_version_id,environment,owner_id,"
                    "revision,state,payload) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (
                        value.id,
                        value.candidate_id,
                        value.agent_id,
                        value.agent_version_id,
                        value.environment,
                        value.owner_id,
                        value.revision,
                        value.state,
                        payload,
                    ),
                )
            else:
                changed = connection.execute(
                    "UPDATE platform_release.deployment SET "
                    "revision=%s,state=%s,payload=%s WHERE id=%s AND "
                    "revision=%s",
                    (value.revision, value.state, payload, value.id, expected),
                )
                if changed.rowcount != 1:
                    raise ReleaseError("release_revision_conflict")
            connection.execute(
                "INSERT INTO platform_release.deployment_revision "
                "(id,revision,payload) VALUES (%s,%s,%s)",
                (value.id, value.revision, payload),
            )

    def save_channel(self, value: Channel, expected: int) -> None:
        with platform_connection(self.dsn) as connection:
            payload = Jsonb(value.model_dump(mode="json"))
            if expected == 0:
                connection.execute(
                    "INSERT INTO platform_release.channel "
                    "(id,agent_id,environment,kind,owner_id,revision,deployment_id,payload) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                    (
                        value.id,
                        value.agent_id,
                        value.environment,
                        value.configuration.settings.kind,
                        value.owner_id,
                        value.revision,
                        value.deployment_id,
                        payload,
                    ),
                )
            else:
                changed = connection.execute(
                    "UPDATE platform_release.channel SET "
                    "revision=%s,deployment_id=%s,payload=%s WHERE id=%s AND "
                    "revision=%s",
                    (value.revision, value.deployment_id, payload, value.id, expected),
                )
                if changed.rowcount != 1:
                    raise ReleaseError("release_revision_conflict")
            connection.execute(
                "INSERT INTO platform_release.channel_revision "
                "(id,revision,deployment_id,payload) VALUES (%s,%s,%s,%s)",
                (value.id, value.revision, value.deployment_id, payload),
            )

    def channel_history(self, identifier: UUID) -> tuple[Channel, ...]:
        with platform_connection(self.dsn) as connection:
            rows = connection.execute(
                "SELECT payload FROM platform_release.channel_revision WHERE "
                "id=%s ORDER BY revision",
                (identifier,),
            ).fetchall()
        return tuple(Channel.model_validate(row[0]) for row in rows)

    def deployment_history(self, identifier: UUID) -> tuple[Deployment, ...]:
        with platform_connection(self.dsn) as connection:
            rows = connection.execute(
                "SELECT payload FROM platform_release.deployment_revision "
                "WHERE id=%s ORDER BY revision",
                (identifier,),
            ).fetchall()
        return tuple(Deployment.model_validate(row[0]) for row in rows)

    def ids(
        self, kind: Kind, environment: Environment, limit: int, offset: int
    ) -> tuple[UUID, ...]:
        if (
            kind not in ("candidate", "deployment", "channel")
            or not 1 <= limit <= 100
            or offset < 0
        ):
            raise ReleaseError("release_invalid_page")
        with platform_connection(self.dsn) as connection:
            rows = connection.execute(
                sql.SQL(
                    "SELECT id FROM platform_release.{} WHERE environment=%s "
                    "ORDER BY id LIMIT %s OFFSET %s"
                ).format(sql.Identifier(kind)),
                (environment, limit, offset),
            ).fetchall()
        return tuple(row[0] for row in rows)

    def receipt(self, actor: UUID, operation: Operation, key: UUID) -> Receipt | None:
        with platform_connection(self.dsn) as connection:
            row = connection.execute(
                "SELECT payload FROM platform_release.receipt WHERE "
                "actor_id=%s AND operation=%s AND command_key=%s",
                (actor, operation, key),
            ).fetchone()
        return Receipt.model_validate(row[0]) if row else None

    def record(self, receipt: Receipt) -> None:
        with platform_connection(self.dsn) as connection:
            connection.execute(
                "INSERT INTO platform_release.receipt "
                "(id,actor_id,operation,command_key,resource_id,revision,result_id,"
                "request_hash,payload) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    receipt.id,
                    receipt.actor_id,
                    receipt.operation,
                    receipt.key,
                    receipt.resource_id,
                    receipt.revision,
                    receipt.result_id,
                    receipt.request_hash,
                    Jsonb(receipt.model_dump(mode="json")),
                ),
            )
            connection.execute(
                "INSERT INTO platform_release.outbox (id,receipt_id,payload) VALUES (%s,%s,%s)",
                (
                    receipt.id,
                    receipt.id,
                    Jsonb(
                        {
                            "schema": "release-center.v1",
                            "id": str(receipt.id),
                            "aggregate_id": str(receipt.resource_id),
                            "revision": receipt.revision,
                            "operation": receipt.operation,
                            "actor_id": str(receipt.actor_id),
                            "trace_id": str(receipt.trace_id),
                        }
                    ),
                ),
            )

    def binding(self, agent: UUID, environment: Environment, channel: str) -> Channel | None:
        with platform_connection(self.dsn) as connection:
            row = connection.execute(
                "SELECT payload FROM platform_release.channel WHERE "
                "agent_id=%s AND environment=%s AND kind=%s",
                (agent, environment, channel),
            ).fetchone()
        return Channel.model_validate(row[0]) if row else None
