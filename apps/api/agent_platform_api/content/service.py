from hashlib import sha256
from uuid import UUID, uuid4

from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import (
    AuthorizationContext,
    PermissionDomain,
    ResourceFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.environment import SINGLE_ENVIRONMENT
from agent_platform_api.events.context import event_context
from agent_platform_api.persistence.content_repository import PostgresContentRepository

from .domain import (
    KNOWLEDGE_MEDIA_TYPES,
    AssetPage,
    AssetRecord,
    Capabilities,
    CommandReceipt,
    ContentError,
    ContentSettings,
    CreateAsset,
    DisableAsset,
    DisableFile,
    Environment,
    FileRecord,
    IntentPage,
    Operation,
    ProcessingIntent,
    SourceRecord,
    StartIngestion,
    UpdateAsset,
    Upload,
    decode_file,
    digest,
)

INSTALLATION = UUID(int=0)


class ContentService:
    """Platform source governance. No engine, provider, parser or credential dependency."""

    def __init__(
        self,
        repository: PostgresContentRepository,
        access: AccessApplication,
        settings: ContentSettings | None = None,
    ) -> None:
        self.repository, self.access = repository, access
        self.settings = settings or ContentSettings()

    def _admitted_model(self, selection, model_type: str, environment: Environment):
        if selection is None:
            return None
        if not self.repository.knowledge_model_admitted(
            selection.id, selection.revision, model_type, environment
        ):
            raise ContentError("knowledge_model_not_admitted")
        return selection.id, selection.revision

    @staticmethod
    def _kept_model(selection):
        if selection is None:
            return None
        return selection.id, selection.revision

    # Switched on by the visitor composition: the system visitor user reads public knowledge only.
    visitor_rule = False

    def human(self, subject: Subject) -> None:
        principal = self.access.directory.principal(subject)
        if (
            subject.kind != SubjectKind.HUMAN
            or not principal.enabled
            or not principal.facts_complete
        ):
            raise AccessDeniedError()

    def require(
        self,
        subject: Subject,
        resource: str,
        action: str,
        identity: UUID | None,
        environment: Environment,
        trace: UUID,
    ) -> None:
        self.human(subject)
        verdict = (
            self.repository.visitor_may(subject.id, resource, action, identity)
            if self.visitor_rule
            else None
        )
        if verdict is not None:
            # The tenant's system visitor user (no roles, no login) may only read public knowledge.
            if not verdict:
                raise AccessDeniedError()
            return
        snapshot = self.access.repository.policy_snapshot()
        if not snapshot.initialized:
            raise AccessDeniedError()
        decision = self.access.authorization.authorize(
            AuthorizationContext(
                self.access.directory.principal(subject),
                action,
                ResourceFacts(
                    resource, PermissionDomain.PLATFORM, identity, environment=environment
                ),
            ),
            snapshot.policies,
            policy_version=snapshot.version,
            trace_id=str(trace),
        )
        self.access.repository.append_audit(decision)
        if not decision.allowed:
            raise AccessDeniedError(decision)

    def capabilities(self, subject: Subject) -> Capabilities:
        with self.repository.transaction():
            self.human(subject)
            # CR-S6-002 A3: profile metadata requires independent installation creation
            # authority. This is an OR, not a new grant or an administrator exception.
            permitted = False
            environments: tuple[Environment, ...] = (SINGLE_ENVIRONMENT,)
            for environment in environments:
                for resource in ("file", "knowledge_asset"):
                    try:
                        self.require(subject, resource, "create", None, environment, uuid4())
                    except AccessDeniedError:
                        continue
                    permitted = True
                    break
                if permitted:
                    break
            if not permitted:
                raise AccessDeniedError()
            from agent_platform_api.knowledge_setup.api import knowledge_enabled

            return Capabilities(
                processing_available=knowledge_enabled(),
                file_max_bytes=self.settings.file_max_bytes,
                request_max_bytes=self.settings.request_max_bytes,
                stored_bytes_limit=self.settings.stored_bytes_limit,
            )

    def file(self, identity: UUID, actor: Subject, trace: UUID) -> FileRecord:
        with self.repository.transaction():
            self.human(actor)
            record = self.repository.file(identity)
            self.require(actor, "file", "read", identity, record.environment, trace)
            return record

    def download(self, identity: UUID, actor: Subject, trace: UUID) -> tuple[FileRecord, bytes]:
        with self.repository.transaction():
            record = self.file(identity, actor, trace)
            if record.disabled:
                raise ContentError("file_disabled")
            return record, self.repository.read_bytes(identity)

    def source_access(self, record: AssetRecord, actor: Subject, trace: UUID) -> None:
        for source in record.sources:
            file = self.file(source.file_id, actor, trace)
            if (
                file.disabled
                or file.environment != record.environment
                or file.sha256 != source.sha256
            ):
                raise ContentError("knowledge_source_unavailable")

    def asset(
        self, identity: UUID, actor: Subject, trace: UUID, revision: int | None = None
    ) -> AssetRecord:
        with self.repository.transaction():
            self.human(actor)
            record = self.repository.asset(identity, revision)
            self.require(actor, "knowledge_asset", "read", identity, record.environment, trace)
            self.source_access(record, actor, trace)
            return record

    def page(self, actor: Subject, trace: UUID, limit: int, offset: int) -> AssetPage:
        with self.repository.transaction():
            self.human(actor)
            ids = self.repository.ids(limit + 1, offset)
            rows = []
            for identity in ids[:limit]:
                try:
                    rows.append(self.asset(identity, actor, trace))
                except (AccessDeniedError, ContentError):
                    continue
            return AssetPage(
                items=tuple(rows), next_offset=offset + limit if len(ids) > limit else None
            )

    def upload(self, body: Upload, actor: Subject, trace: UUID) -> CommandReceipt:
        with (
            event_context(actor_id=actor.id, actor_kind=actor.kind.value, trace_id=trace),
            self.repository.transaction(),
        ):
            self.require(actor, "file", "create", None, body.environment, trace)
            data = decode_file(body, self.settings)
            request_digest = digest(body.model_dump(mode="json"))
            old = self.repository.receipt(
                actor.id, "file.create", INSTALLATION, body.idempotency_key, request_digest
            )
            if old:
                return old
            identity = uuid4()
            event = self.repository.event("file.created", identity, actor.id, trace)
            self.repository.store_file(
                identity,
                actor.id,
                body.environment,
                body.name,
                body.media_type,
                data,
                sha256(data).hexdigest(),
                trace,
                event,
                self.settings.stored_bytes_limit,
            )
            return self.repository.accept(
                actor.id,
                "file.create",
                INSTALLATION,
                body.idempotency_key,
                identity,
                identity,
                body.environment,
                request_digest,
                event,
            )

    def create(self, body: CreateAsset, actor: Subject, trace: UUID) -> CommandReceipt:
        with (
            event_context(actor_id=actor.id, actor_kind=actor.kind.value, trace_id=trace),
            self.repository.transaction(),
        ):
            self.require(actor, "knowledge_asset", "create", None, body.environment, trace)
            request_digest = digest(body.model_dump(mode="json"))
            old = self.repository.receipt(
                actor.id,
                "knowledge_asset.create",
                INSTALLATION,
                body.idempotency_key,
                request_digest,
            )
            if old:
                return old
            identity = uuid4()
            event = self.repository.event("knowledge_asset.created", identity, actor.id, trace)
            self.repository.save_asset(
                identity,
                actor.id,
                body.environment,
                1,
                body.name,
                body.description,
                body.reason,
                trace,
                event,
                (),
                embedding=self._admitted_model(body.embedding_model, "Embedding", body.environment),
                reranker=self._admitted_model(body.reranker_model, "Reranker", body.environment),
            )
            return self.repository.accept(
                actor.id,
                "knowledge_asset.create",
                INSTALLATION,
                body.idempotency_key,
                identity,
                identity,
                body.environment,
                request_digest,
                event,
                1,
            )

    def update(
        self, identity: UUID, body: UpdateAsset, actor: Subject, trace: UUID
    ) -> CommandReceipt:
        with (
            event_context(actor_id=actor.id, actor_kind=actor.kind.value, trace_id=trace),
            self.repository.transaction(),
        ):
            record = self.asset(identity, actor, trace)
            self.require(actor, "knowledge_asset", "update", identity, record.environment, trace)
            request_digest = digest(body.model_dump(mode="json"))
            old = self.repository.receipt(
                actor.id, "knowledge_asset.update", identity, body.idempotency_key, request_digest
            )
            if old:
                return old
            if record.disabled or record.revision != body.expected_revision:
                raise ContentError("content_revision_conflict")
            sources = []
            for position, source in enumerate(body.sources):
                file = self.file(source.file_id, actor, trace)
                if file.disabled or file.environment != record.environment:
                    raise ContentError("knowledge_source_unavailable")
                if file.media_type not in (*KNOWLEDGE_MEDIA_TYPES, "text/html"):
                    raise ContentError("unsupported_media_type", 422)
                sources.append(
                    SourceRecord(
                        id=uuid4(),
                        file_id=file.id,
                        sha256=file.sha256,
                        label=source.label,
                        position=position,
                    )
                )
            event = self.repository.event("knowledge_asset.revised", identity, actor.id, trace)
            self.repository.save_asset(
                identity,
                actor.id,
                record.environment,
                record.revision + 1,
                body.name,
                body.description,
                body.reason,
                trace,
                event,
                tuple(sources),
                embedding=self._kept_model(record.embedding_model),
                reranker=self._kept_model(record.reranker_model),
            )
            return self.repository.accept(
                actor.id,
                "knowledge_asset.update",
                identity,
                body.idempotency_key,
                identity,
                identity,
                record.environment,
                request_digest,
                event,
                record.revision + 1,
            )

    def capture(
        self, identity: UUID, body: StartIngestion, actor: Subject, trace: UUID
    ) -> CommandReceipt:
        with (
            event_context(actor_id=actor.id, actor_kind=actor.kind.value, trace_id=trace),
            self.repository.transaction(),
        ):
            record = self.asset(identity, actor, trace)
            self.require(actor, "knowledge_asset", "ingest", identity, record.environment, trace)
            request_digest = digest(body.model_dump(mode="json"))
            old = self.repository.receipt(
                actor.id, "knowledge_asset.ingest", identity, body.idempotency_key, request_digest
            )
            if old:
                return old
            if record.disabled or record.revision != body.expected_revision:
                raise ContentError("content_revision_conflict")
            if not record.sources:
                raise ContentError("knowledge_sources_required")
            intent = uuid4()
            event = self.repository.event("knowledge_processing.blocked", identity, actor.id, trace)
            self.repository.capture(intent, uuid4(), record, actor.id, trace, event)
            return self.repository.accept(
                actor.id,
                "knowledge_asset.ingest",
                identity,
                body.idempotency_key,
                identity,
                intent,
                record.environment,
                request_digest,
                event,
                record.revision,
            )

    def intent(
        self, asset_id: UUID, identity: UUID, actor: Subject, trace: UUID
    ) -> ProcessingIntent:
        with self.repository.transaction():
            self.asset(asset_id, actor, trace)
            record = self.repository.intent(asset_id, identity)
            self.asset(asset_id, actor, trace, record.generation.revision)
            return record

    def intents(self, identity: UUID, actor: Subject, trace: UUID) -> IntentPage:
        with self.repository.transaction():
            self.asset(identity, actor, trace)
            return IntentPage(
                items=tuple(
                    self.intent(identity, item, actor, trace)
                    for item in self.repository.intent_ids(identity)
                )
            )

    def set_public(self, identity: UUID, public: bool, actor: Subject, trace: UUID) -> AssetRecord:
        """Marks a knowledge base as usable by public (visitor) agents; needs update permission."""
        with (
            event_context(actor_id=actor.id, actor_kind=actor.kind.value, trace_id=trace),
            self.repository.transaction(),
        ):
            record = self.asset(identity, actor, trace)
            self.require(actor, "knowledge_asset", "update", identity, record.environment, trace)
            if record.disabled:
                raise ContentError("content_revision_conflict")
            self.repository.set_public(identity, public, actor.id)
            return self.asset(identity, actor, trace)

    def disable(
        self,
        kind: str,
        identity: UUID,
        body: DisableFile | DisableAsset,
        actor: Subject,
        trace: UUID,
    ) -> CommandReceipt:
        with (
            event_context(actor_id=actor.id, actor_kind=actor.kind.value, trace_id=trace),
            self.repository.transaction(),
        ):
            self.human(actor)
            record = (
                self.repository.file(identity)
                if kind == "file"
                else self.repository.asset(identity)
            )
            self.require(actor, kind, "disable", identity, record.environment, trace)
            operation: Operation = "file.disable" if kind == "file" else "knowledge_asset.disable"
            request_digest = digest(body.model_dump(mode="json"))
            old = self.repository.receipt(
                actor.id, operation, identity, body.idempotency_key, request_digest
            )
            if old:
                return old
            revision = record.revision if isinstance(record, AssetRecord) else None
            if isinstance(body, DisableAsset) and body.expected_revision != revision:
                raise ContentError("content_revision_conflict")
            event = self.repository.event(operation, identity, actor.id, trace)
            self.repository.disable(kind, identity, event)
            return self.repository.accept(
                actor.id,
                operation,
                identity,
                body.idempotency_key,
                identity,
                identity,
                record.environment,
                request_digest,
                event,
                revision,
            )

    def receipt(
        self, key: UUID, operation: Operation, scope: UUID, actor: Subject, trace: UUID
    ) -> CommandReceipt:
        with self.repository.transaction():
            self.human(actor)
            result = self.repository.receipt(actor.id, operation, scope, key)
            if result is None:
                raise ContentError("content_receipt_not_found", 404)
            kind, action = operation.split(".")
            record = (
                self.repository.file(result.resource_id)
                if kind == "file"
                else self.repository.asset(result.resource_id)
            )
            self.require(
                actor,
                kind,
                action,
                None if action == "create" else record.id,
                record.environment,
                trace,
            )
            return result
