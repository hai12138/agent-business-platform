"""G3 immutable report/acceptance and explicit command receipts; no schema installation."""

from uuid import UUID

from psycopg.types.json import Jsonb

from agent_platform_api.content.configuration import ConfiguredGeneration
from agent_platform_api.content.domain import ContentError, digest
from agent_platform_api.content.live_domain import LiveQualification
from agent_platform_api.content.live_publication_domain import (
    CoverageAcceptance,
    PublicationCommand,
    PublicationReceipt,
    ReportRecord,
    SourceValidation,
)

from .connection import platform_connection
from .content_live_command_repository import PostgresLiveCommandRepository
from .content_live_process_recovery import process_entry_not_committed


class PostgresPublicationRepository(PostgresLiveCommandRepository):
    def save_validation(self, value: SourceValidation) -> None:
        with platform_connection(self.dsn) as c:
            event = self.content.event(
                "knowledge_live.source_validation",
                self.configured(value.generation_id).asset_id,
                value.actor_id,
                value.trace_id,
            )
            c.execute(
                "INSERT INTO platform_content.live_source_validation "
                "(id,generation_id,actor_id,attempt_id,fence,digest,payload,event_id) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    value.id,
                    value.generation_id,
                    value.actor_id,
                    value.attempt_id,
                    value.fence,
                    value.reference().sha256,
                    Jsonb(value.model_dump(mode="json")),
                    event,
                ),
            )

    def configured(self, identity: UUID) -> ConfiguredGeneration:
        from .content_configuration_repository import PostgresConfigurationRepository

        return PostgresConfigurationRepository(self.dsn).generation(identity)

    def source_validation(self, generation: UUID, attempt: UUID, fence: UUID) -> SourceValidation:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT payload,digest FROM platform_content.live_source_validation "
                "WHERE generation_id=%s AND attempt_id=%s AND fence=%s",
                (generation, attempt, fence),
            ).fetchone()
        if row is None:
            raise ContentError("live_validation_unavailable")
        value = SourceValidation.model_validate(row[0])
        if value.reference().sha256 != row[1]:
            raise ContentError("live_validation_changed")
        return value

    def report(self, identity: UUID) -> ReportRecord:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT payload FROM platform_content.live_validation_report WHERE id=%s",
                (identity,),
            ).fetchone()
        if row is None:
            raise ContentError("live_report_not_found", 404)
        return ReportRecord.model_validate(row[0])

    def save_report(self, value: ReportRecord, validation: SourceValidation) -> None:
        value = ReportRecord.model_validate(value.model_dump())
        with platform_connection(self.dsn) as c:
            event = self.content.event(
                "knowledge_live.validation_report",
                value.report.asset_id,
                value.actor_id,
                value.trace_id,
            )
            c.execute(
                "INSERT INTO platform_content.live_validation_report "
                "(id,command_id,asset_id,generation_id,source_revision,actor_id,business_id,"
                "business_revision,validation_id,completion_id,qualification_id,"
                "digest,payload,event_id) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    value.report.id,
                    value.command_id,
                    value.report.asset_id,
                    value.report.generation_id,
                    value.report.source_revision,
                    value.actor_id,
                    value.report.business_id,
                    value.report.business_revision,
                    validation.id,
                    value.completion.id,
                    value.qualification.id,
                    value.report.digest,
                    Jsonb(value.model_dump(mode="json")),
                    event,
                ),
            )

    def publication_command(self, identity: UUID) -> PublicationCommand:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT payload FROM platform_content.live_publication_command WHERE id=%s",
                (identity,),
            ).fetchone()
        if row is None:
            raise ContentError("live_command_not_found", 404)
        return PublicationCommand.model_validate(row[0])

    def publication_command_by_key(
        self, asset: UUID, actor: UUID, key: UUID
    ) -> PublicationCommand | None:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT payload FROM platform_content.live_publication_command WHERE "
                "asset_id=%s AND actor_id=%s AND command_key=%s",
                (asset, actor, key),
            ).fetchone()
        return PublicationCommand.model_validate(row[0]) if row else None

    def save_publication_command(self, value: PublicationCommand) -> None:
        with platform_connection(self.dsn) as c:
            event = self.content.event(
                "knowledge_live.publication_command", value.asset_id, value.actor_id, value.trace_id
            )
            c.execute(
                "INSERT INTO platform_content.live_publication_command "
                "(id,asset_id,generation_id,actor_id,command_key,operation,qualification_id,"
                "request_digest,payload,event_id) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    value.id,
                    value.asset_id,
                    value.body.generation_id,
                    value.actor_id,
                    value.body.idempotency_key,
                    value.body.operation,
                    value.qualification_id,
                    value.request_digest,
                    Jsonb(value.model_dump(mode="json")),
                    event,
                ),
            )

    def claim_publication(self, value: PublicationCommand) -> bool:
        with platform_connection(self.dsn) as c:
            if self.publication_claimed(value.id):
                return False
            event = self.content.event(
                "knowledge_live.publication_claim", value.asset_id, value.actor_id, value.trace_id
            )
            c.execute(
                "INSERT INTO "
                "platform_content.live_publication_claim(command_id,event_id) VALUES (%s,%s)",
                (value.id, event),
            )
        return True

    def publication_claimed(self, identity: UUID) -> bool:
        with platform_connection(self.dsn) as c:
            return (
                c.execute(
                    "SELECT 1 FROM platform_content.live_publication_claim WHERE command_id=%s",
                    (identity,),
                ).fetchone()
                is not None
            )

    def publication_outcome(self, identity: UUID) -> PublicationReceipt | None:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT payload FROM platform_content.live_publication_result WHERE command_id=%s",
                (identity,),
            ).fetchone()
        return PublicationReceipt.model_validate(row[0]) if row else None

    def effective_publication_outcome(self, value: PublicationCommand) -> PublicationReceipt | None:
        """Project proven pre-dispatch failure without changing the retained result."""
        with platform_connection(self.dsn):
            result = self.publication_outcome(value.id)
            if result is not None and process_entry_not_committed(
                self.dsn, value.id, value.asset_id, value.actor_id
            ):
                return result.model_copy(
                    update={"status": "blocked", "diagnostic_code": "live_execution_unavailable"}
                )
            return result

    def save_publication_outcome(
        self, value: PublicationCommand, receipt: PublicationReceipt
    ) -> None:
        receipt = PublicationReceipt.model_validate(receipt.model_dump())
        if (
            receipt.id,
            receipt.asset_id,
            receipt.generation_id,
            receipt.operation,
            receipt.idempotency_key,
        ) != (
            value.id,
            value.asset_id,
            value.body.generation_id,
            value.body.operation,
            value.body.idempotency_key,
        ):
            raise ContentError("live_command_result_conflict")
        with platform_connection(self.dsn) as c:
            old = self.publication_outcome(value.id)
            if old is not None:
                if old != receipt:
                    raise ContentError("live_command_result_conflict")
                return
            event = self.content.event(
                "knowledge_live.publication_result", value.asset_id, value.actor_id, value.trace_id
            )
            c.execute(
                "INSERT INTO "
                "platform_content.live_publication_result(command_id,payload,event_id) "
                "VALUES (%s,%s,%s)",
                (value.id, Jsonb(receipt.model_dump(mode="json")), event),
            )

    def save_acceptance(
        self, value: CoverageAcceptance, publication_id: UUID, report: ReportRecord
    ) -> None:
        with platform_connection(self.dsn) as c:
            event = self.content.event(
                "knowledge_live.coverage_acceptance",
                report.report.asset_id,
                value.actor_id,
                value.trace_id,
            )
            c.execute(
                "INSERT INTO platform_content.live_coverage_acceptance "
                "(id,command_id,report_id,report_digest,publication_id,actor_id,digest,"
                "payload,coverage,event_id) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    value.id,
                    value.command_id,
                    value.report_id,
                    value.report_digest,
                    publication_id,
                    value.actor_id,
                    digest(value.model_dump(mode="json")),
                    Jsonb(value.model_dump(mode="json")),
                    Jsonb([r.description for r in report.report.requirements]),
                    event,
                ),
            )

    def processing_qualification(
        self, target: UUID, revision: int, *, document_evidence: bool = False
    ) -> LiveQualification:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT qualification_id FROM platform_content.live_processing_admission "
                "WHERE target_id=%s AND state_revision=%s",
                (target, revision),
            ).fetchone()
        if row is None:
            raise ContentError("live_qualification_unavailable")
        return (
            self.qualification_for_document_evidence(row[0])
            if document_evidence
            else self.qualification(row[0])
        )

    def publication_report(self, publication: UUID) -> tuple[UUID, str] | None:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT report_id,report_digest FROM "
                "platform_content.live_coverage_acceptance WHERE publication_id=%s",
                (publication,),
            ).fetchone()
        return (row[0], row[1]) if row else None
