"""D1 current authority and explicit committed-command execution; no discovery or retries."""

from collections.abc import Callable
from contextvars import Context
from threading import Thread
from uuid import UUID, uuid4

from pydantic import TypeAdapter

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.content_provider.domain import BrokerError
from agent_platform_api.events.context import event_context
from agent_platform_api.knowledge_engine.domain import (
    EngineRequest,
    KnowledgeEngineError,
    KnowledgeGeneration,
    KnowledgeSource,
    RetrievalObservation,
)
from agent_platform_api.persistence.connection import require_standalone_dispatch
from agent_platform_api.persistence.content_live_command_repository import (
    PostgresLiveCommandRepository,
)

from .configuration import ConfiguredGeneration
from .document_deletion import deleted_in
from .domain import AssetRecord, ContentError, digest
from .live_contracts import (
    Blocker,
    Diagnostic,
    LiveCapabilities,
    LiveCommandBody,
    LiveCommandReceipt,
    LiveCommandRecord,
    PublicationResult,
    PublicationSummary,
    PublishLive,
    RetrievalResult,
    RetrieveLive,
)
from .live_domain import LivePublication, LiveQualification
from .live_provider import query_context
from .live_service import LiveRc2Service

_BODY: TypeAdapter[RetrieveLive | PublishLive] = TypeAdapter(LiveCommandBody)


