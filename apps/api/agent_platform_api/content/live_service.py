"""Rc2 live orchestration on the original journal; production composition stays unavailable."""

from collections.abc import Callable
from typing import Literal, Protocol
from uuid import UUID, uuid4

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.events.context import event_context
from agent_platform_api.knowledge_engine.rc2_codec import (
    Rc2WireCodec,
    Rc2WireRequest,
    Rc2WireResponse,
)
from agent_platform_api.persistence.connection import require_standalone_dispatch
from agent_platform_api.persistence.content_live_repository import PostgresLiveContentRepository

from .configuration import ConfiguredGeneration
from .configuration_service import ConfiguredGenerationService
from .domain import ContentError, digest
from .live_domain import (
    CompletionMaterial,
    EngineMapping,
    LiveCompletion,
    LiveOperation,
    LivePublication,
    LiveQualification,
    LiveQualificationMaterial,
    OperationKind,
    OperationResult,
    PublicationValidation,
)
from .live_provider import LiveProviderGuard, UnavailableLiveProvider, document_context
from .processing import Observation, ProcessingConflict, ProcessingState
from .service import ContentService


class LiveEvidenceSource(Protocol):
    """Trusted local proof reader: current promotion/model/credential/budget/egress and revocation.

    This port must perform authoritative local reads under the platform transaction, never
    I/O, accept caller evidence, or turn fixture receipts into real qualification.
    """

    def read(
        self, generation: ConfiguredGeneration, actor: Subject, trace: UUID
    ) -> LiveQualificationMaterial: ...


class UnavailableLiveEvidence:
    def read(
        self, generation: ConfiguredGeneration, actor: Subject, trace: UUID
    ) -> LiveQualificationMaterial:
        raise ContentError("trusted_live_qualification_unavailable")


class Rc2Transport(Protocol):
    """Deployment-owned exact endpoint/credential/egress transport; at most one send, no retry."""

    def send(
        self, request: Rc2WireRequest, qualification: LiveQualification
    ) -> Rc2WireResponse: ...


class UnavailableRc2Transport:
    def send(self, request: Rc2WireRequest, qualification: LiveQualification) -> Rc2WireResponse:
        raise ContentError("rc2_transport_unavailable")


class LiveValidationSource(Protocol):
    """Trusted format-specific verifier; engine DONE alone is insufficient."""

    def complete(
        self,
        generation: ConfiguredGeneration,
        state: ProcessingState,
        mappings: tuple[EngineMapping, ...],
        qualification: LiveQualification,
    ) -> CompletionMaterial: ...

    def publication(
        self, generation: ConfiguredGeneration, completion: LiveCompletion
    ) -> PublicationValidation: ...


class UnavailableLiveValidation:
    def complete(
        self,
        generation: ConfiguredGeneration,
        state: ProcessingState,
        mappings: tuple[EngineMapping, ...],
        qualification: LiveQualification,
    ) -> CompletionMaterial:
        raise ContentError("trusted_completion_validation_unavailable")

    def publication(
        self, generation: ConfiguredGeneration, completion: LiveCompletion
    ) -> PublicationValidation:
        raise ContentError("trusted_publication_validation_unavailable")


class LivePublicationAuthority(Protocol):
    """Independent current publish authorization. D1 catalog/HTTP wiring is separate."""

    def require(self, generation: ConfiguredGeneration, actor: Subject, trace: UUID) -> None: ...


class CurrentPublicationAuthority:
    """D1 independent current target permission; ingest/read/ownership never imply publish."""

    def __init__(self, content: ContentService) -> None:
        self.content = content

    def require(self, generation: ConfiguredGeneration, actor: Subject, trace: UUID) -> None:
        if generation.configuration.environment != "TEST":
            raise ContentError("live_knowledge_test_only")
        self.content.require(
            actor, "knowledge_asset", "publish", generation.asset_id, "TEST", trace
        )


