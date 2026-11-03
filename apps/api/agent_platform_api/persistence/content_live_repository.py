"""Immutable rc2 receipts beside the existing journal; no DDL or default activation."""

from uuid import UUID

from psycopg.types.json import Jsonb

from agent_platform_api.content.configuration import ExactConfigurationReference
from agent_platform_api.content.domain import ContentError, digest
from agent_platform_api.content.live_domain import (
    EngineMapping,
    LiveCompletion,
    LiveOperation,
    LivePublication,
    LiveQualification,
    LiveQualificationMaterial,
    OperationKind,
    OperationResult,
)
from agent_platform_api.content.processing import ProcessingState

from .connection import platform_connection
from .content_admission_repository import PostgresConfiguredProcessingRepository


class PostgresLiveContentRepository(PostgresConfiguredProcessingRepository):
    def save_qualification(self, record: LiveQualification) -> LiveQualification:
        payload = record.model_dump(mode="json")
        with platform_connection(self.dsn) as c:
            prior = c.execute(
                "SELECT payload FROM platform_content.live_qualification WHERE id=%s", (record.id,)
            ).fetchone()
            if prior is not None:
                if prior[0] != payload:
                    raise ContentError("live_qualification_identity_conflict")
                return LiveQualification.model_validate(prior[0])
            event = self.content.event(
                "knowledge_live.qualification",
                record.material.asset_id,
                record.actor_id,
                record.trace_id,
            )
            c.execute(
                "INSERT INTO platform_content.live_qualification "
                "(id,generation_id,actor_id,trace_id,digest,payload,issued_at,expires_at,"
                "created_at,event_id) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    record.id,
                    record.material.generation_id,
                    record.actor_id,
                    record.trace_id,
                    digest(payload),
                    Jsonb(payload),
                    record.material.issued_at,
                    record.material.expires_at,
                    record.created_at,
                    event,
                ),
            )
        return record

    def qualification(self, identity: UUID) -> LiveQualification:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT q.payload FROM platform_content.live_qualification q "
                "WHERE q.id=%s AND q.issued_at<=clock_timestamp() "
                "AND q.expires_at>clock_timestamp() "
                "AND NOT EXISTS(SELECT 1 FROM platform_content.live_qualification_revocation r "
                "WHERE r.qualification_id=q.id)",
                (identity,),
            ).fetchone()
        if row is None:
            raise ContentError("live_qualification_unavailable")
        return LiveQualification.model_validate(row[0])

    def existing_document_evidence_qualification(
        self, generation: UUID, actor: UUID, material: LiveQualificationMaterial
    ) -> LiveQualification | None:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT q.payload,q.digest,EXISTS(SELECT 1 FROM "
                "platform_content.live_qualification_revocation r WHERE r.qualification_id=q.id) "
                "FROM platform_content.live_qualification q "
                "WHERE q.generation_id=%s AND q.actor_id=%s AND q.payload->'material'=%s "
                "ORDER BY q.created_at,q.id LIMIT 1",
                (generation, actor, Jsonb(material.model_dump(mode="json"))),
            ).fetchone()
        if row is None:
            return None
        result = LiveQualification.model_validate(row[0])
        if (
            row[2]
            or digest(row[0]) != row[1]
            or result.material != material
            or result.actor_id != actor
        ):
            raise ContentError("live_qualification_unavailable")
        return self.qualification(result.id)

    def qualification_for_document_evidence(self, identity: UUID) -> LiveQualification:
        """Original immutable identity for dedicated successful-document verification only."""
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT q.payload FROM platform_content.live_qualification q WHERE q.id=%s "
                "AND q.issued_at<=clock_timestamp() AND NOT EXISTS(SELECT 1 FROM "
                "platform_content.live_qualification_revocation r WHERE r.qualification_id=q.id)",
                (identity,),
            ).fetchone()
        if row is None:
            raise ContentError("live_qualification_unavailable")
        return LiveQualification.model_validate(row[0])

    def qualification_history(self, reference: ExactConfigurationReference) -> LiveQualification:
        """Exact historical display only; never replaces current execution qualification()."""
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT digest,payload FROM platform_content.live_qualification WHERE id=%s",
                (reference.id,),
            ).fetchone()
        if row is None or digest(row[1]) != row[0]:
            raise ContentError("live_qualification_unavailable")
        record = LiveQualification.model_validate(row[1])
        if record.reference() != reference or record.id != reference.id:
            raise ContentError("live_qualification_unavailable")
        return record

    def revoke(self, identity: UUID, actor: UUID, trace: UUID, reason: str) -> None:
        # Trusted issuer/admin seam only; no public route or implicit account authority.
        if reason not in {
            "dependency_revoked",
            "model_revoked",
            "credential_revoked",
            "budget_revoked",
            "egress_revoked",
            "issuer_revoked",
        }:
            raise ContentError("invalid_live_revocation")
        with platform_connection(self.dsn) as c:
            q = c.execute(
                "SELECT payload FROM platform_content.live_qualification WHERE id=%s", (identity,)
            ).fetchone()
            if q is None:
                raise ContentError("live_qualification_unavailable")
            prior = c.execute(
                "SELECT reason_code FROM platform_content.live_qualification_revocation "
                "WHERE qualification_id=%s",
                (identity,),
            ).fetchone()
            if prior is not None:
                if prior[0] != reason:
                    raise ContentError("live_revocation_conflict")
                return
            record = LiveQualification.model_validate(q[0])
            event = self.content.event(
                "knowledge_live.revocation", record.material.asset_id, actor, trace
            )
            c.execute(
                "INSERT INTO platform_content.live_qualification_revocation "
                "(qualification_id,actor_id,trace_id,reason_code,event_id) VALUES (%s,%s,%s,%s,%s)",
                (identity, actor, trace, reason, event),
            )

    def record_live_admission(
        self, state: ProcessingState, qualification: LiveQualification
    ) -> None:
        with platform_connection(self.dsn) as c:
            prior = c.execute(
                "SELECT qualification_id FROM platform_content.live_processing_admission "
                "WHERE target_id=%s AND state_revision=%s",
                (state.intent_id, state.state_revision),
            ).fetchone()
            if prior is not None:
                if prior[0] != qualification.id:
                    raise ContentError("live_admission_conflict")
                return
            c.execute(
                "INSERT INTO platform_content.live_processing_admission "
                "(target_id,state_revision,qualification_id) VALUES (%s,%s,%s)",
                (state.intent_id, state.state_revision, qualification.id),
            )

    def operation(
        self, target: UUID, attempt: UUID, kind: OperationKind, source: UUID | None
    ) -> LiveOperation | None:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT payload FROM platform_content.live_operation "
                "WHERE target_id=%s AND attempt_id=%s AND kind=%s "
                "AND source_id IS NOT DISTINCT FROM %s",
                (target, attempt, kind, source),
            ).fetchone()
        return LiveOperation.model_validate(row[0]) if row else None

    def save_operation(self, record: LiveOperation, asset: UUID) -> None:
        with platform_connection(self.dsn) as c:
            event = self.content.event(
                "knowledge_live.operation_intent", asset, record.actor_id, record.trace_id
            )
            c.execute(
                "INSERT INTO platform_content.live_operation "
                "(id,target_id,state_revision,generation_id,attempt_id,fence,qualification_id,kind,source_id,"
                "request_digest,actor_id,trace_id,payload,created_at,event_id) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    record.id,
                    record.target_id,
                    record.state_revision,
                    record.generation_id,
                    record.attempt_id,
                    record.fence,
                    record.qualification.id,
                    record.kind,
                    record.source_id,
                    record.request_digest,
                    record.actor_id,
                    record.trace_id,
                    Jsonb(record.model_dump(mode="json")),
                    record.created_at,
                    event,
                ),
            )

    def operation_result(self, identity: UUID) -> OperationResult | None:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT payload FROM platform_content.live_operation_result WHERE operation_id=%s",
                (identity,),
            ).fetchone()
        return OperationResult.model_validate(row[0]) if row else None

    def save_result(self, record: OperationResult, operation: LiveOperation, asset: UUID) -> None:
        if record.operation_id != operation.id:
            raise ContentError("foreign_operation_result")
        payload = record.model_dump(mode="json")
        with platform_connection(self.dsn) as c:
            old = self.operation_result(operation.id)
            if old is not None:
                if old != record:
                    raise ContentError("operation_result_conflict")
                return
            event = self.content.event(
                "knowledge_live.operation_result", asset, operation.actor_id, operation.trace_id
            )
            c.execute(
                "INSERT INTO platform_content.live_operation_result "
                "(operation_id,disposition,response_digest,dataset_id,document_id,"
                "payload,event_id) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (
                    record.operation_id,
                    record.disposition,
                    record.response_digest,
                    record.dataset_id,
                    record.document_id,
                    Jsonb(payload),
                    event,
                ),
            )

    def mappings(self, generation: UUID) -> tuple[EngineMapping, ...]:
        with platform_connection(self.dsn) as c:
            rows = c.execute(
                "SELECT generation_id,source_id,file_id,sha256,operation_id,dataset_id,document_id "
                "FROM platform_content.live_engine_mapping WHERE generation_id=%s "
                "ORDER BY source_id",
                (generation,),
            ).fetchall()
        return tuple(
            EngineMapping(
                generation_id=r[0],
                source_id=r[1],
                file_id=r[2],
                sha256=r[3],
                operation_id=r[4],
                dataset_id=r[5],
                document_id=r[6],
            )
            for r in rows
        )

    def save_mapping(self, record: EngineMapping) -> None:
        with platform_connection(self.dsn) as c:
            c.execute(
                "INSERT INTO platform_content.live_engine_mapping "
                "(generation_id,source_id,file_id,sha256,operation_id,dataset_id,document_id) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (
                    record.generation_id,
                    record.source_id,
                    record.file_id,
                    record.sha256,
                    record.operation_id,
                    record.dataset_id,
                    record.document_id,
                ),
            )

    def save_completion(self, record: LiveCompletion, asset: UUID) -> None:
        payload = record.model_dump(mode="json")
        with platform_connection(self.dsn) as c:
            event = self.content.event(
                "knowledge_live.completion", asset, record.actor_id, record.trace_id
            )
            c.execute(
                "INSERT INTO platform_content.live_completion "
                "(id,target_id,state_revision,generation_id,digest,payload,actor_id,trace_id,"
                "created_at,event_id) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    record.id,
                    record.target_id,
                    record.state_revision,
                    record.material.generation_id,
                    digest(payload),
                    Jsonb(payload),
                    record.actor_id,
                    record.trace_id,
                    record.created_at,
                    event,
                ),
            )

    def completion(self, generation: UUID) -> LiveCompletion:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT payload FROM platform_content.live_completion WHERE generation_id=%s",
                (generation,),
            ).fetchone()
        if row is None:
            raise ContentError("live_completion_unavailable")
        return LiveCompletion.model_validate(row[0])

    def publication_receipt(self, asset: UUID, actor: UUID, key: UUID) -> LivePublication | None:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT payload FROM platform_content.live_publication "
                "WHERE asset_id=%s AND actor_id=%s AND command_key=%s",
                (asset, actor, key),
            ).fetchone()
        return LivePublication.model_validate(row[0]) if row else None

    def save_publication(self, record: LivePublication) -> None:
        payload = record.model_dump(mode="json")
        with platform_connection(self.dsn) as c:
            event = self.content.event(
                "knowledge_live.publication", record.asset_id, record.actor_id, record.trace_id
            )
            c.execute(
                "INSERT INTO platform_content.live_publication "
                "(id,asset_id,source_revision,generation_id,completion_id,qualification_id,actor_id,trace_id,command_key,"
                "request_digest,digest,payload,created_at,event_id) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    record.id,
                    record.asset_id,
                    record.source_revision,
                    record.generation_id,
                    record.completion.id,
                    record.qualification.id,
                    record.actor_id,
                    record.trace_id,
                    record.command_key,
                    record.request_digest,
                    digest(payload),
                    Jsonb(payload),
                    record.created_at,
                    event,
                ),
            )

    def legacy_publication_exists(self, asset: UUID, revision: int) -> bool:
        with platform_connection(self.dsn) as c:
            if c.execute("SELECT to_regclass('platform_content.publication')").fetchone() == (
                None,
            ):
                return False
            return (
                c.execute(
                    "SELECT 1 FROM platform_content.publication WHERE asset_id=%s AND revision=%s",
                    (asset, revision),
                ).fetchone()
                is not None
            )
