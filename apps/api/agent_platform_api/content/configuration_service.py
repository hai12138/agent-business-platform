"""Production-composed local capture. All engine execution remains fail closed."""

from uuid import UUID

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.events.context import event_context
from agent_platform_api.knowledge_engine.boundary import KnowledgeRetrievalBoundary
from agent_platform_api.knowledge_engine.domain import (
    KnowledgeEngineError,
    KnowledgeGeneration,
    KnowledgeSource,
    RetrievalInput,
    RetrievalObservation,
)
from agent_platform_api.persistence.content_configuration_repository import (
    PostgresConfigurationRepository,
)

from .configuration import (
    CaptureConfiguredGeneration,
    ConfigurationAdmission,
    ConfiguredGeneration,
    LocalKnowledgeCatalog,
    LocalKnowledgeConfiguration,
)
from .domain import AssetRecord, ContentError, digest
from .service import ContentService


class ConfiguredGenerationService:
    def __init__(
        self,
        content: ContentService,
        repository: PostgresConfigurationRepository,
        configurations: tuple[LocalKnowledgeConfiguration, ...] = (),
    ) -> None:
        if content.repository.dsn != repository.dsn:
            raise ValueError("cross_database_configuration_forbidden")
        self.content, self.repository = content, repository
        self.catalog = LocalKnowledgeCatalog(configurations)

    def _ingest(self, asset: UUID, actor: Subject, trace: UUID) -> AssetRecord:
        record = self.content.asset(asset, actor, trace)
        self.content.require(actor, "knowledge_asset", "ingest", asset, record.environment, trace)
        if record.disabled:
            raise ContentError("knowledge_asset_disabled")
        return record

    def options(
        self, asset: UUID, actor: Subject, trace: UUID
    ) -> tuple[int, tuple[LocalKnowledgeConfiguration, ...]]:
        with self.content.repository.transaction():
            record = self._ingest(asset, actor, trace)
            self.content.source_access(record, actor, trace)
            return record.revision, self.catalog.entries(record.environment)

    def page(
        self, asset: UUID, revision: int, actor: Subject, trace: UUID,
        *, limit: int = 20, offset: int = 0,
    ) -> tuple[tuple[ConfiguredGeneration, ...], int | None]:
        with self.content.repository.transaction():
            record = self.content.asset(asset, actor, trace, revision)
            self.content.source_access(record, actor, trace)
            return self.repository.page(asset, revision, limit, offset)

    def read(
        self,
        asset: UUID,
        identity: UUID,
        actor: Subject,
        trace: UUID,
    ) -> ConfiguredGeneration:
        with self.content.repository.transaction():
            self.content.asset(asset, actor, trace)
            record = self.repository.generation(identity)
            if record.asset_id != asset:
                raise ContentError("configured_generation_not_found", 404)
            self.content.asset(asset, actor, trace, record.source_revision)
            return record

    def capture(
        self,
        asset: UUID,
        body: CaptureConfiguredGeneration,
        actor: Subject,
        trace: UUID,
    ) -> ConfiguredGeneration:
        body = CaptureConfiguredGeneration.model_validate(body.model_dump())
        with (
            event_context(actor_id=actor.id, actor_kind=actor.kind.value, trace_id=trace),
            self.content.repository.transaction(),
        ):
            current = self._ingest(asset, actor, trace)
            request_digest = digest(body.model_dump(mode="json"))
            old = self.repository.receipt(actor.id, asset, body.idempotency_key)
            if old is not None:
                if old.request_digest != request_digest:
                    raise ContentError("configured_generation_idempotency_conflict")
                return self.read(asset, old.id, actor, trace)
            if current.revision != body.expected_revision or not current.sources:
                raise ContentError("configured_generation_source_conflict")
            configuration = self.catalog.resolve(body.configuration)
            if configuration.environment != current.environment:
                raise ContentError("knowledge_configuration_environment_conflict")
            return self.repository.capture(
                current, configuration, actor.id, trace, body.idempotency_key, request_digest
            )

    def receipt(
        self,
        asset: UUID,
        key: UUID,
        actor: Subject,
        trace: UUID,
    ) -> ConfiguredGeneration:
        with self.content.repository.transaction():
            self._ingest(asset, actor, trace)
            record = self.repository.receipt(actor.id, asset, key)
            if record is None:
                raise ContentError("configured_generation_receipt_not_found", 404)
            return self.read(asset, record.id, actor, trace)

    def _assessment(
        self, record: ConfiguredGeneration, current: AssetRecord
    ) -> ConfigurationAdmission:
        result = ConfigurationAdmission(generation_id=record.id)
        blockers = list(result.blockers)
        if current.disabled:
            blockers.append("knowledge_asset_disabled")
        if current.revision != record.source_revision:
            blockers.append("configured_generation_stale")
        try:
            self.catalog.resolve(record.configuration.reference())
        except ContentError as error:
            blockers.append(error.code)
        return ConfigurationAdmission(generation_id=record.id, blockers=tuple(blockers))

    def admission(
        self,
        asset: UUID,
        identity: UUID,
        actor: Subject,
        trace: UUID,
    ) -> ConfigurationAdmission:
        with self.content.repository.transaction():
            record = self.read(asset, identity, actor, trace)
            current = self.content.asset(asset, actor, trace)
            self.content.require(
                actor, "knowledge_asset", "ingest", asset, current.environment, trace
            )
            return self._assessment(record, current)

    def retrieve(
        self,
        asset: UUID,
        body: RetrievalInput,
        actor: Subject,
        trace: UUID,
    ) -> RetrievalObservation:
        # Real stored catalog + current authority; default KnowledgeEngine is unavailable.
        boundary = KnowledgeRetrievalBoundary(
            _ConfiguredCatalog(self, asset, actor, trace),
            _ConfiguredAuthority(self, asset, trace),
        )
        return boundary.retrieve(actor, body)


class _ConfiguredCatalog:
    def __init__(
        self,
        service: ConfiguredGenerationService,
        asset: UUID,
        actor: Subject,
        trace: UUID,
    ) -> None:
        self.service, self.asset, self.actor, self.trace = service, asset, actor, trace

    def generation(self, identity: UUID) -> KnowledgeGeneration:
        with self.service.content.repository.transaction():
            record = self.service.read(self.asset, identity, self.actor, self.trace)
            current = self.service.content.asset(self.asset, self.actor, self.trace)
            if not self.service._assessment(record, current).allowed:
                raise KnowledgeEngineError("configured_generation_not_admitted")
            return KnowledgeGeneration(
                id=record.id,
                asset_id=record.asset_id,
                asset_version=record.source_revision,
                sources=tuple(
                    KnowledgeSource(id=s.id, file_id=s.file_id, sha256=s.sha256)
                    for s in record.sources
                ),
            )


class _ConfiguredAuthority:
    def __init__(self, service: ConfiguredGenerationService, asset: UUID, trace: UUID) -> None:
        self.service, self.asset, self.trace = service, asset, trace

    def sources(self, subject: Subject, generation: KnowledgeGeneration) -> tuple[UUID, ...]:
        record = self.service.read(self.asset, generation.id, subject, self.trace)
        if (
            record.asset_id != generation.asset_id
            or record.source_revision != generation.asset_version
        ):
            raise KnowledgeEngineError("knowledge_generation_mismatch")
        return tuple(source.id for source in record.sources)


def build_configured_generation_service(
    content: ContentService,
    configurations: tuple[LocalKnowledgeConfiguration, ...] = (),
) -> ConfiguredGenerationService:
    return ConfiguredGenerationService(
        content, PostgresConfigurationRepository(content.repository.dsn), configurations
    )
