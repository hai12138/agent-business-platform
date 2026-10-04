from typing import Literal, Protocol, Self
from uuid import UUID

from pydantic import Field, model_validator

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.capability.models import ContractModel

MAX_SOURCES = 20
MAX_HITS = 20
MAX_PASSAGE_CHARACTERS = 16000


class KnowledgeEngineError(Exception):
    """Only fixed platform codes cross the adapter boundary; never provider messages."""


class KnowledgeSource(ContractModel):
    id: UUID
    file_id: UUID
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class KnowledgeGeneration(ContractModel):
    id: UUID
    asset_id: UUID
    asset_version: int = Field(ge=1, strict=True)
    sources: tuple[KnowledgeSource, ...] = Field(min_length=1, max_length=MAX_SOURCES)

    @model_validator(mode="after")
    def unique_sources(self) -> Self:
        if len({item.id for item in self.sources}) != len(self.sources):
            raise ValueError("duplicate_source")
        if len({item.file_id for item in self.sources}) != len(self.sources):
            raise ValueError("duplicate_file")
        return self


class RetrievalInput(ContractModel):
    generation_id: UUID
    query: str = Field(min_length=1, max_length=500, repr=False)
    limit: int = Field(default=10, ge=1, le=MAX_HITS, strict=True)

    @model_validator(mode="after")
    def nonempty_query(self) -> Self:
        if not self.query.strip():
            raise ValueError("empty_query")
        return self


class EngineRequest(ContractModel):
    generation: KnowledgeGeneration
    source_ids: tuple[UUID, ...] = Field(min_length=1, max_length=MAX_SOURCES)
    query: str = Field(min_length=1, max_length=500, repr=False)
    limit: int = Field(ge=1, le=MAX_HITS, strict=True)

    @model_validator(mode="after")
    def exact_sources(self) -> Self:
        if len(set(self.source_ids)) != len(self.source_ids):
            raise ValueError("duplicate_authorized_source")
        if not set(self.source_ids) <= {source.id for source in self.generation.sources}:
            raise ValueError("foreign_authorized_source")
        if not self.query.strip():
            raise ValueError("empty_query")
        return self


class ExtractedPassage(ContractModel):
    reference: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_id: UUID
    file_id: UUID
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    text: str = Field(min_length=1, max_length=MAX_PASSAGE_CHARACTERS, repr=False)
    provenance: Literal["engine_extracted_unverified"] = "engine_extracted_unverified"


class RetrievalObservation(ContractModel):
    generation_id: UUID
    passages: tuple[ExtractedPassage, ...] = Field(max_length=MAX_HITS)
    published: Literal[False] = False
    runtime_eligible: Literal[False] = False


class KnowledgeEngine(Protocol):
    def retrieve(self, request: EngineRequest) -> RetrievalObservation: ...


class KnowledgeCatalog(Protocol):
    def generation(self, identity: UUID) -> KnowledgeGeneration:
        """Resolve exact stored identity and current availability, or reject."""
        ...


class KnowledgeAuthority(Protocol):
    def sources(self, subject: Subject, generation: KnowledgeGeneration) -> tuple[UUID, ...]:
        """Resolve current platform/contextual/File permissions, never caller assertions."""
        ...


class UnavailableKnowledgeEngine:
    def retrieve(self, request: EngineRequest) -> RetrievalObservation:
        raise KnowledgeEngineError("knowledge_engine_not_admitted")
