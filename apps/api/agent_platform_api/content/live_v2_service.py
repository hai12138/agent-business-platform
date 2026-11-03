"""Approved G browser commands over the existing processing and F accounting journals."""

from uuid import UUID, uuid4, uuid5

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.content_provider.domain import BrokerError
from agent_platform_api.content_provider.g_domain import BudgetOffer, OwnerConsent
from agent_platform_api.content_provider.g_issuer import (
    GExecutionGuard,
    GQualifiedEvidence,
    TrustedWorkloadIssuer,
)
from agent_platform_api.events.context import event_context
from agent_platform_api.knowledge_engine.domain import KnowledgeEngineError
from agent_platform_api.persistence.connection import require_standalone_dispatch
from agent_platform_api.persistence.content_live_publication_repository import (
    PostgresPublicationRepository,
)

from .configuration import ConfiguredGeneration
from .domain import ContentError, digest
from .live_commands import LiveCommandService
from .live_contracts import LiveCommandRecord, RetrieveLive
from .live_domain import LiveQualification, OperationKind
from .live_provider import document_context, query_context
from .live_publication import LivePublicationService
from .live_publication_domain import (
    PreparePublication,
    ProcessingResult,
    ProcessingSummary,
    ProcessLive,
    PublicationCommand,
    PublicationReceipt,
    PublishReport,
    RetrieveBudgeted,
    VerifyProcess,
)
from .live_validation import LiveExactTextValidator
from .processing import ProcessingConflict, ProcessingState


