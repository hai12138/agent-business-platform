from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from agent_platform_api.authorization.tenancy import creation_tenant, view_ids
from agent_platform_api.content.domain import (
    AssetRecord,
    Capabilities,
    CommandReceipt,
    ContentError,
    FileRecord,
    IndexGeneration,
    Operation,
    ProcessingIntent,
    SourceRecord,
    digest,
)

from .connection import platform_connection
from .content_publication_reads import publication_relation


class PostgresContentRepository:
    def __init__(self, dsn: str) -> None:
        self.dsn = dsn
        self._model_pins: bool | None = None

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self.dsn):
            yield

    def event(
        self,
        operation: str,
        identity: UUID,
        actor: UUID,
        trace: UUID,
        extra: dict[str, int | str] | None = None,
    ) -> UUID:
        identity_event = uuid4()
        with platform_connection(self.dsn) as connection:
            connection.execute(
                "INSERT INTO platform_content.outbox(id,payload) VALUES (%s,%s)",
                (
                    identity_event,
                    Jsonb(
                        {
                            "schema": "content.v1",
                            "id": str(identity_event),
                            "operation": operation,
                            "resource_id": str(identity),
                            "actor_id": str(actor),
                            "trace_id": str(trace),
                            **(extra or {}),
                        }
                    ),
                ),
            )
        return identity_event

    def receipt(
        self,
        actor: UUID,
        operation: Operation,
        scope: UUID,
        key: UUID,
        request_digest: str | None = None,
    ) -> CommandReceipt | None:
        with platform_connection(self.dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                "SELECT idempotency_key,operation,resource_id,target_id,"
                "accepted_revision,event_id,created_at,"
                "request_digest FROM platform_content.command_receipt WHERE actor_id=%s "
                "AND operation=%s AND scope_id=%s AND idempotency_key=%s",
                (actor, operation, scope, key),
            ).fetchone()
        if row is None:
            return None
        previous = row.pop("request_digest")
        if request_digest is not None and previous != request_digest:
            raise ContentError("content_idempotency_conflict")
        return CommandReceipt.model_validate(row)

    def accept(
        self,
        actor: UUID,
        operation: Operation,
        scope: UUID,
        key: UUID,
        resource: UUID,
        target: UUID,
        environment: str,
        request_digest: str,
        event: UUID,
        revision: int | None = None,
    ) -> CommandReceipt:
        with platform_connection(self.dsn) as connection:
            connection.execute(
                "INSERT INTO platform_content.command_receipt "
                "(actor_id,operation,scope_id,idempotency_key,resource_id,target_id,environment,"
                "request_digest,event_id,accepted_revision) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    actor,
                    operation,
                    scope,
                    key,
                    resource,
                    target,
                    environment,
                    request_digest,
                    event,
                    revision,
                ),
            )
        result = self.receipt(actor, operation, scope, key)
        assert result is not None
        return result

    def latest_published_revision(self, identity: UUID) -> int | None:
        """Newest published source revision of an asset (CR-KNOWLEDGE-SIMPLIFY-20261207)."""
        with platform_connection(self.dsn) as connection:
            relation = publication_relation(connection)
            if relation is None:
                return None
            row = connection.execute(
                "SELECT max(revision) FROM (" + relation + ") publications WHERE asset_id=%s",
                (identity,),
            ).fetchone()
        return int(row[0]) if row and row[0] is not None else None

    def published_coverage(self, identity: UUID, revision: int) -> tuple[str, ...] | None:
        """Read either exact immutable origin; absent/ambiguous revisions stay unavailable."""
        with platform_connection(self.dsn) as connection:
            relation = publication_relation(connection)
            if relation is None:
                return None
            row = connection.execute(
                "SELECT coverage,origin FROM (" + relation + ") publications "
                "WHERE asset_id=%s AND revision=%s",
                (identity, revision),
            ).fetchone()
        if row is None:
            return None
        coverage = row[0]
        if row[1] == "live_rc2":
            return ()  # Publication does not manufacture requirement coverage.
        if row[1] == "normal_rc2" and coverage == []:
            return ()  # A general published index may have no Business coverage claim.
        if (
            not isinstance(coverage, list)
            or not coverage
            or any(not isinstance(value, str) or not value.strip() for value in coverage)
        ):
            raise ContentError("knowledge_publication_invalid")
        return tuple(coverage)

    def file(self, identity: UUID) -> FileRecord:
        with platform_connection(self.dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                "SELECT id,owner_id,environment,name,media_type,byte_length,sha256,disabled,"
                "created_at,trace_id FROM platform_content.file WHERE id=%s",
                (identity,),
            ).fetchone()
        if row is None:
            raise ContentError("file_not_found", 404)
        return FileRecord.model_validate(row)

    def read_bytes(self, identity: UUID) -> bytes:
        with platform_connection(self.dsn) as connection:
            row = connection.execute(
                "SELECT content FROM platform_content.file WHERE id=%s",
                (identity,),
            ).fetchone()
        if row is None:
            raise ContentError("file_not_found", 404)
        return bytes(row[0])

    def store_file(
        self,
        identity: UUID,
        actor: UUID,
        environment: str,
        name: str,
        media_type: str,
        content: bytes,
        sha: str,
        trace: UUID,
        event: UUID,
        quota: int,
    ) -> FileRecord:
        with platform_connection(self.dsn) as connection:
            capacity = connection.execute(
                "SELECT original_bytes FROM platform_content.capacity WHERE singleton FOR UPDATE"
            ).fetchone()
            if capacity is None or capacity[0] + len(content) > quota:
                raise ContentError("content_capacity_exceeded", 413)
            connection.execute(
                "INSERT INTO platform_content.file "
                "(id,owner_id,environment,name,media_type,content,byte_length,"
                "sha256,trace_id,event_id) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    identity,
                    actor,
                    environment,
                    name,
                    media_type,
                    content,
                    len(content),
                    sha,
                    trace,
                    event,
                ),
            )
        return self.file(identity)

    def sources(self, identity: UUID, revision: int) -> tuple[SourceRecord, ...]:
        with platform_connection(self.dsn, row_factory=dict_row) as connection:
            rows = connection.execute(
                "SELECT id,file_id,sha256,label,position FROM platform_content.source "
                "WHERE asset_id=%s AND revision=%s ORDER BY position",
                (identity, revision),
            ).fetchall()
        return tuple(SourceRecord.model_validate(row) for row in rows)

    def public_available(self) -> bool:
        with platform_connection(self.dsn) as connection:
            row = connection.execute(
                "SELECT to_regclass('platform_content.asset_public')"
            ).fetchone()
        return row is not None and row[0] is not None

    def public_assets(self, identities: tuple[UUID, ...]) -> frozenset[UUID]:
        """The given knowledge bases that are marked public (none before migration 0151)."""
        if not identities or not self.public_available():
            return frozenset()
        with platform_connection(self.dsn) as connection:
            rows = connection.execute(
                "SELECT a.id FROM platform_content.asset a "
                "JOIN platform_content.asset_public p ON p.asset_id = a.id "
                "WHERE a.id = ANY(%s) AND p.public AND NOT a.disabled",
                (list(identities),),
            ).fetchall()
        return frozenset(row[0] for row in rows)

    def visitor_may(
        self, user: UUID, resource: str, action: str, identity: UUID | None
    ) -> bool | None:
        """None: `user` is not a system visitor user. Otherwise whether that user may do this: only
        read/retrieve on a public knowledge base, and read of a file that is its source."""
        if not self.public_available():
            return None
        with platform_connection(self.dsn) as connection:
            system = connection.execute(
                "SELECT 1 FROM platform_visitor.system_users WHERE platform_user_id = %s", (user,)
            ).fetchone()
            if system is None:
                return None
            if identity is None:
                return False
            if resource == "knowledge_asset" and action in ("read", "retrieve"):
                return bool(self.public_assets((identity,)))
            if resource == "file" and action == "read":
                row = connection.execute(
                    "SELECT 1 FROM platform_content.source s "
                    "JOIN platform_content.asset_public p ON p.asset_id = s.asset_id AND p.public "
                    "JOIN platform_content.asset a ON a.id = s.asset_id AND NOT a.disabled "
                    "WHERE s.file_id = %s LIMIT 1",
                    (identity,),
                ).fetchone()
                return row is not None
            return False

    def set_public(self, identity: UUID, public: bool, actor: UUID | None = None) -> None:
        with platform_connection(self.dsn) as connection:
            connection.execute(
                "INSERT INTO platform_content.asset_public (asset_id, public, changed_by) "
                "VALUES (%s, %s, %s) ON CONFLICT (asset_id) DO UPDATE "
                "SET public = EXCLUDED.public, changed_by = EXCLUDED.changed_by, "
                "changed_at = now()",
                (identity, public, actor),
            )

    def model_pins_available(self) -> bool:
        if self._model_pins is None:
            with platform_connection(self.dsn) as connection:
                self._model_pins = (
                    connection.execute(
                        "SELECT 1 FROM information_schema.columns "
                        "WHERE table_schema='platform_content' AND table_name='asset_revision' "
                        "AND column_name='embedding_registry_id'"
                    ).fetchone()
                    is not None
                )
        return self._model_pins

    def knowledge_model_admitted(
        self, identity: UUID, revision: int, model_type: str, environment: str
    ) -> bool:
        """A knowledge draft may name only the current, connection-tested model revision."""
        with platform_connection(self.dsn) as connection:
            row = connection.execute(
                "SELECT r.disabled,r.environment,r.revision,v.configuration->>'type' "
                "FROM platform_model_governance.registry r "
                "JOIN platform_model_governance.registry_revision v "
                "ON v.aggregate_id=r.id AND v.revision=r.revision WHERE r.id=%s",
                (identity,),
            ).fetchone()
            if (
                row is None
                or row[0]
                or row[1] != environment
                or int(row[2]) != revision
                or row[3] != model_type
            ):
                return False
            tested = connection.execute(
                "SELECT t.status,t.evidence_kind "
                "FROM platform_model_credentials.binding_revision b "
                "JOIN platform_model_credentials.connection_test t "
                "ON t.registry_id=b.registry_id AND t.registry_revision=b.registry_revision "
                "AND t.generation=b.generation "
                "WHERE b.registry_id=%s AND b.registry_revision=%s AND NOT b.revoked "
                "ORDER BY t.created_at DESC LIMIT 1",
                (identity, revision),
            ).fetchone()
        return tested is not None and tested[0] == "passed" and tested[1] == "real_provider"

    def asset(self, identity: UUID, revision: int | None = None) -> AssetRecord:
        pins = self.model_pins_available()
        with platform_connection(self.dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                "SELECT a.id,a.environment,a.owner_id,a.revision,a.disabled,a.created_at,"
                "r.revision AS selected_revision,r.name,r.description,"
                "r.actor_id,r.trace_id,r.reason"
                + (
                    ",r.embedding_registry_id,r.embedding_revision,"
                    "r.reranker_registry_id,r.reranker_revision"
                    if pins
                    else ""
                )
                + " FROM platform_content.asset a JOIN platform_content.asset_revision r "
                "ON r.asset_id=a.id AND r.revision=COALESCE(%s,a.revision) WHERE a.id=%s",
                (revision, identity),
            ).fetchone()
        if row is None:
            raise ContentError("knowledge_asset_not_found", 404)
        selected = row["selected_revision"]
        payload = {
            "id": row["id"],
            "environment": row["environment"],
            "owner_id": row["owner_id"],
            "revision": row["revision"],
            "disabled": row["disabled"],
            "created_at": row["created_at"],
            "selected_revision": selected,
            "name": row["name"],
            "description": row["description"],
            "actor_id": row["actor_id"],
            "trace_id": row["trace_id"],
            "reason": row["reason"],
            "sources": self.sources(identity, selected),
        }
        if pins and row["embedding_registry_id"] is not None:
            payload["embedding_model"] = {
                "id": row["embedding_registry_id"],
                "revision": row["embedding_revision"],
            }
        if pins and row["reranker_registry_id"] is not None:
            payload["reranker_model"] = {
                "id": row["reranker_registry_id"],
                "revision": row["reranker_revision"],
            }
        if self.public_assets((identity,)):
            payload["public"] = True
        return AssetRecord.model_validate(payload)

    def ids(self, limit: int, offset: int) -> tuple[UUID, ...]:
        with platform_connection(self.dsn) as connection:
            rows = connection.execute(
                "SELECT id FROM platform_content.asset "
                "WHERE (%s::uuid[] IS NULL OR tenant_id = ANY(%s::uuid[])) "
                "ORDER BY id LIMIT %s OFFSET %s",
                (view_ids(), view_ids(), limit, offset),
            ).fetchall()
        return tuple(row[0] for row in rows)

    def save_asset(
        self,
        identity: UUID,
        actor: UUID,
        environment: str,
        revision: int,
        name: str,
        description: str,
        reason: str,
        trace: UUID,
        event: UUID,
        sources: tuple[SourceRecord, ...],
        *,
        embedding: tuple[UUID, int] | None = None,
        reranker: tuple[UUID, int] | None = None,
    ) -> AssetRecord:
        with platform_connection(self.dsn) as connection:
            if revision == 1:
                connection.execute(
                    "INSERT INTO platform_content.asset"
                    "(id,owner_id,environment,revision,event_id,tenant_id) "
                    "VALUES (%s,%s,%s,1,%s,%s)",
                    (identity, actor, environment, event, creation_tenant()),
                )
            else:
                result = connection.execute(
                    "UPDATE platform_content.asset SET revision=%s,event_id=%s "
                    "WHERE id=%s AND revision=%s AND NOT disabled",
                    (revision, event, identity, revision - 1),
                )
                if result.rowcount != 1:
                    raise ContentError("content_revision_conflict")
            if embedding is not None or reranker is not None:
                if not self.model_pins_available():
                    raise ContentError("knowledge_model_not_admitted")
            if self.model_pins_available():
                connection.execute(
                    "INSERT INTO platform_content.asset_revision "
                    "(asset_id,revision,name,description,actor_id,trace_id,reason,"
                    "event_id,source_count,embedding_registry_id,embedding_revision,"
                    "reranker_registry_id,reranker_revision) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (
                        identity,
                        revision,
                        name,
                        description,
                        actor,
                        trace,
                        reason,
                        event,
                        len(sources),
                        None if embedding is None else embedding[0],
                        None if embedding is None else embedding[1],
                        None if reranker is None else reranker[0],
                        None if reranker is None else reranker[1],
                    ),
                )
            else:
                connection.execute(
                    "INSERT INTO platform_content.asset_revision "
                    "(asset_id,revision,name,description,actor_id,trace_id,reason,"
                    "event_id,source_count) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (
                        identity,
                        revision,
                        name,
                        description,
                        actor,
                        trace,
                        reason,
                        event,
                        len(sources),
                    ),
                )
            for source in sources:
                connection.execute(
                    "INSERT INTO platform_content.source"
                    "(id,asset_id,revision,position,file_id,sha256,label) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                    (
                        source.id,
                        identity,
                        revision,
                        source.position,
                        source.file_id,
                        source.sha256,
                        source.label,
                    ),
                )
        return self.asset(identity)

    def disable(self, kind: str, identity: UUID, event: UUID) -> None:
        statement = {
            "file": "UPDATE platform_content.file SET disabled=true,event_id=%s "
            "WHERE id=%s AND NOT disabled",
            "knowledge_asset": "UPDATE platform_content.asset SET disabled=true,event_id=%s "
            "WHERE id=%s AND NOT disabled",
        }[kind]
        with platform_connection(self.dsn) as connection:
            if connection.execute(statement, (event, identity)).rowcount != 1:
                raise ContentError("content_already_disabled")

    def capture(
        self,
        identity: UUID,
        generation: UUID,
        asset: AssetRecord,
        actor: UUID,
        trace: UUID,
        event: UUID,
    ) -> ProcessingIntent:
        now = datetime.now(UTC)
        plan = IndexGeneration(
            id=generation,
            asset_id=asset.id,
            revision=asset.revision,
            sources=asset.sources,
            input_digest=digest([s.model_dump(mode="json") for s in asset.sources]),
            engine_source_commit="a024bea0cd93f39e6652a42bf84dd20c55bc560b",
            engine_image_digest="sha256:e6b3f1a185c0a70abb3a72e1092415df8c5c6a4fae0089545554f2936c4b27ab",
            created_at=now,
        )
        with platform_connection(self.dsn) as connection:
            connection.execute(
                "INSERT INTO platform_content.generation "
                "(id,asset_id,revision,input_digest,adapter_profile,engine_source_commit,engine_image_digest,"
                "processing_configuration,model_configuration,created_at,event_id,source_count) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    generation,
                    asset.id,
                    asset.revision,
                    plan.input_digest,
                    plan.adapter_profile,
                    plan.engine_source_commit,
                    plan.engine_image_digest,
                    plan.processing_configuration,
                    plan.model_configuration,
                    now,
                    event,
                    len(asset.sources),
                ),
            )
            connection.execute(
                "INSERT INTO platform_content.intent "
                "(id,generation_id,asset_id,revision,actor_id,trace_id,state,"
                "state_revision,attempt,blockers,event_id) "
                "VALUES (%s,%s,%s,%s,%s,%s,'blocked',1,0,%s,%s)",
                (
                    identity,
                    generation,
                    asset.id,
                    asset.revision,
                    actor,
                    trace,
                    Jsonb(list(Capabilities.model_fields["blockers"].default)),
                    event,
                ),
            )
        return self.intent(asset.id, identity)

    def intent(self, asset_id: UUID, identity: UUID) -> ProcessingIntent:
        with platform_connection(self.dsn, row_factory=dict_row) as connection:
            row: dict[str, Any] | None = connection.execute(
                "SELECT i.id,i.generation_id,i.state,i.state_revision,i.attempt,"
                "i.blockers,i.created_at,"
                "a.revision AS current_revision,a.disabled FROM platform_content.intent i "
                "JOIN platform_content.asset a ON a.id=i.asset_id WHERE i.id=%s AND i.asset_id=%s",
                (identity, asset_id),
            ).fetchone()
            if row is None:
                raise ContentError("content_intent_not_found", 404)
            generation = connection.execute(
                "SELECT id,asset_id,revision,input_digest,adapter_profile,engine_source_commit,"
                "engine_image_digest,processing_configuration,model_configuration,created_at "
                "FROM platform_content.generation WHERE id=%s",
                (row.pop("generation_id"),),
            ).fetchone()
        assert generation is not None
        generation["sources"] = self.sources(asset_id, generation["revision"])
        disabled = row.pop("disabled")
        return ProcessingIntent.model_validate(
            {
                **row,
                "generation": generation,
                "current": not disabled and generation["revision"] == row["current_revision"],
            }
        )

    def intent_ids(self, asset_id: UUID) -> tuple[UUID, ...]:
        with platform_connection(self.dsn) as connection:
            rows = connection.execute(
                "SELECT id FROM platform_content.intent WHERE asset_id=%s "
                "ORDER BY created_at DESC,id LIMIT 100",
                (asset_id,),
            ).fetchall()
        return tuple(row[0] for row in rows)