class LiveCommandService:
    def __init__(self, live: LiveRc2Service, repository: PostgresLiveCommandRepository) -> None:
        if live.repository.dsn != repository.dsn:
            raise ValueError("cross_database_live_command_forbidden")
        self.live, self.repository, self.content = live, repository, live.content

    def _asset(self, asset: UUID, actor: Subject, trace: UUID) -> AssetRecord:
        self.content.human(actor)
        current = self.content.repository.asset(asset)
        self.content.require(actor, "knowledge_asset", "read", asset, current.environment, trace)
        if current.environment != "TEST" or current.disabled:
            raise ContentError("live_knowledge_test_only")
        return current

    def _retrieval_scope(
        self, asset: UUID, generation: UUID, actor: Subject, trace: UUID
    ) -> tuple[ConfiguredGeneration, tuple[UUID, ...]]:
        current = self._asset(asset, actor, trace)
        self.content.require(actor, "knowledge_asset", "retrieve", asset, "TEST", trace)
        record = self.live.configurations.repository.generation(generation)
        if record.asset_id != asset:
            raise ContentError("configured_generation_not_found", 404)
        if record.source_revision != current.revision:
            raise ContentError("configured_generation_stale")
        self.live.configurations.catalog.resolve(record.configuration.reference())
        allowed = []
        gone = deleted_in(self.content, asset)
        for source in record.sources:
            if source.file_id in gone:
                continue
            try:
                file = self.content.file(source.file_id, actor, trace)
            except (ContentError, AccessDeniedError):
                continue
            if not file.disabled and file.environment == "TEST" and file.sha256 == source.sha256:
                allowed.append(source.id)
        return record, tuple(allowed)

    def _publication_scope(
        self, asset: UUID, generation: UUID, actor: Subject, trace: UUID
    ) -> ConfiguredGeneration:
        record = self.live._authorize(asset, generation, actor, trace, ingest=False)
        self.content.require(actor, "knowledge_asset", "publish", asset, "TEST", trace)
        self.live.publication_authority.require(record, actor, trace)
        return record

    def _issue(
        self, record: ConfiguredGeneration, actor: Subject, trace: UUID
    ) -> LiveQualification:
        return self.repository.save_qualification(
            LiveQualification(
                id=uuid4(),
                material=self.live._material(record, actor, trace),
                actor_id=actor.id,
                trace_id=trace,
                created_at=self.repository.clock(),
            )
        )

    def _qualified_complete(
        self, record: ConfiguredGeneration, actor: Subject, trace: UUID
    ) -> None:
        completion = self.repository.completion(record.id)
        reader = getattr(self.live.evidence, "read_qualified", None)
        if reader is None:
            self.live._material(record, actor, trace)
        else:
            original = self.repository.qualification(completion.material.qualification.id)
            self.live._validate_material(record, reader(record, actor, trace, original.material))

    def capabilities(
        self, asset: UUID, actor: Subject, trace: UUID, *, generation_id: UUID | None = None
    ) -> LiveCapabilities:
        with self.content.repository.transaction():
            current = self._asset(asset, actor, trace)
            publication = self.repository.current_publication(asset, current.revision)
            visible_publication = None
            blockers: list[Blocker] = []
            if publication:
                try:
                    self.content.source_access(current, actor, trace)
                    visible_publication = PublicationSummary.from_record(publication)
                except (AccessDeniedError, ContentError):
                    blockers.append("live_source_unavailable")
            identities = (generation_id,) if generation_id is not None else (
                self.repository.generation_ids(asset, current.revision)
            )
            matching = []
            for identity in identities:
                candidate = self.live.configurations.repository.generation(identity)
                if (candidate.asset_id, candidate.source_revision) != (asset, current.revision):
                    raise ContentError("configured_generation_not_found", 404)
                try:
                    self.live.configurations.catalog.resolve(candidate.configuration.reference())
                except ContentError:
                    continue
                matching.append(candidate)
            if generation_id is not None and not matching:
                raise ContentError("configured_generation_not_found", 404)
            record = matching[0] if len(matching) == 1 else None
            state = None
            retrieve_allowed = publish_allowed = False
            if record is None:
                blockers.append("live_generation_selection_required")
            else:
                try:
                    state = self.repository.state(self.repository.target(record.id)).state
                except Exception:
                    blockers.append("live_completion_unavailable")
                for operation in ("retrieve", "publish"):
                    try:
                        if operation == "retrieve":
                            self._retrieval_scope(asset, record.id, actor, trace)
                            if not self.live.provider.query_supported:
                                raise ContentError("content_provider_execution_unavailable", 503)
                        else:
                            self._publication_scope(asset, record.id, actor, trace)
                            if self.repository.legacy_publication_exists(asset, current.revision):
                                blockers.append("live_legacy_revision_conflict")
                                continue
                        self._qualified_complete(record, actor, trace)
                        if operation == "retrieve":
                            retrieve_allowed = True
                        else:
                            publish_allowed = publication is None
                    except AccessDeniedError:
                        blockers.append("live_permission_denied")
                    except BrokerError:
                        blockers.append("live_qualification_unavailable")
                    except ContentError as error:
                        blockers.append(
                            "live_completion_unavailable"
                            if error.code == "live_completion_unavailable"
                            else "live_qualification_unavailable"
                        )
            return LiveCapabilities(
                asset_id=asset,
                generation_id=record.id if record else None,
                source_revision=current.revision,
                processing_state=state,
                retrieve_allowed=retrieve_allowed,
                publish_allowed=publish_allowed,
                blockers=tuple(dict.fromkeys(blockers)),
                current_publication=visible_publication,
            )

    @staticmethod
    def _receipt(value: LiveCommandRecord) -> LiveCommandReceipt:
        return LiveCommandReceipt(
            id=value.id,
            asset_id=value.asset_id,
            generation_id=value.body.generation_id,
            operation=value.body.operation,
            idempotency_key=value.body.idempotency_key,
            status="accepted",
        )

    def _current_command(self, value: LiveCommandRecord, actor: Subject, trace: UUID) -> None:
        if value.actor_id != actor.id:
            raise ContentError("live_command_not_found", 404)
        if value.body.operation == "retrieve":
            self._retrieval_scope(value.asset_id, value.body.generation_id, actor, trace)
        else:
            self._publication_scope(value.asset_id, value.body.generation_id, actor, trace)

    def receipt(self, asset: UUID, key: UUID, actor: Subject, trace: UUID) -> LiveCommandReceipt:
        with self.content.repository.transaction():
            self._asset(asset, actor, trace)
            value = self.repository.command_by_key(asset, actor.id, key)
            if value is None:
                raise ContentError("live_command_not_found", 404)
            self._current_command(value, actor, trace)
            result = self.repository.outcome(value.id)
            if result is not None:
                if isinstance(result.result, RetrievalResult):
                    record, allowed = self._retrieval_scope(
                        asset, value.body.generation_id, actor, trace
                    )
                    if value.qualification_id is not None:
                        qualification = self.live._qualify(
                            record, value.qualification_id, actor, trace
                        )
                        self.live.provider.require(
                            query_context(record, value.id, actor),
                            record,
                            qualification,
                            actor,
                            trace,
                            completed=True,
                        )
                    if not {p.source_id for p in result.result.retrieval.passages} <= set(allowed):
                        raise AccessDeniedError()
                return result
            state = "pending_verification" if self.repository.claimed(value.id) else "accepted"
            return self._receipt(value).model_copy(update={"status": state})

    def accept(
        self, asset: UUID, body: LiveCommandBody, actor: Subject, trace: UUID
    ) -> LiveCommandReceipt:
        body = _BODY.validate_python(body.model_dump())
        with (
            event_context(actor_id=actor.id, actor_kind=actor.kind.value, trace_id=trace),
            self.content.repository.transaction(),
        ):
            self._asset(asset, actor, trace)
            request_digest = digest({"asset": asset, "body": body.model_dump(mode="json")})
            old = self.repository.command_by_key(asset, actor.id, body.idempotency_key)
            if old is not None:
                if old.request_digest != request_digest:
                    raise ContentError("live_command_idempotency_conflict")
                return self.receipt(asset, body.idempotency_key, actor, trace)
            self.repository.require_no_publication_key(asset, actor.id, body.idempotency_key)
            self.repository.require_no_pending(asset, actor.id)
            qualification = None
            if isinstance(body, RetrieveLive):
                record, allowed = self._retrieval_scope(asset, body.generation_id, actor, trace)
                if allowed:
                    if not self.live.provider.query_supported:
                        raise ContentError("content_provider_execution_unavailable", 503)
                    self._qualified_complete(record, actor, trace)
                    qualification = self._issue(record, actor, trace)
            else:
                record = self._publication_scope(asset, body.generation_id, actor, trace)
                if record.source_revision != body.expected_revision:
                    raise ContentError("configured_generation_stale")
                if self.repository.legacy_publication_exists(asset, record.source_revision):
                    raise ContentError("live_legacy_revision_conflict")
                if self.repository.current_publication(asset, record.source_revision) is not None:
                    raise ContentError("live_publication_conflict")
                self._qualified_complete(record, actor, trace)
                qualification = self._issue(record, actor, trace)
            value = LiveCommandRecord(
                id=uuid4(),
                asset_id=asset,
                actor_id=actor.id,
                trace_id=trace,
                body=body,
                request_digest=request_digest,
                qualification_id=qualification.id if qualification else None,
                created_at=self.repository.clock(),
            )
            self.repository.save_command(value)
            return self._receipt(value)

    def _retrieve(self, value: LiveCommandRecord, actor: Subject) -> None:
        assert isinstance(value.body, RetrieveLive)
        body, asset, trace = value.body, value.asset_id, value.trace_id
        with self.content.repository.transaction():
            record, allowed = self._retrieval_scope(asset, body.generation_id, actor, trace)
            if not allowed:
                observation = RetrievalObservation(generation_id=record.id, passages=())
                self.repository.save_outcome(
                    value,
                    self._receipt(value).model_copy(
                        update={
                            "status": "completed",
                            "result": RetrievalResult(retrieval=observation),
                        }
                    ),
                )
                return
            if value.qualification_id is None:
                raise ContentError("live_qualification_required")
            qualification = self.live._qualify(record, value.qualification_id, actor, trace)
            completion = self.repository.completion(record.id)
            mappings = self.live._exact_mappings(record)
            request = EngineRequest(
                generation=KnowledgeGeneration(
                    id=record.id,
                    asset_id=asset,
                    asset_version=record.source_revision,
                    sources=tuple(
                        KnowledgeSource(id=s.id, file_id=s.file_id, sha256=s.sha256)
                        for s in record.sources
                    ),
                ),
                source_ids=allowed,
                query=body.query,
                limit=body.limit,
            )
            context = query_context(record, value.id, actor)
            self.live.provider.require(context, record, qualification, actor, trace)
            wire = self.live.codec.retrieve(request, mappings)
        require_standalone_dispatch()
        response = self.live.transport.send(wire, qualification)
        observation = self.live.codec.decode_retrieval(request, mappings, response)
        with self.content.repository.transaction():
            current, current_allowed = self._retrieval_scope(asset, record.id, actor, trace)
            self.live._qualify(current, value.qualification_id, actor, trace)
            if (
                current != record
                or current_allowed != allowed
                or self.live._exact_mappings(current) != mappings
                or self.repository.completion(record.id) != completion
            ):
                raise ContentError("live_retrieval_evidence_changed")
            self.live.provider.require(
                context, current, qualification, actor, trace, completed=True
            )
            self.repository.save_outcome(
                value,
                self._receipt(value).model_copy(
                    update={"status": "completed", "result": RetrievalResult(retrieval=observation)}
                ),
            )

    def execute(self, identity: UUID) -> None:
        require_standalone_dispatch()
        with self.content.repository.transaction():
            value = self.repository.command_record(identity)  # Only committed explicit identity.
            actor = Subject(id=value.actor_id, kind=SubjectKind.HUMAN)
            if not self.repository.claim(value):
                return
        with event_context(actor_id=actor.id, actor_kind=actor.kind.value, trace_id=value.trace_id):
            try:
                if isinstance(value.body, RetrieveLive):
                    self._retrieve(value, actor)
                else:
                    with self.content.repository.transaction():
                        record = self._publication_scope(
                            value.asset_id, value.body.generation_id, actor, value.trace_id
                        )
                        if self.repository.legacy_publication_exists(
                            value.asset_id, record.source_revision
                        ):
                            raise ContentError("live_legacy_revision_conflict")
                    if value.qualification_id is None:
                        raise ContentError("live_qualification_required")

                    def accept_publication(publication: LivePublication) -> None:
                        # The D1 boundary rechecks its real current action even when the
                        # lower-level validator/authority is an isolated synthetic port.
                        self._publication_scope(
                            value.asset_id, value.body.generation_id, actor, value.trace_id
                        )
                        self.repository.save_outcome(
                            value,
                            self._receipt(value).model_copy(
                                update={
                                    "status": "completed",
                                    "result": PublicationResult(
                                        publication=PublicationSummary.from_record(publication)
                                    ),
                                }
                            ),
                        )

                    self.live.publish(
                        value.asset_id,
                        value.body.generation_id,
                        value.qualification_id,
                        actor,
                        value.trace_id,
                        value.body.idempotency_key,
                        accept=accept_publication,
                    )
            except Exception as error:
                diagnostic: Diagnostic = "live_dispatch_unknown"
                status = "pending_verification"
                if isinstance(error, AccessDeniedError):
                    diagnostic, status = "live_authority_changed", "blocked"
                elif isinstance(error, ContentError):
                    diagnostic, status = "live_evidence_changed", "blocked"
                elif isinstance(error, KnowledgeEngineError):
                    diagnostic, status = "live_response_unverified", "blocked"
                with self.content.repository.transaction():
                    self.repository.save_outcome(
                        value,
                        self._receipt(value).model_copy(
                            update={"status": status, "diagnostic_code": diagnostic}
                        ),
                    )

    def launch(
        self, identity: UUID, start: Callable[[Callable[[], None]], None] | None = None
    ) -> None:
        # The explicit command may still be uncommitted under HTTP. Independent read waits
        # on the same DB security latch; rolled-back/not-found commands cannot call transport.
        def run() -> None:
            try:
                self.execute(identity)
            except Exception:
                pass  # Durable claim is retained; no scan/retry/raw diagnostic logging.

        if start is not None:
            start(lambda: Context().run(run))
        else:
            Thread(
                target=lambda: Context().run(run), name="explicit-content-live", daemon=True
            ).start()
