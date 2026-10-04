from uuid import UUID

from pydantic import ValidationError

from agent_platform_api.authorization.domain import Subject, SubjectKind

from .domain import (
    MAX_SOURCES,
    EngineRequest,
    KnowledgeAuthority,
    KnowledgeCatalog,
    KnowledgeEngine,
    KnowledgeEngineError,
    KnowledgeGeneration,
    RetrievalInput,
    RetrievalObservation,
    UnavailableKnowledgeEngine,
)


class KnowledgeRetrievalBoundary:
    """Uncomposed contract orchestration; real catalog/latch/receipt wiring is still gated."""

    def __init__(
        self,
        catalog: KnowledgeCatalog,
        authority: KnowledgeAuthority,
        engine: KnowledgeEngine | None = None,
    ) -> None:
        self.catalog, self.authority = catalog, authority
        self.engine = engine if engine is not None else UnavailableKnowledgeEngine()

    def _generation(self, identity: UUID) -> KnowledgeGeneration:
        value = KnowledgeGeneration.model_validate(self.catalog.generation(identity).model_dump())
        if value.id != identity:
            raise KnowledgeEngineError("knowledge_generation_mismatch")
        return value

    def _sources(self, subject: Subject, generation: KnowledgeGeneration) -> tuple[UUID, ...]:
        selected = self.authority.sources(subject, generation)
        if (
            type(selected) is not tuple
            or len(selected) > MAX_SOURCES
            or any(not isinstance(item, UUID) for item in selected)
            or len(set(selected)) != len(selected)
            or not set(selected) <= {source.id for source in generation.sources}
        ):
            raise KnowledgeEngineError("invalid_knowledge_authority")
        # Stable platform source order, independent of policy iteration order.
        return tuple(source.id for source in generation.sources if source.id in selected)

    def retrieve(self, subject: Subject, body: RetrievalInput) -> RetrievalObservation:
        if subject.kind != SubjectKind.HUMAN:
            raise KnowledgeEngineError("knowledge_human_required")
        try:
            body = RetrievalInput.model_validate(body.model_dump())
            generation = self._generation(body.generation_id)
            selected = self._sources(subject, generation)
            if not selected:
                return RetrievalObservation(generation_id=generation.id, passages=())
            request = EngineRequest(
                generation=generation, source_ids=selected, query=body.query, limit=body.limit
            )
            result = RetrievalObservation.model_validate(self.engine.retrieve(request).model_dump())
            if result.generation_id != generation.id or len(result.passages) > body.limit:
                raise KnowledgeEngineError("knowledge_result_mismatch")
            sources = {source.id: source for source in generation.sources}
            seen: set[str] = set()
            for passage in result.passages:
                source = sources.get(passage.source_id)
                if (
                    source is None
                    or source.id not in selected
                    or passage.file_id != source.file_id
                    or passage.sha256 != source.sha256
                    or passage.reference in seen
                    or not passage.text.strip()
                ):
                    raise KnowledgeEngineError("knowledge_result_mismatch")
                seen.add(passage.reference)
            current = self._generation(body.generation_id)
            if current != generation or self._sources(subject, current) != selected:
                raise KnowledgeEngineError("knowledge_authority_changed")
            return result
        except ValidationError:
            raise KnowledgeEngineError("invalid_knowledge_contract") from None
        except KnowledgeEngineError:
            raise
        except Exception:
            raise KnowledgeEngineError("knowledge_port_unavailable") from None