class LiveV2Service(LivePublicationService):
    """Explicit composition only. It installs no authority, policy, token, or schema."""

    def __init__(
        self,
        commands: LiveCommandService,
        repository: PostgresPublicationRepository,
        validation: LiveExactTextValidator,
        *,
        issuer: TrustedWorkloadIssuer,
    ) -> None:
        super().__init__(commands, repository, validation)
        if (
            issuer.repository.dsn != self.repository.dsn
            or not isinstance(self.live.evidence, GQualifiedEvidence)
            or self.live.evidence.issuer is not issuer
            or not isinstance(self.live.provider, GExecutionGuard)
            or self.live.provider.broker is not self.validation.broker
            or self.live.validation is not validation
        ):
            raise ValueError("invalid_live_g_composition")
        self.issuer = issuer

    def state(self, generation: UUID) -> ProcessingState | None:
        try:
            return self.repository.state(self.repository.target(generation))
        except ContentError as error:
            if error.code not in ("configured_processing_not_registered",):
                raise
            return None

    def process_scope(
        self, asset: UUID, generation: UUID, revision: int, actor: Subject, trace: UUID
    ) -> ConfiguredGeneration:
        record = self.live._authorize(asset, generation, actor, trace)
        if record.source_revision != revision:
            raise ContentError("configured_generation_stale")
        state = self.state(generation)
        if state is not None and (state.state != "blocked" or state.attempt != 0):
            raise ContentError("live_processing_already_started")
        return record

    @staticmethod
    def process_digest(asset: UUID, body: ProcessLive) -> str:
        return digest({"asset": asset, "body": body.model_dump(mode="json", exclude={"budget"})})

    def process_offer(
        self,
        asset: UUID,
        generation: UUID,
        revision: int,
        key: UUID,
        actor: Subject,
        trace: UUID,
    ) -> BudgetOffer:
        with self.content.repository.transaction():
            self.repository.require_no_pending(asset, actor.id)
            record = self.process_scope(asset, generation, revision, actor, trace)
            request = {
                "operation": "process",
                "generation_id": generation,
                "expected_revision": revision,
                "idempotency_key": key,
            }
            return self.issuer.offer(
                record,
                actor,
                trace,
                purpose="document_embedding",
                command_key=key,
                request_digest=digest({"asset": asset, "body": request}),
            )

    def query_offer(
        self, asset: UUID, body: RetrieveLive, actor: Subject, trace: UUID
    ) -> BudgetOffer:
        with self.content.repository.transaction():
            self.repository.require_no_pending(asset, actor.id)
            record, _ = self.commands._retrieval_scope(asset, body.generation_id, actor, trace)
            completed = self.repository.completion(record.id)
            original = self.repository.qualification(completed.material.qualification.id)
            producer = Subject(id=original.actor_id, kind=SubjectKind.HUMAN)
            self.validation.completed_validation(record, completed, original, producer, trace)
            return self.issuer.offer(
                record,
                actor,
                trace,
                purpose="query_embedding",
                command_key=body.idempotency_key,
                request_digest=digest({"asset": asset, "body": body.model_dump(mode="json")}),
                query=body.query,
            )

    def _consent_qualification(
        self, consent: OwnerConsent, record: ConfiguredGeneration, actor: Subject, trace: UUID
    ) -> LiveQualification:
        material = self.live._validate_material(
            record, self.issuer.material(consent.id, record, actor, trace)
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

    def accept_query(
        self, asset: UUID, body: RetrieveBudgeted, actor: Subject, trace: UUID
    ) -> PublicationReceipt:
        semantic = RetrieveLive.model_validate(body.model_dump(exclude={"budget"}))
        requested = digest({"asset": asset, "body": semantic.model_dump(mode="json")})
        with (
            event_context(actor_id=actor.id, actor_kind=actor.kind.value, trace_id=trace),
            self.content.repository.transaction(),
        ):
            self.commands._asset(asset, actor, trace)
            old = self.repository.command_by_key(asset, actor.id, semantic.idempotency_key)
            if old is not None:
                consent = self.issuer.repository.command_consent(actor.id, semantic.idempotency_key)
                if (
                    old.request_digest != requested
                    or consent is None
                    or consent.confirmed != body.budget
                ):
                    raise ContentError("live_command_idempotency_conflict")
                return self.receipt(asset, semantic.idempotency_key, actor, trace)
            if self.repository.publication_command_by_key(
                asset, actor.id, semantic.idempotency_key
            ):
                raise ContentError("live_command_idempotency_conflict")
            offer = self.query_offer(asset, semantic, actor, trace)
            consent = self.issuer.confirm(offer, body.budget, actor, trace)
            record, _ = self.commands._retrieval_scope(asset, semantic.generation_id, actor, trace)
            qualification = self._consent_qualification(consent, record, actor, trace)
            value = LiveCommandRecord(
                id=uuid4(),
                asset_id=asset,
                actor_id=actor.id,
                trace_id=trace,
                body=semantic,
                request_digest=requested,
                qualification_id=qualification.id,
                created_at=self.repository.clock(),
            )
            self.repository.save_command(value)
            self.issuer.admit(query_context(record, value.id, actor), consent.id, actor, trace)
            return PublicationReceipt.model_validate(
                self.commands._receipt(value).model_dump() | {"schema_version": "content-live/2"}
            )

    def accept(
        self,
        asset: UUID,
        body: PreparePublication | PublishReport | ProcessLive | VerifyProcess | RetrieveBudgeted,
        actor: Subject,
        trace: UUID,
    ) -> PublicationReceipt:
        if isinstance(body, (PreparePublication, PublishReport)):
            return super().accept(asset, body, actor, trace)
        if isinstance(body, RetrieveBudgeted):
            return self.accept_query(asset, body, actor, trace)
        if not isinstance(body, (ProcessLive, VerifyProcess)):
            raise ContentError("invalid_content_input", 422)
        with (
            event_context(actor_id=actor.id, actor_kind=actor.kind.value, trace_id=trace),
            self.content.repository.transaction(),
        ):
            self.commands._asset(asset, actor, trace)
            requested = (
                self.process_digest(asset, body)
                if isinstance(body, ProcessLive)
                else digest({"asset": asset, "body": body.model_dump(mode="json")})
            )
            old = self.repository.publication_command_by_key(asset, actor.id, body.idempotency_key)
            if old is not None:
                if old.request_digest != requested or old.body != body:
                    raise ContentError("live_command_idempotency_conflict")
                return self.receipt(asset, body.idempotency_key, actor, trace)
            if self.repository.command_by_key(asset, actor.id, body.idempotency_key):
                raise ContentError("live_command_idempotency_conflict")
            self.repository.require_no_pending(asset, actor.id)
            if isinstance(body, ProcessLive):
                offer = self.process_offer(
                    asset,
                    body.generation_id,
                    body.expected_revision,
                    body.idempotency_key,
                    actor,
                    trace,
                )
                consent = self.issuer.confirm(offer, body.budget, actor, trace)
                record = self.process_scope(
                    asset, body.generation_id, body.expected_revision, actor, trace
                )
                qualification = self._consent_qualification(consent, record, actor, trace)
            else:
                record = self.live._authorize(asset, body.generation_id, actor, trace)
                if record.source_revision != body.expected_revision:
                    raise ContentError("configured_generation_stale")
                state = self.state(record.id)
                if state is None or state.state != "pending_verification":
                    raise ContentError("live_verification_not_pending")
                original = self.repository.processing_qualification(
                    state.intent_id, state.state_revision, document_evidence=True
                )
                qualification = self.live.issue_document_evidence_qualification(
                    record, original, actor, trace
                )
            value = PublicationCommand(
                id=uuid4(),
                asset_id=asset,
                actor_id=actor.id,
                trace_id=trace,
                request_digest=requested,
                body=body,
                qualification_id=qualification.id,
                created_at=self.repository.clock(),
            )
            self.repository.save_publication_command(value)
            return self._receipt(value)

    def receipt(self, asset: UUID, key: UUID, actor: Subject, trace: UUID) -> PublicationReceipt:
        with self.content.repository.transaction():
            self.commands._asset(asset, actor, trace)
            value = self.repository.publication_command_by_key(asset, actor.id, key)
            if value is None:
                old = self.commands.receipt(asset, key, actor, trace)
                if old.operation != "retrieve":
                    raise ContentError("live_command_not_found", 404)
                return PublicationReceipt.model_validate(
                    old.model_dump() | {"schema_version": "content-live/2"}
                )
            if isinstance(value.body, (PreparePublication, PublishReport)):
                return super().receipt(asset, key, actor, trace)
            self.live._authorize(asset, value.body.generation_id, actor, trace)
            result = self.repository.effective_publication_outcome(value)
            return result or self._receipt(value).model_copy(
                update={
                    "status": "pending_verification"
                    if self.repository.publication_claimed(value.id)
                    else "accepted"
                }
            )

    def _process(self, value: PublicationCommand, actor: Subject) -> None:
        body = value.body
        assert isinstance(body, ProcessLive)
        with self.content.repository.transaction():
            record = self.process_scope(
                value.asset_id, body.generation_id, body.expected_revision, actor, value.trace_id
            )
            consent = self.issuer.repository.command_consent(actor.id, body.idempotency_key)
            if consent is None or consent.offer.request_digest != value.request_digest:
                raise ContentError("live_budget_confirmation_unavailable")
            state = self.live.register(
                value.asset_id, record.id, actor, value.trace_id, uuid5(value.id, "register")
            )
            for action in ("queue", "claim"):
                state = self.live.command(
                    value.asset_id,
                    record.id,
                    action,
                    state.state_revision,
                    actor,
                    value.trace_id,
                    uuid5(value.id, action),
                    qualification_id=value.qualification_id,
                    lease_seconds=300,
                )
            self.issuer.admit(
                document_context(record, state, actor), consent.id, actor, value.trace_id
            )
        operations: list[tuple[OperationKind, UUID | None]] = [
            ("create_dataset", None),
            *(("upload_source", s.id) for s in record.sources),
            ("parse_documents", None),
        ]
        for operation, source in operations:
            result = self.live.dispatch(
                value.asset_id,
                record.id,
                value.qualification_id,
                operation,
                actor,
                value.trace_id,
                source_id=source,
            )
            if result is None or result.disposition != "acknowledged":
                raise BrokerError("content_provider_unknown")
        with self.content.repository.transaction():
            self.live._authorize(value.asset_id, record.id, actor, value.trace_id)
            self.live._qualify(record, value.qualification_id, actor, value.trace_id)
            latest = self.state(record.id)
            if latest is None or latest.state != "pending_verification":
                raise ContentError("live_processing_state_changed")
            self.repository.save_publication_outcome(
                value,
                self._receipt(value).model_copy(
                    update={
                        "status": "completed",
                        "result": ProcessingResult(
                            processing=ProcessingSummary(
                                generation_id=record.id,
                                processing_state="pending_verification",
                                completion_id=None,
                            )
                        ),
                    }
                ),
            )

    def _verify(self, value: PublicationCommand, actor: Subject) -> None:
        completion = self.live.complete(
            value.asset_id,
            value.body.generation_id,
            value.qualification_id,
            actor,
            value.trace_id,
            value.body.idempotency_key,
        )
        with self.content.repository.transaction():
            self.live._authorize(value.asset_id, value.body.generation_id, actor, value.trace_id)
            self.repository.save_publication_outcome(
                value,
                self._receipt(value).model_copy(
                    update={
                        "status": "completed",
                        "result": ProcessingResult(
                            processing=ProcessingSummary(
                                generation_id=value.body.generation_id,
                                processing_state="complete",
                                completion_id=completion.id,
                            )
                        ),
                    }
                ),
            )

    def execute(self, identity: UUID) -> None:
        require_standalone_dispatch()
        with self.content.repository.transaction():
            try:
                value = self.repository.publication_command(identity)
            except ContentError as error:
                if error.code != "live_command_not_found":
                    raise
                value = None
        if value is None:
            self.commands.execute(identity)
            return
        if isinstance(value.body, (PreparePublication, PublishReport)):
            super().execute(identity)
            return
        with self.content.repository.transaction():
            if not self.repository.claim_publication(value):
                return
        actor = Subject(id=value.actor_id, kind=SubjectKind.HUMAN)
        with event_context(actor_id=actor.id, actor_kind=actor.kind.value, trace_id=value.trace_id):
            try:
                if isinstance(value.body, ProcessLive):
                    self._process(value, actor)
                else:
                    self._verify(value, actor)
            except Exception as error:
                status, code = "pending_verification", "live_dispatch_unknown"
                if isinstance(error, AccessDeniedError):
                    status, code = "blocked", "live_authority_changed"
                elif isinstance(error, (ContentError, ProcessingConflict)):
                    status, code = "blocked", "live_evidence_changed"
                elif isinstance(error, KnowledgeEngineError):
                    status, code = "blocked", "live_response_unverified"
                elif isinstance(error, BrokerError) and error.code != "content_provider_unknown":
                    status, code = "blocked", "live_execution_unavailable"
                with self.content.repository.transaction():
                    self.repository.save_publication_outcome(
                        value,
                        self._receipt(value).model_copy(
                            update={"status": status, "diagnostic_code": code}
                        ),
                    )
