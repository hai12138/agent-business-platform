"""Normal completed index publication and explicit Business coverage, without old qualifications."""

from collections import defaultdict
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb
from pydantic import AwareDatetime, Field, model_validator

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.events.context import event_context
from agent_platform_api.persistence.connection import platform_connection

from .configuration_service import ConfiguredGenerationService
from .domain import digest
from .execution_domain import ExecutionCommand, ExecutionError, Hash, Value
from .execution_processor import ProcessingReport
from .execution_repository import SCHEMA, PostgresKnowledgeExecution
from .live_requirements import CurrentBusinessRequirements


class CoverageDecision(Value):
    business_id: UUID
    business_revision: int = Field(strict=True, ge=1)
    requirement_id: UUID
    quote_ids: tuple[Hash, ...] = Field(min_length=1, max_length=1000)


class CoverageFact(CoverageDecision):
    business_digest: Hash
    description: str = Field(min_length=1, max_length=1000)


class PublishKnowledge(Value):
    command_id: UUID
    report_digest: Hash
    expected_revision: int = Field(strict=True, ge=1)
    decisions: tuple[CoverageDecision, ...] = Field(default=(), max_length=300)
    idempotency_key: UUID

    @model_validator(mode="after")
    def distinct(self) -> "PublishKnowledge":
        if len({(d.business_id, d.requirement_id) for d in self.decisions}) != len(self.decisions):
            raise ValueError("knowledge_duplicate_coverage_decision")
        return self


class KnowledgePublication(Value):
    id: UUID
    asset_id: UUID
    source_revision: int = Field(strict=True, ge=1)
    generation_id: UUID
    command_id: UUID
    report_digest: Hash
    coverage: tuple[CoverageFact, ...] = Field(max_length=300)
    actor_id: UUID
    trace_id: UUID
    idempotency_key: UUID
    request_digest: Hash
    created_at: AwareDatetime


