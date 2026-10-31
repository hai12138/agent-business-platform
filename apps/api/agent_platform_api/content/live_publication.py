"""G3 prepare -> exact Human confirmation -> atomic immutable coverage/publication."""

from collections.abc import Callable
from contextvars import Context
from threading import Thread
from typing import Any
from uuid import UUID, uuid4

from pydantic import TypeAdapter

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.content_provider.domain import BrokerError
from agent_platform_api.events.context import event_context
from agent_platform_api.knowledge_engine.domain import KnowledgeEngineError
from agent_platform_api.persistence.connection import require_standalone_dispatch
from agent_platform_api.persistence.content_live_publication_repository import (
    PostgresPublicationRepository,
)

from .configuration import ConfiguredGeneration
from .domain import ContentError, digest
from .live_commands import LiveCommandService
from .live_contracts import Diagnostic
from .live_domain import LiveCompletion, LivePublication, LiveQualification, PublicationValidation
from .live_publication_domain import (
    CoverageAcceptance,
    PreparePublication,
    PublicationBody,
    PublicationCommand,
    PublicationReceipt,
    PublicationSummaryV2,
    PublishedReportResult,
    PublishReport,
    ReportRecord,
    ReportResult,
    SourceValidation,
    ValidationReport,
)
from .live_requirements import CurrentBusinessRequirements
from .live_validation import LiveExactTextValidator

_BODY: TypeAdapter[PreparePublication | PublishReport] = TypeAdapter(PublicationBody)