class LiveRc2Service:
    def __init__(
        self,
        configurations: ConfiguredGenerationService,
        repository: PostgresLiveContentRepository,
        *,
        evidence: LiveEvidenceSource | None = None,
        transport: Rc2Transport | None = None,
        validation: LiveValidationSource | None = None,
        publication_authority: LivePublicationAuthority | None = None,
        provider: LiveProviderGuard | None = None,
    ) -> None:
        if configurations.content.repository.dsn != repository.dsn:
            raise ValueError("cross_database_live_processing_forbidden")
        self.configurations, self.repository = configurations, repository
        self.content = configurations.content
        self.evidence = evidence or UnavailableLiveEvidence()
        self.transport = transport or UnavailableRc2Transport()
        self.validation = validation or UnavailableLiveValidation()
        self.publication_authority = publication_authority or CurrentPublicationAuthority(
            self.content
        )
        self.provider = provider or UnavailableLiveProvider()
        self.codec = Rc2WireCodec()

    def _authorize(
        self, asset: UUID, generation: UUID, actor: Subject, trace: UUID, *, ingest: bool = True
    ) -> ConfiguredGeneration:
        record = self.configurations.read(asset, generation, actor, trace)
        current = self.content.asset(asset, actor, trace)
        if current.environment != "TEST" or current.disabled:
            raise ContentError("live_knowledge_test_only")
        if current.revision != record.source_revision:
            raise ContentError("configured_generation_stale")
        self.configurations.catalog.resolve(record.configuration.reference())
        if ingest:
            self.content.require(actor, "knowledge_asset", "ingest", asset, "TEST", trace)
        return record

    def _material(
        self, generation: ConfiguredGeneration, actor: Subject, trace: UUID
    ) -> LiveQualificationMaterial:
        try:
            value = self.evidence.read(generation, actor, trace)
            material = LiveQualificationMaterial.model_validate(value.model_dump())
        except ContentError:
            raise
        except Exception:
            raise ContentError("invalid_trusted_live_qualification") from None
        return self._validate_material(generation, material)

    def _validate_material(
        self, generation: ConfiguredGeneration, material: LiveQualificationMaterial
    ) -> LiveQualificationMaterial:
        material = LiveQualificationMaterial.model_validate(material.model_dump())
        now = self.repository.clock()
        if not material.issued_at <= now < material.expires_at:
            raise ContentError("live_qualification_expired_or_future")
        config = generation.configuration
        if (
            material.generation_id != generation.id
            or material.asset_id != generation.asset_id
            or material.source_revision != generation.source_revision
            or material.source_digest != generation.source_digest
            or material.configuration_digest != generation.configuration_digest
            or material.profile.reference() != config.engine
            or material.processing != config.processing
            or material.embedding.model != config.embedding
            # The frozen metadata configuration has no reranker reference.
            or material.reranker is not None
            or material.egress != config.egress
        ):
            raise ContentError("live_qualification_reference_mismatch")
        return material

    def issue_qualification(
        self,
        asset: UUID,
        generation: UUID,
        actor: Subject,
        trace: UUID,
        *,
        purpose: Literal["ingest", "publish"] = "ingest",
    ) -> LiveQualification:
        # No evidence payload parameter, file/env issuer or public issuance endpoint.
        with (
            event_context(actor_id=actor.id, actor_kind=actor.kind.value, trace_id=trace),
            self.content.repository.transaction(),
        ):
            if purpose not in ("ingest", "publish"):
                raise ContentError("invalid_live_qualification_purpose")
            record = self._authorize(asset, generation, actor, trace, ingest=purpose == "ingest")
            if purpose == "publish":
                self.publication_authority.require(record, actor, trace)
            material = self._material(record, actor, trace)
            receipt = LiveQualification(
                id=uuid4(),
                material=material,
                actor_id=actor.id,
                trace_id=trace,
                created_at=self.repository.clock(),
            )
            return self.repository.save_qualification(receipt)

    def _qualify(
        self, record: ConfiguredGeneration, identity: UUID, actor: Subject, trace: UUID
    ) -> LiveQualification:
        qualification = self.repository.qualification(identity)
        exact_reader = getattr(self.evidence, "read_qualified", None)
        if exact_reader is None:
            current = self._material(record, actor, trace)
        else:
            current = self._validate_material(
                record, exact_reader(record, actor, trace, qualification.material)
            )
        if qualification.actor_id != actor.id or qualification.material != current:
            raise ContentError("live_qualification_changed")
        return qualification

    def issue_document_evidence_qualification(
        self, record: ConfiguredGeneration, original: LiveQualification, actor: Subject, trace: UUID
    ) -> LiveQualification:
        reader = getattr(self.evidence, "read_document_evidence", None)
        if reader is None:
            return self._qualify(record, original.id, actor, trace)
        self._authorize(record.asset_id, record.id, actor, trace)
        retained = self.repository.qualification_for_document_evidence(original.id)
        if retained != original or original.actor_id != actor.id:
            raise ContentError("live_qualification_changed")
        material = self._validate_material(record, reader(record, actor, trace, original.material))
        existing = self.repository.existing_document_evidence_qualification(
            record.id, actor.id, material
        )
        if existing is not None:
            return existing
        return self.repository.save_qualification(
            LiveQualification(
                id=uuid4(),
                material=material,
                actor_id=actor.id,
                trace_id=trace,
                created_at=self.repository.clock(),
            )
        )

    def document_evidence_origin(
        self,
        record: ConfiguredGeneration,
        original: LiveQualification,
        current: LiveQualification,
        actor: Subject,
        trace: UUID,
    ) -> None:
        retained = self.repository.qualification_for_document_evidence(original.id)
        reader = getattr(self.evidence, "read_document_evidence", None)
        if (
            reader is None
            or retained != original
            or original.actor_id != actor.id
            or current.actor_id != actor.id
            or reader(record, actor, trace, original.material) != current.material
        ):
            raise ContentError("live_qualification_changed")
        self._qualify(record, current.id, actor, trace)

    def register(
        self, asset: UUID, generation: UUID, actor: Subject, trace: UUID, key: UUID
    ) -> ProcessingState:
        with self.content.repository.transaction():
            record = self._authorize(asset, generation, actor, trace)
            return self.repository.register_configured(record, actor.id, trace, key)

    def command(
        self,
        asset: UUID,
        generation: UUID,
        action: Literal["queue", "claim", "expire", "cancel"],
        revision: int,
        actor: Subject,
        trace: UUID,
        key: UUID,
        *,
        qualification_id: UUID | None = None,
        lease_seconds: int = 60,
    ) -> ProcessingState:
        if action not in ("queue", "claim", "expire", "cancel"):
            raise ContentError("invalid_live_processing_command")
        with self.content.repository.transaction():
            record = self._authorize(asset, generation, actor, trace)
            qualification = None
            if action in ("queue", "claim"):
                if qualification_id is None:
                    raise ContentError("live_qualification_required")
                qualification = self._qualify(record, qualification_id, actor, trace)
            result = self.repository.act(
                self.repository.target(generation),
                action,
                revision,
                actor.id,
                trace,
                key,
                lease_seconds=lease_seconds,
            )
            if qualification is not None:
                self.repository.record_live_admission(result, qualification)
            return result

    def _prepare(
        self,
        record: ConfiguredGeneration,
        state: ProcessingState,
        qualification: LiveQualification,
        kind: OperationKind,
        source_id: UUID | None,
        actor: Subject,
        trace: UUID,
        engine_handle: str,
    ) -> tuple[Rc2WireRequest, str | None]:
        if state.attempt_id is None:
            raise ProcessingConflict("live_operation_requires_attempt")
        if kind == "create_dataset":
            if source_id is not None:
                raise ContentError("invalid_operation_source")
            return self.codec.create_dataset(record.id, engine_handle), None
        created = self.repository.operation(
            state.intent_id, state.attempt_id, "create_dataset", None
        )
        creation = self.repository.operation_result(created.id) if created else None
        if (
            creation is None
            or creation.disposition != "acknowledged"
            or creation.dataset_id is None
        ):
            raise ContentError("dataset_creation_not_verified")
        dataset = creation.dataset_id
        if kind == "upload_source":
            source = next((s for s in record.sources if s.id == source_id), None)
            if source is None:
                raise ContentError("foreign_operation_source")
            file, data = self.content.download(source.file_id, actor, trace)
            if file.sha256 != source.sha256 or file.environment != "TEST":
                raise ContentError("live_source_changed")
            if file.media_type == "text/plain":
                media_type: Literal["text/plain", "text/markdown"] = "text/plain"
            elif file.media_type == "text/markdown":
                media_type = "text/markdown"
            else:
                raise ContentError("unsupported_live_source_format")
            return self.codec.upload(dataset, data, source.sha256, media_type), dataset
        if kind != "parse_documents" or source_id is not None:
            raise ContentError("invalid_live_operation")
        mappings = self._exact_mappings(record)
        if any(m.dataset_id != dataset for m in mappings):
            raise ContentError("foreign_live_dataset")
        return self.codec.parse(dataset, tuple(m.document_id for m in mappings)), dataset

    def _exact_mappings(self, record: ConfiguredGeneration) -> tuple[EngineMapping, ...]:
        mappings = self.repository.mappings(record.id)
        expected = {(s.id, s.file_id, s.sha256) for s in record.sources}
        if (
            {(m.source_id, m.file_id, m.sha256) for m in mappings} != expected
            or len(mappings) != len(expected)
            or len({m.dataset_id for m in mappings}) != 1
        ):
            raise ContentError("incomplete_live_mapping")
        return mappings

    def dispatch(
        self,
        asset: UUID,
        generation: UUID,
        qualification_id: UUID,
        kind: OperationKind,
        actor: Subject,
        trace: UUID,
        *,
        source_id: UUID | None = None,
    ) -> OperationResult | None:
        require_standalone_dispatch()
        with (
            event_context(actor_id=actor.id, actor_kind=actor.kind.value, trace_id=trace),
            self.content.repository.transaction(),
        ):
            record = self._authorize(asset, generation, actor, trace)
            qualification = self._qualify(record, qualification_id, actor, trace)
            state = self.repository.state(self.repository.target(generation))
            if (
                state.state != "dispatching"
                or state.cancel_requested
                or state.attempt_id is None
                or state.fence is None
                or state.lease_until is None
                or state.lease_until <= self.repository.clock()
            ):
                raise ProcessingConflict("live_operation_not_dispatchable")
            context = document_context(record, state, actor)
            engine_handle = self.provider.require(context, record, qualification, actor, trace)
            wire, dataset = self._prepare(
                record, state, qualification, kind, source_id, actor, trace, engine_handle
            )
            prior = self.repository.operation(state.intent_id, state.attempt_id, kind, source_id)
            if prior is not None:
                if prior.request_digest != wire.digest() or prior.actor_id != actor.id:
                    raise ContentError("live_operation_idempotency_conflict")
                # A durable intent with no result is unknown: never resend it.
                return self.repository.operation_result(prior.id)
            operation = LiveOperation(
                id=uuid4(),
                target_id=state.intent_id,
                state_revision=state.state_revision,
                generation_id=generation,
                attempt_id=state.attempt_id,
                fence=state.fence,
                qualification=qualification.reference(),
                kind=kind,
                source_id=source_id,
                request_digest=wire.digest(),
                actor_id=actor.id,
                trace_id=trace,
                created_at=self.repository.clock(),
            )
            self.repository.save_operation(operation, asset)
        try:
            require_standalone_dispatch()
            response = self.transport.send(wire, qualification)
            result = self.codec.decode_operation(operation, response, dataset)
        except Exception:
            result = OperationResult(
                operation_id=operation.id,
                disposition="unknown",
                response_digest=digest({"observation": "unverified"}),
            )
        with (
            event_context(actor_id=actor.id, actor_kind=actor.kind.value, trace_id=trace),
            self.content.repository.transaction(),
        ):
            current = self._authorize(asset, generation, actor, trace)
            self._qualify(current, qualification_id, actor, trace)
            self.provider.require(context, current, qualification, actor, trace)
            latest = self.repository.state(state.intent_id)
            if (
                latest != state
                or latest.lease_until is None
                or latest.lease_until <= self.repository.clock()
            ):
                raise ProcessingConflict("live_dispatch_observation_stale")
            self.repository.save_result(result, operation, asset)
            if result.disposition == "acknowledged" and kind == "upload_source":
                source = next(s for s in current.sources if s.id == source_id)
                assert result.dataset_id is not None and result.document_id is not None
                self.repository.save_mapping(
                    EngineMapping(
                        generation_id=generation,
                        source_id=source.id,
                        file_id=source.file_id,
                        sha256=source.sha256,
                        operation_id=operation.id,
                        dataset_id=result.dataset_id,
                        document_id=result.document_id,
                    )
                )
            if result.disposition == "unknown" or kind == "parse_documents":
                updated = self.repository.act(
                    state.intent_id,
                    "observe",
                    state.state_revision,
                    actor.id,
                    trace,
                    operation.id,
                    observation=Observation(
                        generation_id=generation,
                        attempt_id=operation.attempt_id,
                        fence=operation.fence,
                        outcome="unknown",
                    ),
                )
                self.repository.record_live_admission(updated, qualification)
            return result

    def complete(
        self,
        asset: UUID,
        generation: UUID,
        qualification_id: UUID,
        actor: Subject,
        trace: UUID,
        key: UUID,
    ) -> LiveCompletion:
        require_standalone_dispatch()
        with self.content.repository.transaction():
            record = self._authorize(asset, generation, actor, trace)
            qualification = self._qualify(record, qualification_id, actor, trace)
            state = self.repository.state(self.repository.target(generation))
            if (
                state.state not in ("pending_verification", "complete")
                or state.attempt_id is None
                or state.fence is None
            ):
                raise ProcessingConflict("not_pending_verification")
            mappings = self._exact_mappings(record)
            parse = self.repository.operation(
                state.intent_id, state.attempt_id, "parse_documents", None
            )
            result = self.repository.operation_result(parse.id) if parse else None
            if parse is None or result is None or result.disposition != "acknowledged":
                raise ContentError("parse_acknowledgement_unavailable")
            context = document_context(record, parse, actor)
            self.provider.require(context, record, qualification, actor, trace, completed=True)
            if state.state == "complete":
                return self.repository.completion(generation)
        proof = CompletionMaterial.model_validate(
            self.validation.complete(record, state, mappings, qualification).model_dump()
        )
        with (
            event_context(actor_id=actor.id, actor_kind=actor.kind.value, trace_id=trace),
            self.content.repository.transaction(),
        ):
            current = self._authorize(asset, generation, actor, trace)
            self._qualify(current, qualification_id, actor, trace)
            if (
                current != record
                or self.repository.state(state.intent_id) != state
                or self._exact_mappings(current) != mappings
                or proof.generation_id != generation
                or proof.attempt_id != state.attempt_id
                or proof.fence != state.fence
                or proof.source_digest != record.source_digest
                or proof.configuration_digest != record.configuration_digest
                or proof.mapping_digest != digest([m.model_dump(mode="json") for m in mappings])
                or proof.qualification != qualification.reference()
            ):
                raise ContentError("completion_evidence_mismatch")
            self.provider.require(context, current, qualification, actor, trace, completed=True)
            updated = self.repository.act(
                state.intent_id,
                "reconcile",
                state.state_revision,
                actor.id,
                trace,
                key,
                observation=Observation(
                    generation_id=generation,
                    attempt_id=state.attempt_id,
                    fence=state.fence,
                    outcome="complete",
                ),
            )
            completion = LiveCompletion(
                id=uuid4(),
                target_id=updated.intent_id,
                state_revision=updated.state_revision,
                material=proof,
                actor_id=actor.id,
                trace_id=trace,
                created_at=self.repository.clock(),
            )
            self.repository.record_live_admission(updated, qualification)
            self.repository.save_completion(completion, asset)
            return completion

    def publish(
        self,
        asset: UUID,
        generation: UUID,
        qualification_id: UUID,
        actor: Subject,
        trace: UUID,
        key: UUID,
        *,
        accept: Callable[[LivePublication], None] | None = None,
    ) -> LivePublication:
        require_standalone_dispatch()
        request_digest = digest(
            {"asset": asset, "generation": generation, "qualification": qualification_id}
        )
        with self.content.repository.transaction():
            record = self._authorize(asset, generation, actor, trace, ingest=False)
            self.publication_authority.require(record, actor, trace)
            qualification = self._qualify(record, qualification_id, actor, trace)
            if self.repository.legacy_publication_exists(asset, record.source_revision):
                raise ContentError("live_legacy_revision_conflict")
            old = self.repository.publication_receipt(asset, actor.id, key)
            if old is not None:
                if old.request_digest != request_digest:
                    raise ContentError("live_publication_idempotency_conflict")
                if accept is not None:
                    accept(old)
                return old
            completion = self.repository.completion(generation)
        validation = PublicationValidation.model_validate(
            self.validation.publication(record, completion).model_dump()
        )
        with (
            event_context(actor_id=actor.id, actor_kind=actor.kind.value, trace_id=trace),
            self.content.repository.transaction(),
        ):
            current = self._authorize(asset, generation, actor, trace, ingest=False)
            self.publication_authority.require(current, actor, trace)
            self._qualify(current, qualification_id, actor, trace)
            if self.repository.legacy_publication_exists(asset, current.source_revision):
                raise ContentError("live_legacy_revision_conflict")
            if current != record or self.repository.completion(generation) != completion:
                raise ContentError("live_publication_evidence_changed")
            old = self.repository.publication_receipt(asset, actor.id, key)
            if old is not None:
                if old.request_digest != request_digest:
                    raise ContentError("live_publication_idempotency_conflict")
                if accept is not None:
                    accept(old)
                return old
            publication = LivePublication(
                id=uuid4(),
                asset_id=asset,
                source_revision=record.source_revision,
                generation_id=generation,
                source_digest=record.source_digest,
                sources=record.sources,
                completion=completion.reference(),
                qualification=qualification.reference(),
                validation=validation,
                actor_id=actor.id,
                trace_id=trace,
                command_key=key,
                request_digest=request_digest,
                created_at=self.repository.clock(),
            )
            self.repository.save_publication(publication)
            if accept is not None:
                accept(publication)
            return publication