class NormalKnowledgePublications:
    def __init__(
        self, configurations: ConfiguredGenerationService, repository: PostgresKnowledgeExecution
    ) -> None:
        if configurations.repository.dsn != repository.dsn:
            raise ValueError("cross_database_knowledge_publication")
        self.configurations, self.repository = configurations, repository
        self.content = configurations.content
        self.requirements = CurrentBusinessRequirements(self.content)

    def _asset(
        self,
        asset: UUID,
        revision: int,
        actor: Subject,
        trace: UUID,
        *,
        publish: bool,
        latest: bool | None = None,
        read_only: bool = False,
    ) -> None:
        selected = self.content.asset(asset, actor, trace, revision)
        current = self.content.repository.asset(asset)
        self.content.require(
            actor,
            "knowledge_asset",
            "read" if read_only else "publish" if publish else "retrieve",
            asset,
            "TEST",
            trace,
        )
        if (
            current.disabled
            or selected.disabled
            or selected.environment != "TEST"
            or selected.selected_revision != revision
            or ((publish if latest is None else latest) and current.revision != revision)
        ):
            raise ExecutionError("knowledge_publication_context_changed")

    def report(
        self,
        command: UUID,
        actor: Subject,
        trace: UUID,
        *,
        publish: bool = True,
        read_only: bool = False,
    ) -> ProcessingReport:
        request = self.repository.command(command)
        self._asset(
            request.asset_id,
            request.source_revision,
            actor,
            trace,
            publish=publish,
            read_only=read_only,
        )
        state = self.repository.state(command)
        if request.kind != "process" or state.status != "completed" or state.result is None:
            raise ExecutionError("knowledge_processing_not_completed")
        report = ProcessingReport.model_validate(state.result)
        generation = self.configurations.repository.generation(request.generation_id)
        if generation.asset_id != request.asset_id:
            raise ExecutionError("knowledge_processing_report_changed")
        if (
            report.command_id,
            report.generation_id,
            report.source_digest,
            report.configuration_digest,
        ) != (
            request.id,
            generation.id,
            generation.source_digest,
            generation.configuration_digest,
        ) or {(s.file_id, s.source_sha256) for s in report.sources} != {
            (s.file_id, s.sha256) for s in generation.sources
        }:
            raise ExecutionError("knowledge_processing_report_changed")
        return report

    @staticmethod
    def quote_ids(report: ProcessingReport) -> set[str]:
        return {digest(c.model_dump(mode="json")) for s in report.sources for c in s.citations}

    def _coverage(
        self, body: PublishKnowledge, report: ProcessingReport, actor: Subject, trace: UUID
    ) -> tuple[CoverageFact, ...]:
        available = self.quote_ids(report)
        grouped: dict[tuple[UUID, int], list[CoverageDecision]] = defaultdict(list)
        for decision in body.decisions:
            if not set(decision.quote_ids) <= available:
                raise ExecutionError("knowledge_coverage_quote_mismatch")
            grouped[(decision.business_id, decision.business_revision)].append(decision)
        facts: dict[tuple[UUID, UUID], CoverageFact] = {}
        for (business, revision), decisions in grouped.items():
            current, blueprint = self.requirements.read(
                business, revision, tuple(d.requirement_id for d in decisions), actor, trace
            )
            descriptions = {r.id: r.description for r in current.requirements}
            for decision in decisions:
                facts[(business, decision.requirement_id)] = CoverageFact(
                    **decision.model_dump(),
                    business_digest=blueprint,
                    description=descriptions[decision.requirement_id],
                )
        return tuple(facts[(d.business_id, d.requirement_id)] for d in body.decisions)

    def by_id(self, identity: UUID) -> KnowledgePublication:
        with platform_connection(self.repository.dsn) as c:
            row = c.execute(
                f"SELECT payload FROM {SCHEMA}.publication WHERE id=%s", (identity,)
            ).fetchone()
        if row is None:
            raise ExecutionError("knowledge_publication_not_found")
        return KnowledgePublication.model_validate(row[0])

    def latest_revision(self, asset: UUID) -> int | None:
        with platform_connection(self.repository.dsn) as c:
            row = c.execute(
                f"SELECT max(source_revision) FROM {SCHEMA}.publication WHERE asset_id=%s",
                (asset,),
            ).fetchone()
        return int(row[0]) if row and row[0] is not None else None

    def by_version(self, asset: UUID, revision: int) -> KnowledgePublication | None:
        with platform_connection(self.repository.dsn) as c:
            row = c.execute(
                f"SELECT payload FROM {SCHEMA}.publication "
                "WHERE asset_id=%s AND source_revision=%s",
                (asset, revision),
            ).fetchone()
        return KnowledgePublication.model_validate(row[0]) if row else None

    def receipt(self, asset: UUID, key: UUID, actor: Subject, trace: UUID) -> KnowledgePublication:
        with self.repository.transaction():
            with platform_connection(self.repository.dsn) as c:
                row = c.execute(
                    f"SELECT payload FROM {SCHEMA}.publication "
                    "WHERE asset_id=%s AND actor_id=%s AND idempotency_key=%s",
                    (asset, actor.id, key),
                ).fetchone()
            if row is None:
                raise ExecutionError("knowledge_publication_receipt_not_found")
            value = KnowledgePublication.model_validate(row[0])
            # An unrelated newer draft must not hide a retained original receipt.
            self._asset(asset, value.source_revision, actor, trace, publish=True, latest=False)
            return value

    def publish(
        self, asset: UUID, body: PublishKnowledge, actor: Subject, trace: UUID
    ) -> KnowledgePublication:
        with (
            event_context(actor_id=actor.id, actor_kind=actor.kind.value, trace_id=trace),
            self.repository.transaction(),
        ):
            # Serialize this version, including two different publishers/keys.
            with platform_connection(self.repository.dsn) as c:
                c.execute(
                    "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                    ("knowledge-publication:" + str(asset),),
                )
                row = c.execute(
                    f"SELECT payload FROM {SCHEMA}.publication "
                    "WHERE asset_id=%s AND actor_id=%s AND idempotency_key=%s",
                    (asset, actor.id, body.idempotency_key),
                ).fetchone()
            request_digest = digest(body.model_dump(mode="json"))
            if row:
                value = KnowledgePublication.model_validate(row[0])
                self._asset(asset, value.source_revision, actor, trace, publish=True, latest=False)
                if value.request_digest != request_digest:
                    raise ExecutionError("knowledge_idempotency_conflict")
                return value
            request = self.repository.command(body.command_id)
            if request.asset_id != asset or request.source_revision != body.expected_revision:
                raise ExecutionError("knowledge_publication_context_changed")
            report = self.report(request.id, actor, trace)
            if report.digest() != body.report_digest:
                raise ExecutionError("knowledge_processing_report_changed")
            if (
                self.content.repository.published_coverage(asset, body.expected_revision)
                is not None
            ):
                raise ExecutionError("knowledge_version_already_published")
            coverage = self._coverage(body, report, actor, trace)
            value = KnowledgePublication(
                id=uuid4(),
                asset_id=asset,
                source_revision=request.source_revision,
                generation_id=request.generation_id,
                command_id=request.id,
                report_digest=report.digest(),
                coverage=coverage,
                actor_id=actor.id,
                trace_id=trace,
                idempotency_key=body.idempotency_key,
                request_digest=request_digest,
                created_at=self.repository.now(),
            )
            event = self.content.repository.event(
                "knowledge_execution.published", asset, actor.id, trace
            )
            with platform_connection(self.repository.dsn) as c:
                c.execute(
                    f"INSERT INTO {SCHEMA}.publication "
                    "(id,asset_id,source_revision,generation_id,command_id,actor_id,"
                    "idempotency_key,payload,report,coverage,event_id) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (
                        value.id,
                        asset,
                        value.source_revision,
                        value.generation_id,
                        value.command_id,
                        actor.id,
                        value.idempotency_key,
                        Jsonb(value.model_dump(mode="json")),
                        Jsonb(report.model_dump(mode="json")),
                        Jsonb([c.description for c in coverage]),
                        event,
                    ),
                )
            return value

    def require(self, command: ExecutionCommand) -> None:
        if command.kind != "retrieve" or command.publication_id is None:
            raise ExecutionError("knowledge_exact_publication_required")
        value = self.by_id(command.publication_id)
        if (value.asset_id, value.source_revision, value.generation_id) != (
            command.asset_id,
            command.source_revision,
            command.generation_id,
        ):
            raise ExecutionError("knowledge_publication_context_changed")
        actor = Subject(command.actor_id, SubjectKind.HUMAN)
        self._asset(value.asset_id, value.source_revision, actor, command.trace_id, publish=False)
        report = self.report(value.command_id, actor, command.trace_id, publish=False)
        if (
            report.digest() != value.report_digest
            or self.content.repository.published_coverage(value.asset_id, value.source_revision)
            is None
        ):
            raise ExecutionError("knowledge_processing_report_changed")