class LivePublicationService:
    def __init__(
        self,
        commands: LiveCommandService,
        repository: PostgresPublicationRepository,
        validation: LiveExactTextValidator,
    ) -> None:
        if (
            commands.repository.dsn != repository.dsn
            or validation.repository.dsn != repository.dsn
            or validation.live is not commands.live
        ):
            raise ValueError("cross_database_publication_forbidden")
        self.commands, self.repository, self.validation = commands, repository, validation
        self.live, self.content = commands.live, commands.content
        self.requirements = CurrentBusinessRequirements(self.content)

    @staticmethod
    def _receipt(value: PublicationCommand) -> PublicationReceipt:
        return PublicationReceipt(
            id=value.id,
            asset_id=value.asset_id,
            generation_id=value.body.generation_id,
            operation=value.body.operation,
            idempotency_key=value.body.idempotency_key,
            status="accepted",
        )

    def _issue_publication(
        self, record: ConfiguredGeneration, actor: Subject, trace: UUID
    ) -> LiveQualification:
        reader = getattr(self.live.evidence, "read_qualified", None)
        if reader is None:
            return self.commands._issue(record, actor, trace)
        completed = self.repository.completion(record.id)
        producer = self.repository.qualification(completed.material.qualification.id)
        material = self.live._validate_material(
            record, reader(record, actor, trace, producer.material)
        )
        return self.repository.save_qualification(
            LiveQualification(
                id=uuid4(),
                material=material,
                actor_id=actor.id,
                trace_id=trace,
                created_at=self.repository.clock(),
            )
        )

    def _scope(
        self, value: PublicationCommand, actor: Subject, trace: UUID
    ) -> tuple[ConfiguredGeneration, LiveQualification, LiveCompletion, SourceValidation]:
        if value.actor_id != actor.id:
            raise ContentError("live_command_not_found", 404)
        record = self.commands._publication_scope(
            value.asset_id, value.body.generation_id, actor, trace
        )
        if record.source_revision != value.body.expected_revision:
            raise ContentError("configured_generation_stale")
        qualification = self.live._qualify(record, value.qualification_id, actor, trace)
        completion = self.repository.completion(record.id)
        measured = self.validation.completed_validation(
            record, completion, qualification, actor, trace
        )
        return record, qualification, completion, measured

    def _current_report(
        self, value: PublicationCommand, body: PublishReport, actor: Subject, trace: UUID
    ) -> ReportRecord:
        report = self.repository.report(body.report_id)
        if report.actor_id != actor.id or report.report.asset_id != value.asset_id:
            raise ContentError("live_report_not_found", 404)
        record, _, completion, measured = self._scope(value, actor, trace)
        info = report.report
        requirements, business_digest = self.requirements.read(
            info.business_id,
            info.business_revision,
            tuple(r.id for r in info.requirements),
            actor,
            trace,
        )
        if (
            info.digest,
            info.generation_id,
            info.source_revision,
            info.source_digest,
            report.completion,
            report.measurements,
            report.provider_completions,
            report.mapping_digest,
            info.fidelity,
            report.business_digest,
            info.requirements,
        ) != (
            body.report_digest,
            record.id,
            record.source_revision,
            record.source_digest,
            completion.reference(),
            measured.measurements,
            measured.provider_completions,
            measured.mapping_digest,
            measured.fidelity,
            business_digest,
            requirements.requirements,
        ):
            raise ContentError("live_report_changed")
        confirmations = {c.requirement_id: c for c in body.confirmations}
        if set(confirmations) != {r.id for r in info.requirements}:
            raise ContentError("live_coverage_confirmation_incomplete")
        quotes = {q.id for q in info.quotes}
        if any(not set(c.quote_ids) <= quotes for c in body.confirmations):
            raise ContentError("live_coverage_quote_mismatch")
        return report

    def receipt(self, asset: UUID, key: UUID, actor: Subject, trace: UUID) -> PublicationReceipt:
        with self.content.repository.transaction():
            self.commands._asset(asset, actor, trace)
            value = self.repository.publication_command_by_key(asset, actor.id, key)
            if value is None:
                raise ContentError("live_command_not_found", 404)
            # Historical receipts remain readable after unrelated draft evolution, but
            # never after target/File/publish or selected Business read revocation.
            self.commands._publication_scope(asset, value.body.generation_id, actor, trace)
            if isinstance(value.body, PreparePublication):
                self.requirements._require(value.body.business_id, actor, trace)
            elif isinstance(value.body, PublishReport):
                self.requirements._require(
                    self.repository.report(value.body.report_id).report.business_id, actor, trace
                )
            result = self.repository.publication_outcome(value.id)
            if result is not None:
                return result
            return self._receipt(value).model_copy(
                update={
                    "status": "pending_verification"
                    if self.repository.publication_claimed(value.id)
                    else "accepted"
                }
            )

    def accept(
        self, asset: UUID, body: PublicationBody, actor: Subject, trace: UUID
    ) -> PublicationReceipt:
        body = _BODY.validate_python(body.model_dump())
        with (
            event_context(actor_id=actor.id, actor_kind=actor.kind.value, trace_id=trace),
            self.content.repository.transaction(),
        ):
            self.commands._asset(asset, actor, trace)
            request_digest = digest({"asset": asset, "body": body.model_dump(mode="json")})
            old = self.repository.publication_command_by_key(asset, actor.id, body.idempotency_key)
            if old is not None:
                if old.request_digest != request_digest:
                    raise ContentError("live_command_idempotency_conflict")
                return self.receipt(asset, body.idempotency_key, actor, trace)
            if self.repository.command_by_key(asset, actor.id, body.idempotency_key) is not None:
                raise ContentError("live_command_idempotency_conflict")
            self.repository.require_no_pending(asset, actor.id)
            record = self.commands._publication_scope(asset, body.generation_id, actor, trace)
            if record.source_revision != body.expected_revision:
                raise ContentError("configured_generation_stale")
            if self.repository.legacy_publication_exists(asset, record.source_revision):
                raise ContentError("live_legacy_revision_conflict")
            if self.repository.current_publication(asset, record.source_revision) is not None:
                raise ContentError("live_publication_conflict")
            qualification = self._issue_publication(record, actor, trace)
            value = PublicationCommand(
                id=uuid4(),
                asset_id=asset,
                actor_id=actor.id,
                trace_id=trace,
                body=body,
                request_digest=request_digest,
                qualification_id=qualification.id,
                created_at=self.repository.clock(),
            )
            self._scope(value, actor, trace)
            if isinstance(body, PreparePublication):
                self.requirements.read(
                    body.business_id, body.business_revision, body.requirement_ids, actor, trace
                )
            else:
                self._current_report(value, body, actor, trace)
            self.repository.save_publication_command(value)
            return self._receipt(value)

    def _prepare(self, value: PublicationCommand, actor: Subject) -> None:
        body = value.body
        assert isinstance(body, PreparePublication)
        record, qualification, completion, measured = self._scope(value, actor, value.trace_id)
        requirements, business_digest = self.requirements.read(
            body.business_id, body.business_revision, body.requirement_ids, actor, value.trace_id
        )
        report = ValidationReport(
            id=uuid4(),
            digest="0" * 64,
            asset_id=record.asset_id,
            generation_id=record.id,
            source_revision=record.source_revision,
            source_digest=record.source_digest,
            **requirements.model_dump(),
            quotes=measured.quotes,
            fidelity=measured.fidelity,
            created_at=self.repository.clock(),
        )
        # Construct once solely to calculate the digest; validated value is the only stored form.
        record_data: dict[str, Any] = {
            "report": report,
            "command_id": value.id,
            "actor_id": actor.id,
            "trace_id": value.trace_id,
            "configuration_digest": record.configuration_digest,
            "mapping_digest": measured.mapping_digest,
            "business_digest": business_digest,
            "completion": completion.reference(),
            "qualification": qualification.reference(),
            "measurements": measured.measurements,
            "provider_completions": measured.provider_completions,
        }
        unsigned = ReportRecord.model_construct(**record_data)
        record_data["report"] = report.model_copy(update={"digest": unsigned.calculated_digest()})
        signed = ReportRecord.model_validate(record_data)
        self.repository.save_report(signed, measured)
        self.repository.save_publication_outcome(
            value,
            self._receipt(value).model_copy(
                update={"status": "completed", "result": ReportResult(report=signed.report)}
            ),
        )

    def _publish(self, value: PublicationCommand, actor: Subject) -> None:
        body = value.body
        assert isinstance(body, PublishReport)
        report = self._current_report(value, body, actor, value.trace_id)
        record, qualification, completion, measured = self._scope(value, actor, value.trace_id)
        if (
            self.repository.legacy_publication_exists(value.asset_id, record.source_revision)
            or self.repository.current_publication(value.asset_id, record.source_revision)
            is not None
        ):
            raise ContentError("live_publication_conflict")
        acceptance = CoverageAcceptance(
            id=uuid4(),
            command_id=value.id,
            report_id=report.report.id,
            report_digest=report.report.digest,
            actor_id=actor.id,
            trace_id=value.trace_id,
            confirmations=body.confirmations,
            created_at=self.repository.clock(),
        )
        publication = LivePublication(
            id=uuid4(),
            asset_id=record.asset_id,
            source_revision=record.source_revision,
            generation_id=record.id,
            source_digest=record.source_digest,
            sources=record.sources,
            completion=completion.reference(),
            qualification=qualification.reference(),
            validation=PublicationValidation(
                generation_id=record.id,
                completion=completion.reference(),
                source_digest=record.source_digest,
                fidelity=measured.reference(),
                coverage=type(completion.reference())(
                    id=report.report.id, revision=1, sha256=report.report.digest
                ),
                human_acceptance=acceptance.reference(),
            ),
            actor_id=actor.id,
            trace_id=value.trace_id,
            command_key=body.idempotency_key,
            request_digest=value.request_digest,
            created_at=self.repository.clock(),
        )
        self.repository.save_publication(publication)
        self.repository.save_acceptance(acceptance, publication.id, report)
        summary = PublicationSummaryV2(
            **{
                key: getattr(publication, key)
                for key in ("id", "asset_id", "source_revision", "generation_id", "source_digest")
            },
            report_id=report.report.id,
            report_digest=report.report.digest,
        )
        self.repository.save_publication_outcome(
            value,
            self._receipt(value).model_copy(
                update={"status": "completed", "result": PublishedReportResult(publication=summary)}
            ),
        )

    def execute(self, identity: UUID) -> None:
        require_standalone_dispatch()
        with self.content.repository.transaction():
            value = self.repository.publication_command(identity)
            if not self.repository.claim_publication(value):
                return
        actor = Subject(id=value.actor_id, kind=SubjectKind.HUMAN)
        with event_context(actor_id=actor.id, actor_kind=actor.kind.value, trace_id=value.trace_id):
            try:
                with self.content.repository.transaction():
                    if isinstance(value.body, PreparePublication):
                        self._prepare(value, actor)
                    else:
                        self._publish(value, actor)
            except Exception as error:
                status = "pending_verification"
                diagnostic: Diagnostic = "live_dispatch_unknown"
                if isinstance(error, AccessDeniedError):
                    status, diagnostic = "blocked", "live_authority_changed"
                elif isinstance(error, ContentError):
                    status, diagnostic = "blocked", "live_evidence_changed"
                elif isinstance(error, BrokerError):
                    status, diagnostic = "blocked", "live_execution_unavailable"
                elif isinstance(error, KnowledgeEngineError):
                    status, diagnostic = "blocked", "live_response_unverified"
                with self.content.repository.transaction():
                    self.repository.save_publication_outcome(
                        value,
                        self._receipt(value).model_copy(
                            update={"status": status, "diagnostic_code": diagnostic}
                        ),
                    )

    def launch(
        self, identity: UUID, start: Callable[[Callable[[], None]], None] | None = None
    ) -> None:
        def run() -> None:
            try:
                self.execute(identity)
            except Exception:
                pass

        if start is not None:
            start(lambda: Context().run(run))
        else:
            Thread(
                target=lambda: Context().run(run), name="explicit-content-publication", daemon=True
            ).start()
