from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from uuid import UUID, uuid4

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from agent_platform_api.authorization.tenancy import creation_tenant, view_ids
from agent_platform_api.notification_channels.domain import (
    ChannelConfiguration,
    ChannelError,
    ChannelReceipt,
    ChannelRecord,
    Command,
    Operation,
    PublishedChannel,
    canonical,
    digest,
)

from .connection import platform_connection


class PostgresChannelRepository:
    """Platform-owned TEST Channel journal; no notification sender or credentials."""

    def __init__(self, dsn: str) -> None:
        self.dsn = dsn

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self.dsn):
            yield

    def get(self, identity: UUID, revision: int | None = None) -> ChannelRecord:
        with platform_connection(self.dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                "SELECT m.id,m.revision,m.disabled,m.owner_id,"
                "r.revision AS selected_revision,r.configuration,r.configuration_digest,"
                "r.actor_id,r.trace_id,r.reason,r.created_at "
                "FROM platform_channel.channel m JOIN platform_channel.channel_revision r "
                "ON r.channel_id=m.id AND r.revision=COALESCE(%s,m.revision) WHERE m.id=%s",
                (revision, identity),
            ).fetchone()
        if row is None:
            raise ChannelError("channel_not_found")
        return ChannelRecord.model_validate(row)

    def ids(self, limit: int, offset: int, identity: UUID | None = None) -> tuple[UUID | int, ...]:
        with platform_connection(self.dsn) as connection:
            if identity is None:
                rows = connection.execute(
                    "SELECT id FROM platform_channel.channel "
                    "WHERE (%s::uuid[] IS NULL OR tenant_id = ANY(%s::uuid[])) "
                    "ORDER BY id LIMIT %s OFFSET %s",
                    (view_ids(), view_ids(), limit, offset),
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT revision FROM platform_channel.channel_revision WHERE channel_id=%s "
                    "ORDER BY revision LIMIT %s OFFSET %s",
                    (identity, limit, offset),
                ).fetchall()
        return tuple(row[0] for row in rows)

    def published(self, identity: UUID, version: int) -> PublishedChannel:
        with platform_connection(self.dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                "SELECT m.id,v.version,r.configuration,r.configuration_digest,m.disabled,"
                "v.published_at FROM platform_channel.channel_version v "
                "JOIN platform_channel.channel m ON m.id=v.channel_id "
                "JOIN platform_channel.channel_revision r "
                "ON r.channel_id=v.channel_id AND r.revision=v.version "
                "WHERE v.channel_id=%s AND v.version=%s",
                (identity, version),
            ).fetchone()
        if row is None:
            raise ChannelError("channel_version_not_found")
        return PublishedChannel.model_validate(row)

    def latest_published(self, identity: UUID) -> int | None:
        with platform_connection(self.dsn) as connection:
            row = connection.execute(
                "SELECT max(version) FROM platform_channel.channel_version WHERE channel_id=%s",
                (identity,),
            ).fetchone()
        return None if row is None or row[0] is None else int(row[0])

    def published_candidates(self, query: str) -> tuple[tuple[UUID, int], ...]:
        """Caller holds current collection read; drafts never replace published content."""
        with platform_connection(self.dsn) as connection:
            rows = connection.execute(
                "WITH selected AS (SELECT channel_id,max(version) AS version "
                "FROM platform_channel.channel_version GROUP BY channel_id) "
                "SELECT s.channel_id,s.version FROM selected s "
                "JOIN platform_channel.channel m ON m.id=s.channel_id "
                "JOIN platform_channel.channel_revision r "
                "ON r.channel_id=s.channel_id AND r.revision=s.version "
                "WHERE NOT m.disabled AND position(lower(%s) in "
                "lower(r.configuration->>'name')) > 0 ORDER BY s.channel_id LIMIT 100",
                (query,),
            ).fetchall()
        return tuple((row[0], row[1]) for row in rows)

    def receipt(
        self, actor: UUID, operation: Operation, key: UUID
    ) -> tuple[str, ChannelReceipt] | None:
        with platform_connection(self.dsn) as connection:
            row = connection.execute(
                "SELECT request_digest,payload FROM platform_channel.channel_receipt "
                "WHERE actor_id=%s AND operation=%s AND idempotency_key=%s",
                (actor, operation, key),
            ).fetchone()
        return None if row is None else (row[0], ChannelReceipt.model_validate(row[1]))

    def save(
        self,
        operation: Operation,
        body: Command,
        request_digest: str,
        actor: UUID,
        trace: UUID,
        config: ChannelConfiguration,
        current: ChannelRecord | None,
    ) -> ChannelReceipt:
        identity = uuid4() if current is None else current.id
        revision = 1 if current is None else current.revision + 1
        event_id, now = uuid4(), datetime.now(UTC)
        receipt = ChannelReceipt(
            channel_id=identity,
            operation=operation,
            idempotency_key=body.idempotency_key,
            accepted_revision=revision,
            event_id=event_id,
            version=revision if operation == "publish" else None,
        )
        with platform_connection(self.dsn) as connection:
            if current is None:
                connection.execute(
                    "INSERT INTO platform_channel.channel "
                    "(id,revision,environment,mode,owner_id,created_at,updated_at,tenant_id) "
                    "VALUES (%s,1,'TEST',%s,%s,%s,%s,%s)",
                    (identity, config.mode, actor, now, now, creation_tenant()),
                )
            elif (
                connection.execute(
                    "UPDATE platform_channel.channel SET revision=%s,disabled=%s,updated_at=%s "
                    "WHERE id=%s AND revision=%s AND NOT disabled",
                    (revision, operation == "disable", now, identity, current.revision),
                ).rowcount
                != 1
            ):
                raise ChannelError("channel_revision_conflict")
            value = config.model_dump(mode="json")
            connection.execute(
                "INSERT INTO platform_channel.channel_revision "
                "(channel_id,revision,configuration,canonical,configuration_digest,"
                "actor_id,trace_id,reason,created_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    identity,
                    revision,
                    Jsonb(value),
                    canonical(value),
                    digest(config),
                    actor,
                    trace,
                    body.reason,
                    now,
                ),
            )
            connection.execute(
                "INSERT INTO platform_channel.outbox "
                "(id,channel_id,revision,operation,actor_id,trace_id,occurred_at,payload) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    event_id,
                    identity,
                    revision,
                    operation,
                    actor,
                    trace,
                    now,
                    Jsonb(
                        {
                            "schema": "notification-channel.v1",
                            "id": str(event_id),
                            "aggregate_id": str(identity),
                            "revision": revision,
                            "operation": operation,
                            "actor_id": str(actor),
                            "trace_id": str(trace),
                        }
                    ),
                ),
            )
            if operation == "publish":
                connection.execute(
                    "INSERT INTO platform_channel.channel_version VALUES (%s,%s,%s,%s)",
                    (identity, revision, event_id, now),
                )
            connection.execute(
                "INSERT INTO platform_channel.channel_receipt "
                "(actor_id,operation,idempotency_key,channel_id,accepted_revision,request_digest,"
                "event_id,version,payload) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    actor,
                    operation,
                    body.idempotency_key,
                    identity,
                    revision,
                    request_digest,
                    event_id,
                    receipt.version,
                    Jsonb(receipt.model_dump(mode="json")),
                ),
            )
        return receipt
