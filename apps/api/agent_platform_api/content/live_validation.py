"""Actual original-byte/rc2 readback validator backed by current provider ledger facts."""

from hashlib import sha256
from typing import Literal
from uuid import UUID, uuid4

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.content_provider.g_domain import MappedSourceDeclaration
from agent_platform_api.content_provider.service import ContentProviderBroker
from agent_platform_api.events.context import event_context
from agent_platform_api.knowledge_engine.rc2_readback import (
    ExactTextFidelity,
    Rc2ReadbackCodec,
    validate_exact_text,
)
from agent_platform_api.knowledge_engine.rc2_source_mapping import (
    MappedMarkdownFidelity,
    link_original_quote,
    validate_mapped_markdown,
)
from agent_platform_api.persistence.connection import require_standalone_dispatch
from agent_platform_api.persistence.content_live_publication_repository import (
    PostgresPublicationRepository,
)

from .configuration import ConfiguredGeneration, ExactConfigurationReference
from .domain import ContentError, digest
from .live_domain import (
    CompletionMaterial,
    EngineMapping,
    LiveCompletion,
    LiveQualification,
    PublicationValidation,
)
from .live_provider import document_context
from .live_publication_domain import (
    ExactSourceFidelity,
    MappedSourceFidelity,
    SourceFidelity,
    SourceMeasurement,
    SourceQuote,
    SourceValidation,
)
from .live_service import LiveRc2Service
from .processing import ProcessingState


