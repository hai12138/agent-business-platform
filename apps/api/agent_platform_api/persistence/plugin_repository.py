from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from uuid import UUID, uuid4

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from agent_platform_api.authorization.tenancy import creation_tenant, view_ids
from agent_platform_api.plugins.domain import (
    Command,
    ManifestConfiguration,
    ManifestReceipt,
    ManifestRecord,
    Operation,
    PluginError,
    PublishedManifest,
    canonical,
    digest,
)

from .connection import platform_connection


class PostgresPluginRepository:
    """Platform-owned Manifest journal only; no engine, calendar or channel port."""

    def __init__(self, dsn: str) -> None:
        self.dsn = dsn

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self.dsn):
            yield

    def get(self, identity: UUID, revision: int | None = None) -> ManifestRecord:
        with platform_connection(self.dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                "SELECT m.id,m.revision,m.disabled,m.owner_id,"
                "r.revision AS selected_revision,r.configuration,r.configuration_digest,"
                "r.actor_id,r.trace_id,r.reason,r.created_at "
                "FROM platform_plugins.manifest m JOIN platform_plugins.manifest_revision r "
                "ON r.manifest_id=m.id AND r.revision=COALESCE(%s,m.revision) WHERE m.id=%s",
                (revision, identity),
            ).fetchone()
        if row is None:
            raise PluginError("manifest_not_found")
        return ManifestRecord.model_validate(row)

    def ids(self, limit: int, offset: int, identity: UUID | None = None) -> tuple[UUID | int, ...]:
        with platform_connection(self.dsn) as connection:
            if identity is None:
                rows = connection.execute(
                    "SELECT id FROM platform_plugins.manifest "
                    "WHERE (%s::uuid[] IS NULL OR tenant_id = ANY(%s::uuid[])) "
                    "ORDER BY id LIMIT %s OFFSET %s",
                    (view_ids(), view_ids(), limit, offset),
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT revision FROM platform_plugins.manifest_revision WHERE manifest_id=%s "
                    "ORDER BY revision LIMIT %s OFFSET %s",
                    (identity, limit, offset),
                ).fetchall()
        return tuple(row[0] for row in rows)

    def published(self, identity: UUID, version: int) -> PublishedManifest:
        with platform_connection(self.dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                "SELECT m.id,v.version,r.configuration,r.configuration_digest,m.disabled,"
                "v.published_at FROM platform_plugins.manifest_version v "
                "JOIN platform_plugins.manifest m ON m.id=v.manifest_id "
                "JOIN platform_plugins.manifest_revision r "
                "ON r.manifest_id=v.manifest_id AND r.revision=v.version "
                "WHERE v.manifest_id=%s AND v.version=%s",
                (identity, version),
            ).fetchone()
        if row is None:
            raise PluginError("manifest_version_not_found")
        return PublishedManifest.model_validate(row)

    def latest_published(self, identity: UUID) -> int | None:
        with platform_connection(self.dsn) as connection:
            row = connection.execute(
                "SELECT max(version) FROM platform_plugins.manifest_version WHERE manifest_id=%s",
                (identity,),
            ).fetchone()
        return None if row is None or row[0] is None else int(row[0])

    def published_candidates(self, query: str) -> tuple[tuple[UUID, int], ...]:
        """Caller holds current collection read; drafts never replace published content."""
        with platform_connection(self.dsn) as connection:
            rows = connection.execute(
                "WITH selected AS (SELECT manifest_id,max(version) AS version "
                "FROM platform_plugins.manifest_version GROUP BY manifest_id) "
                "SELECT s.manifest_id,s.version FROM selected s "
                "JOIN platform_plugins.manifest m ON m.id=s.manifest_id "
                "JOIN platform_plugins.manifest_revision r "
                "ON r.manifest_id=s.manifest_id AND r.revision=s.version "
                "WHERE NOT m.disabled AND position(lower(%s) in "
                "lower(r.configuration->>'name')) > 0 ORDER BY s.manifest_id LIMIT 100",
                (query,),
            ).fetchall()
        return tuple((row[0], row[1]) for row in rows)

    def receipt(
        self, actor: UUID, operation: Operation, key: UUID
    ) -> tuple[str, ManifestReceipt] | None:
        with platform_connection(self.dsn) as connection:
            row = connection.execute(
                "SELECT request_digest,payload FROM platform_plugins.manifest_receipt "
                "WHERE actor_id=%s AND operation=%s AND idempotency_key=%s",
                (actor, operation, key),
            ).fetchone()
        return None if row is None else (row[0], ManifestReceipt.model_validate(row[1]))

    def save(
        self,
        operation: Operation,
        body: Command,
        request_digest: str,
        actor: UUID,
        trace: UUID,
        config: ManifestConfiguration,
        current: ManifestRecord | None,
    ) -> ManifestReceipt:
        identity = uuid4() if current is None else current.id
        revision = 1 if current is None else current.revision + 1
        event_id, now = uuid4(), datetime.now(UTC)
        receipt = ManifestReceipt(
            manifest_id=identity,
            operation=operation,
            idempotency_key=body.idempotency_key,
            accepted_revision=revision,
            event_id=event_id,
            version=revision if operation == "publish" else None,
        )
        with platform_connection(self.dsn) as connection:
            if current is None:
                connection.execute(
                    "INSERT INTO platform_plugins.manifest "
                    "(id,revision,environment,mechanism,owner_id,created_at,updated_at,tenant_id) "
                    "VALUES (%s,1,'TEST',%s,%s,%s,%s,%s)",
                    (identity, config.mechanism, actor, now, now, creation_tenant()),
                )
            elif (
                connection.execute(
                    "UPDATE platform_plugins.manifest SET revision=%s,disabled=%s,updated_at=%s "
                    "WHERE id=%s AND revision=%s AND NOT disabled",
                    (revision, operation == "disable", now, identity, current.revision),
                ).rowcount
                != 1
            ):
                raise PluginError("manifest_revision_conflict")
            value = config.model_dump(mode="json")
            connection.execute(
                "INSERT INTO platform_plugins.manifest_revision "
                "(manifest_id,revision,configuration,canonical,configuration_digest,"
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
                "INSERT INTO platform_plugins.outbox "
                "(id,manifest_id,revision,operation,actor_id,trace_id,occurred_at,payload) "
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
                            "schema": "generic-plugin-runtime.v1",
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
                    "INSERT INTO platform_plugins.manifest_version VALUES (%s,%s,%s,%s)",
                    (identity, revision, event_id, now),
                )
            connection.execute(
                "INSERT INTO platform_plugins.manifest_receipt "
                "(actor_id,operation,idempotency_key,manifest_id,accepted_revision,request_digest,"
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
