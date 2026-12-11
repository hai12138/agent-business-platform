from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from hashlib import sha256
from typing import Any
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from agent_platform_api.model_governance.domain import (
    Kind,
    MetadataError,
    MetadataRecord,
    ModelConfiguration,
    PolicyConfiguration,
)

from .connection import platform_connection

# `to_jsonb(row)` keeps these queries valid on schemas that predate the delete marker.
_LIVE_ROW = " AND to_jsonb(a)->>'deleted_at' IS NULL"
_LIVE_REGISTRY = "WHERE to_jsonb(registry)->>'deleted_at' IS NULL"


def table(kind: Kind, suffix: str = "") -> sql.Identifier:
    if kind not in ("registry", "policy") or suffix not in ("", "_revision"):
        raise ValueError("unknown_metadata_table")
    return sql.Identifier("platform_model_governance", kind + suffix)


class PostgresModelGovernanceRepository:
    def __init__(self, dsn: str) -> None:
        self.dsn = dsn

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self.dsn):
            yield

    def get(
        self,
        kind: Kind,
        identity: UUID,
        revision: int | None = None,
        *,
        include_deleted: bool = False,
    ) -> MetadataRecord:
        with platform_connection(self.dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                sql.SQL(
                    "SELECT a.id,a.revision,a.environment,a.disabled,a.created_at,a.updated_at,"
                    "r.revision AS selected_revision,r.configuration,"
                    "r.actor_id,r.trace_id,r.reason "
                    "FROM {} a JOIN {} r ON r.aggregate_id=a.id "
                    "AND r.revision=COALESCE(%s,a.revision) WHERE a.id=%s"
                ).format(table(kind), table(kind, "_revision"))
                + sql.SQL(_LIVE_ROW if kind == "registry" and not include_deleted else ""),
                (revision, identity),
            ).fetchone()
        if row is None:
            raise MetadataError("metadata_not_found")
        row.pop("environment")
        return MetadataRecord.model_validate(row)

    def ids(self, kind: Kind, limit: int, offset: int) -> tuple[UUID, ...]:
        with platform_connection(self.dsn) as connection:
            rows = connection.execute(
                sql.SQL("SELECT id FROM {} {} ORDER BY id LIMIT %s OFFSET %s").format(
                    table(kind),
                    sql.SQL(_LIVE_REGISTRY if kind == "registry" else ""),
                ),
                (limit, offset),
            ).fetchall()
        return tuple(row[0] for row in rows)

    def modeling_candidates(self, query: str) -> tuple[UUID, ...]:
        with platform_connection(self.dsn) as connection:
            rows = connection.execute(
                "SELECT a.id FROM platform_model_governance.registry a "
                "JOIN platform_model_governance.registry_revision r "
                "ON r.aggregate_id=a.id AND r.revision=a.revision "
                "WHERE a.environment='TEST' AND NOT a.disabled "
                "AND strpos(lower(r.configuration->>'name'),lower(%s))>0 "
                "ORDER BY a.id LIMIT 100",
                (query,),
            ).fetchall()
        return tuple(row[0] for row in rows)

    def history_ids(self, kind: Kind, identity: UUID, limit: int, offset: int) -> tuple[int, ...]:
        with platform_connection(self.dsn) as connection:
            rows = connection.execute(
                sql.SQL(
                    "SELECT revision FROM {} WHERE aggregate_id=%s ORDER BY revision "
                    "LIMIT %s OFFSET %s"
                ).format(table(kind, "_revision")),
                (identity, limit, offset),
            ).fetchall()
        return tuple(row[0] for row in rows)

    def require_enable_migration(self) -> None:
        with platform_connection(self.dsn) as connection:
            row = connection.execute(
                "SELECT to_regprocedure('platform_model_governance.enable_transition_guard()')"
            ).fetchone()
            if row is None or row[0] is None:
                raise MetadataError("model_enable_migration_required")

    def save(
        self,
        kind: Kind,
        config: ModelConfiguration | PolicyConfiguration,
        actor: UUID,
        trace: UUID,
        reason: str,
        *,
        identity: UUID | None = None,
        expected: int | None = None,
        disable: bool = False,
        enable: bool = False,
        delete: bool = False,
    ) -> MetadataRecord:
        if delete and (kind != "registry" or identity is None or enable):
            raise MetadataError("model_delete_invalid_transition")
        if enable and (kind != "registry" or identity is None or disable):
            raise MetadataError("model_enable_invalid_transition")
        now = datetime.now(UTC)
        with platform_connection(self.dsn) as connection:
            if identity is None:
                identity, revision = uuid4(), 1
                if isinstance(config, PolicyConfiguration):
                    connection.execute(
                        "INSERT INTO platform_model_governance.policy "
                        "(id,revision,environment,scope,pool,agent_id,created_by,"
                        "created_at,updated_at) "
                        "VALUES (%s,1,%s,%s,%s,%s,%s,%s,%s)",
                        (
                            identity,
                            config.environment,
                            config.scope,
                            config.pool,
                            config.agent_id,
                            actor,
                            now,
                            now,
                        ),
                    )
                else:
                    connection.execute(
                        "INSERT INTO platform_model_governance.registry "
                        "(id,revision,environment,created_by,created_at,updated_at) "
                        "VALUES (%s,1,%s,%s,%s,%s)",
                        (identity, config.environment, actor, now, now),
                    )
            else:
                current = self.get(kind, identity)
                if current.revision != expected:
                    raise MetadataError("metadata_revision_conflict")
                if enable and (
                    not current.disabled
                    or config.environment != "TEST"
                    or config != current.configuration
                ):
                    raise MetadataError("model_enable_invalid_transition")
                revision = current.revision + 1
                changed = connection.execute(
                    sql.SQL(
                        "UPDATE {} SET revision=%s,disabled=%s,updated_at=%s{} "
                        "WHERE id=%s AND revision=%s"
                    ).format(
                        table(kind),
                        sql.SQL(",deleted_at=%s,deleted_by=%s" if delete else ""),
                    ),
                    (
                        revision,
                        False if enable else current.disabled or disable or delete,
                        now,
                        *((now, actor) if delete else ()),
                        identity,
                        expected,
                    ),
                )
                if changed.rowcount != 1:
                    raise MetadataError("metadata_revision_conflict")
            payload = config.model_dump(mode="json")
            digest = sha256(config.model_dump_json().encode()).hexdigest()
            connection.execute(
                sql.SQL(
                    "INSERT INTO {} (aggregate_id,revision,configuration,digest,actor_id,trace_id,"
                    "reason,created_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)"
                ).format(table(kind, "_revision")),
                (identity, revision, Jsonb(payload), digest, actor, trace, reason, now),
            )
            if isinstance(config, PolicyConfiguration):
                for key, ref in config.bindings.items():
                    connection.execute(
                        "INSERT INTO platform_model_governance.policy_model_reference "
                        "VALUES (%s,%s,%s,%s,%s)",
                        (identity, revision, key, ref.resource_id, int(ref.version)),
                    )
                if config.parent_policy:
                    connection.execute(
                        "INSERT INTO platform_model_governance.policy_parent_reference "
                        "VALUES (%s,%s,%s,%s)",
                        (
                            identity,
                            revision,
                            config.parent_policy.resource_id,
                            int(config.parent_policy.version),
                        ),
                    )
            operation = kind + (
                ".deleted"
                if delete
                else ".enabled"
                if enable
                else ".disabled"
                if disable
                else ".created"
                if revision == 1
                else ".revised"
            )
            event_id = uuid4()
            event = {
                "schema": "model-governance.v1",
                "id": str(event_id),
                "aggregate_type": kind,
                "aggregate_id": str(identity),
                "revision": revision,
                "operation": operation,
                "actor_id": str(actor),
                "trace_id": str(trace),
            }
            connection.execute(
                "INSERT INTO platform_model_governance.outbox "
                "(id,aggregate_type,aggregate_id,revision,operation,actor_id,trace_id,occurred_at,"
                "payload) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (event_id, kind, identity, revision, operation, actor, trace, now, Jsonb(event)),
            )
            return self.get(kind, identity, include_deleted=delete)

    def purpose_defaults(self) -> tuple[dict[str, Any], ...]:
        with platform_connection(self.dsn, row_factory=dict_row) as connection:
            rows = connection.execute(
                "SELECT d.purpose,d.registry_id,d.revision,r.disabled,"
                "v.configuration->>'name' AS model_name,"
                "v.configuration->>'type' AS model_type,"
                "v.configuration->>'environment' AS model_environment "
                "FROM platform_model_governance.purpose_default d "
                "JOIN platform_model_governance.registry r ON r.id=d.registry_id "
                "JOIN platform_model_governance.registry_revision v "
                "ON v.aggregate_id=r.id AND v.revision=r.revision"
            ).fetchall()
        return tuple(rows)

    def put_purpose_default(
        self,
        purpose: str,
        registry_id: UUID | None,
        actor: UUID,
        trace: UUID,
        expected: int,
    ) -> int | None:
        """Optimistic per-purpose write; returns the new entry revision or None when cleared."""
        now = datetime.now(UTC)
        aggregate_id = uuid5(
            NAMESPACE_URL, f"agent-business-platform/model-purpose-default/{purpose}"
        )
        with platform_connection(self.dsn) as connection:
            row = connection.execute(
                "SELECT revision FROM platform_model_governance.purpose_default "
                "WHERE purpose=%s FOR UPDATE",
                (purpose,),
            ).fetchone()
            current = int(row[0]) if row else 0
            if current != expected:
                raise MetadataError("metadata_revision_conflict")
            if registry_id is None and row is None:
                return None
            latest = connection.execute(
                "SELECT COALESCE(MAX(revision),0)+1 FROM "
                "platform_model_governance.purpose_default_revision "
                "WHERE aggregate_id=%s",
                (aggregate_id,),
            ).fetchone()
            revision = int(latest[0]) if latest else 1
            connection.execute(
                "INSERT INTO platform_model_governance.purpose_default_revision "
                "(aggregate_id,revision,registry_id,actor_id,trace_id,created_at) "
                "VALUES (%s,%s,%s,%s,%s,%s)",
                (aggregate_id, revision, registry_id, actor, trace, now),
            )
            if registry_id is None:
                connection.execute(
                    "DELETE FROM platform_model_governance.purpose_default WHERE purpose=%s",
                    (purpose,),
                )
                operation = "purpose_default.cleared"
            elif row is None:
                connection.execute(
                    "INSERT INTO platform_model_governance.purpose_default "
                    "(purpose,aggregate_id,registry_id,revision,updated_by,"
                    "updated_at,trace_id) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                    (purpose, aggregate_id, registry_id, revision, actor, now, trace),
                )
                operation = "purpose_default.set"
            else:
                connection.execute(
                    "UPDATE platform_model_governance.purpose_default "
                    "SET registry_id=%s,revision=%s,updated_by=%s,"
                    "updated_at=%s,trace_id=%s WHERE purpose=%s",
                    (registry_id, revision, actor, now, trace, purpose),
                )
                operation = "purpose_default.set"
            event_id = uuid4()
            event = {
                "schema": "model-governance.v1",
                "id": str(event_id),
                "aggregate_type": "purpose_default",
                "aggregate_id": str(aggregate_id),
                "revision": revision,
                "operation": operation,
                "actor_id": str(actor),
                "trace_id": str(trace),
            }
            connection.execute(
                "INSERT INTO platform_model_governance.outbox "
                "(id,aggregate_type,aggregate_id,revision,operation,actor_id,trace_id,"
                "occurred_at,payload) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    event_id,
                    "purpose_default",
                    aggregate_id,
                    revision,
                    operation,
                    actor,
                    trace,
                    now,
                    Jsonb(event),
                ),
            )
            return None if operation == "purpose_default.cleared" else revision
