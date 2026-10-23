from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from hashlib import sha256
from uuid import UUID, uuid4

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

    def get(self, kind: Kind, identity: UUID, revision: int | None = None) -> MetadataRecord:
        with platform_connection(self.dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                sql.SQL(
                    "SELECT a.id,a.revision,a.environment,a.disabled,a.created_at,a.updated_at,"
                    "r.revision AS selected_revision,r.configuration,"
                    "r.actor_id,r.trace_id,r.reason "
                    "FROM {} a JOIN {} r ON r.aggregate_id=a.id "
                    "AND r.revision=COALESCE(%s,a.revision) WHERE a.id=%s"
                ).format(table(kind), table(kind, "_revision")),
                (revision, identity),
            ).fetchone()
        if row is None:
            raise MetadataError("metadata_not_found")
        row.pop("environment")
        return MetadataRecord.model_validate(row)

    def ids(self, kind: Kind, limit: int, offset: int) -> tuple[UUID, ...]:
        with platform_connection(self.dsn) as connection:
            rows = connection.execute(
                sql.SQL("SELECT id FROM {} ORDER BY id LIMIT %s OFFSET %s").format(table(kind)),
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
                "ORDER BY a.id LIMIT 100", (query,),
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
    ) -> MetadataRecord:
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
                        "UPDATE {} SET revision=%s,disabled=%s,updated_at=%s "
                        "WHERE id=%s AND revision=%s"
                    ).format(table(kind)),
                    (
                        revision,
                        False if enable else current.disabled or disable,
                        now,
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
                ".enabled"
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
            return self.get(kind, identity)