class LiveExactTextValidator:
    """Only an explicit composition supplies live service+actual ledger; never HTTP input.

    These measured receipts cannot authorize semantic coverage or publish via /1.
    G3 confirmation is a separate command over a report and current Business facts.
    """

    def __init__(
        self,
        live: LiveRc2Service,
        broker: ContentProviderBroker,
        repository: PostgresPublicationRepository,
    ) -> None:
        if repository.dsn != live.repository.dsn:
            raise ValueError("cross_database_validation_forbidden")
        self.live, self.broker, self.repository = live, broker, repository
        self.codec = Rc2ReadbackCodec()

    def provider_facts(
        self,
        generation: ConfiguredGeneration,
        qualification: LiveQualification,
        actor: Subject,
        trace: UUID,
        attempt: UUID,
    ) -> tuple[ExactConfigurationReference, ...]:
        target = self.live.repository.target(generation.id)
        parse = self.live.repository.operation(target, attempt, "parse_documents", None)
        if parse is None:
            raise ContentError("parse_acknowledgement_unavailable")
        context = document_context(generation, parse, actor)
        self.live.provider.require(context, generation, qualification, actor, trace, completed=True)
        values = self.broker.completed(context, subject=actor, trace_id=trace)
        if not values:
            raise ContentError("live_provider_completion_unavailable")
        return tuple(value.reference() for value in values)

    def _sources(
        self, generation: ConfiguredGeneration, actor: Subject, trace: UUID
    ) -> dict[UUID, tuple[bytes, Literal["text/plain", "text/markdown"]]]:
        result: dict[UUID, tuple[bytes, Literal["text/plain", "text/markdown"]]] = {}
        for source in generation.sources:
            file, data = self.live.content.download(source.file_id, actor, trace)
            if (
                file.environment != "TEST"
                or file.sha256 != source.sha256
                or sha256(data).hexdigest() != source.sha256
                or file.media_type not in ("text/plain", "text/markdown")
            ):
                raise ContentError("live_source_unavailable")
            result[source.id] = (
                data,
                "text/plain" if file.media_type == "text/plain" else "text/markdown",
            )
        return result

    def _declarations(
        self,
        generation: ConfiguredGeneration,
        qualification: LiveQualification,
        actor: Subject,
        trace: UUID,
        attempt: UUID,
    ) -> tuple[MappedSourceDeclaration, ...]:
        reader = getattr(self.live.evidence, "fidelity", None)
        if reader is None:
            return ()
        parse = self.live.repository.operation(
            self.live.repository.target(generation.id), attempt, "parse_documents", None
        )
        if parse is None:
            raise ContentError("parse_acknowledgement_unavailable")
        # This concrete G reader loads the original immutable pre-dispatch manifest.
        # It never derives a policy from media type or authorizes an observed response.
        values = reader(
            generation, qualification, actor, trace, document_context(generation, parse, actor)
        )
        result = tuple(MappedSourceDeclaration.model_validate(v.model_dump()) for v in values)
        sources = {source.id: source for source in generation.sources}
        if len({v.source_id for v in result}) != len(result) or any(
            v.source_id not in sources
            or v.file_id != sources[v.source_id].file_id
            or v.mapping.source_sha256 != sources[v.source_id].sha256
            for v in result
        ):
            raise ContentError("live_validation_changed")
        return result

    def current(
        self,
        generation: ConfiguredGeneration,
        qualification: LiveQualification,
        actor: Subject,
        trace: UUID,
        value: SourceValidation,
    ) -> None:
        current = self.live._authorize(
            generation.asset_id, generation.id, actor, trace, ingest=False
        )
        self.live._qualify(current, qualification.id, actor, trace)
        if (
            current != generation
            or value.source_digest != current.source_digest
            or value.configuration_digest != current.configuration_digest
            or value.mapping_digest
            != digest([m.model_dump(mode="json") for m in self.live._exact_mappings(current)])
        ):
            raise ContentError("live_validation_changed")
        # Original completion facts belong to the original processor. This is a
        # read-only current proof check, not execution under the publisher's identity.
        producer = Subject(id=value.actor_id, kind=SubjectKind.HUMAN)
        producer_qualification = self.live._qualify(
            current, value.qualification.id, producer, trace
        )
        if (
            self.provider_facts(current, producer_qualification, producer, trace, value.attempt_id)
            != value.provider_completions
        ):
            raise ContentError("live_provider_completion_changed")
        if (
            self._declarations(current, producer_qualification, producer, trace, value.attempt_id)
            != value.mapped_sources
        ):
            raise ContentError("live_validation_changed")
        sources = self._sources(current, actor, trace)
        if set(sources) != {s.source_id for s in value.measurements}:
            raise ContentError("live_validation_changed")
        for source_id, (data, media_type) in sources.items():
            measurement = next(s for s in value.measurements if s.source_id == source_id)
            quotes = tuple(q for q in value.quotes if q.source_id == source_id)
            if (
                media_type != measurement.media_type
                or b"".join(q.text.encode("utf-8") for q in quotes) != data
            ):
                raise ContentError("live_validation_changed")
            declaration = next((v for v in value.mapped_sources if v.source_id == source_id), None)
            if declaration is not None:
                for quote in quotes:
                    link_original_quote(
                        data, declaration.mapping, quote.start_byte, quote.end_byte, quote.text
                    )

    def complete(
        self,
        generation: ConfiguredGeneration,
        state: ProcessingState,
        mappings: tuple[EngineMapping, ...],
        qualification: LiveQualification,
    ) -> CompletionMaterial:
        require_standalone_dispatch()
        if state.attempt_id is None or state.fence is None:
            raise ContentError("live_validation_unavailable")
        actor = Subject(id=qualification.actor_id, kind=SubjectKind.HUMAN)
        trace = uuid4()
        with self.live.content.repository.transaction():
            current = self.live._authorize(generation.asset_id, generation.id, actor, trace)
            self.live._qualify(current, qualification.id, actor, trace)
            if (
                current != generation
                or self.live.repository.state(state.intent_id) != state
                or self.live._exact_mappings(current) != mappings
            ):
                raise ContentError("live_validation_changed")
            providers = self.provider_facts(current, qualification, actor, trace, state.attempt_id)
            sources = self._sources(current, actor, trace)
            declarations = self._declarations(
                current, qualification, actor, trace, state.attempt_id
            )
            try:
                retained = self.repository.source_validation(
                    current.id, state.attempt_id, state.fence
                )
            except ContentError as error:
                if error.code != "live_validation_unavailable":
                    raise
            else:
                self.current(current, qualification, actor, trace, retained)
                return self._proof(retained)
        measurements = []
        quotes = []
        source_fidelity: list[SourceFidelity] = []
        for mapping in mappings:
            with self.live.content.repository.transaction():
                self.live._authorize(generation.asset_id, generation.id, actor, trace)
                self.live._qualify(generation, qualification.id, actor, trace)
                self.provider_facts(generation, qualification, actor, trace, state.attempt_id)
            require_standalone_dispatch()
            readback = self.codec.decode(
                mapping, self.live.transport.send(self.codec.request(mapping), qualification)
            )
            data, media_type = sources[mapping.source_id]
            if media_type not in ("text/plain", "text/markdown"):
                raise ContentError("live_source_unavailable")
            declaration = next((v for v in declarations if v.source_id == mapping.source_id), None)
            fidelity: ExactTextFidelity | MappedMarkdownFidelity
            if declaration is None:
                fidelity = validate_exact_text(data, media_type, readback)
                source_fidelity.append(ExactSourceFidelity(source_id=mapping.source_id))
                quote_texts = readback.chunks
            else:
                if media_type != "text/markdown":
                    raise ContentError("live_validation_changed")
                mapped = validate_mapped_markdown(data, declaration.mapping, readback)
                fidelity = mapped
                source_fidelity.append(
                    MappedSourceFidelity(
                        source_id=mapping.source_id,
                        policy=mapped.policy,
                        mapping_digest=mapped.mapping_digest,
                        original_bytes=mapped.source_bytes,
                        extracted_bytes=mapped.extracted_bytes,
                    )
                )
                # Quotes keep every original byte, including accounted structural separators.
                original = data.decode("utf-8", errors="strict")
                link_original_quote(data, declaration.mapping, 0, len(data), original)
                quote_texts = (original,)
            measurements.append(
                SourceMeasurement(
                    source_id=mapping.source_id,
                    file_id=mapping.file_id,
                    sha256=mapping.sha256,
                    media_type=media_type,
                    readback_digest=fidelity.readback_digest,
                    comparison_digest=fidelity.comparison_digest,
                    chunk_count=fidelity.chunk_count,
                )
            )
            offset = 0
            for text in quote_texts:
                payload = {
                    "source_id": mapping.source_id,
                    "file_id": mapping.file_id,
                    "sha256": mapping.sha256,
                    "start_byte": offset,
                    "end_byte": offset + len(text.encode("utf-8")),
                    "text": text,
                }
                quotes.append(SourceQuote.model_validate({"id": digest(payload), **payload}))
                offset += len(text.encode("utf-8"))
        value = SourceValidation(
            id=uuid4(),
            generation_id=generation.id,
            target_id=state.intent_id,
            state_revision=state.state_revision,
            attempt_id=state.attempt_id,
            fence=state.fence,
            actor_id=actor.id,
            trace_id=trace,
            source_digest=generation.source_digest,
            configuration_digest=generation.configuration_digest,
            mapping_digest=digest([m.model_dump(mode="json") for m in mappings]),
            qualification=qualification.reference(),
            measurements=tuple(measurements),
            quotes=tuple(quotes),
            fidelity=tuple(source_fidelity),
            mapped_sources=declarations,
            provider_completions=providers,
            created_at=self.repository.clock(),
        )
        with (
            event_context(actor_id=actor.id, actor_kind=actor.kind.value, trace_id=trace),
            self.live.content.repository.transaction(),
        ):
            self.current(generation, qualification, actor, trace, value)
            if self.live.repository.state(state.intent_id) != state:
                raise ContentError("live_validation_changed")
            self.repository.save_validation(value)
        return self._proof(value)

    @staticmethod
    def _proof(value: SourceValidation) -> CompletionMaterial:
        return CompletionMaterial(
            generation_id=value.generation_id,
            attempt_id=value.attempt_id,
            fence=value.fence,
            source_digest=value.source_digest,
            configuration_digest=value.configuration_digest,
            mapping_digest=value.mapping_digest,
            qualification=value.qualification,
            source_verification=value.proof("source"),
            parser_verification=value.proof("parser"),
            embedding_verification=value.proof("embedding"),
            completion_verification=value.proof("completion"),
        )

    def completed_validation(
        self,
        generation: ConfiguredGeneration,
        completion: LiveCompletion,
        qualification: LiveQualification,
        actor: Subject,
        trace: UUID,
    ) -> SourceValidation:
        material = completion.material
        value = self.repository.source_validation(
            generation.id, material.attempt_id, material.fence
        )
        if (
            material.source_verification,
            material.parser_verification,
            material.embedding_verification,
            material.completion_verification,
        ) != (
            value.proof("source"),
            value.proof("parser"),
            value.proof("embedding"),
            value.proof("completion"),
        ):
            raise ContentError("live_completion_validation_mismatch")
        self.current(generation, qualification, actor, trace, value)
        return value

    def publication(
        self, generation: ConfiguredGeneration, completion: LiveCompletion
    ) -> PublicationValidation:
        raise ContentError("live_report_confirmation_required")
