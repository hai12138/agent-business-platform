"""Pure public-wire codec, not a network client or RAGFlow SDK consumption.

Qualification source: v0.27.2, a024bea0cd93f39e6652a42bf84dd20c55bc560b.
Never imports, starts or dispatches to an engine. Parsing/embedding admission is separate.
"""

import json
import unicodedata
from dataclasses import dataclass, field
from hashlib import sha256
from typing import Any, Literal, Self
from uuid import UUID

from pydantic import Field, ValidationError, model_validator

from agent_platform_api.capability.models import ContractModel

from .domain import (
    MAX_PASSAGE_CHARACTERS,
    MAX_SOURCES,
    EngineRequest,
    ExtractedPassage,
    KnowledgeEngineError,
    RetrievalObservation,
)

RESPONSE_MAX_BYTES = 1024 * 1024
_ID_PATTERN = r"^[A-Za-z0-9_-]{1,128}$"


class RagflowDocument(ContractModel):
    source_id: UUID
    document_id: str = Field(pattern=_ID_PATTERN)


class RagflowDataset(ContractModel):
    generation_id: UUID
    dataset_id: str = Field(pattern=_ID_PATTERN)
    documents: tuple[RagflowDocument, ...] = Field(min_length=1, max_length=MAX_SOURCES)

    @model_validator(mode="after")
    def unique_mappings(self) -> Self:
        if len({d.source_id for d in self.documents}) != len(self.documents) or len(
            {d.document_id for d in self.documents}
        ) != len(self.documents):
            raise ValueError("ambiguous_engine_mapping")
        return self


@dataclass(frozen=True)
class EncodedRetrieval:
    body: bytes = field(repr=False)
    method: Literal["POST"] = "POST"
    path: Literal["/api/v1/retrieval"] = "/api/v1/retrieval"


def _object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate_key")
        result[key] = value
    return result


def _number(raw: str) -> float:
    result = float(raw)
    if not (-float("inf") < result < float("inf")):
        raise ValueError("nonfinite_number")
    return result


def _constant(raw: str) -> None:
    raise ValueError("nonfinite_constant")


class Ragflow0272Codec:
    """Private dataset mapping and bounded request/response validation only."""

    def __init__(self, mapping: RagflowDataset) -> None:
        self.mapping = RagflowDataset.model_validate(mapping.model_dump())

    def _validate(self, request: EngineRequest) -> EngineRequest:
        try:
            request = EngineRequest.model_validate(request.model_dump())
        except ValidationError:
            raise KnowledgeEngineError("invalid_knowledge_contract") from None
        if self.mapping.generation_id != request.generation.id or {
            item.source_id for item in self.mapping.documents
        } != {source.id for source in request.generation.sources}:
            raise KnowledgeEngineError("knowledge_engine_mapping_mismatch")
        return request

    def encode(self, request: EngineRequest) -> EncodedRetrieval:
        request = self._validate(request)
        documents = {d.source_id: d.document_id for d in self.mapping.documents}
        return EncodedRetrieval(
            json.dumps(
                {
                    "question": request.query,
                    "dataset_ids": [self.mapping.dataset_id],
                    "document_ids": [documents[identity] for identity in request.source_ids],
                    "page": 1,
                    "page_size": request.limit,
                    "similarity_threshold": 0.2,
                    "vector_similarity_weight": 0.3,
                    "knn_top_k": 64,
                    "knn_num_candidates": 128,
                    "rerank_candidates_count": 64,
                    "rerank_id": "",
                    "keyword": False,
                    "highlight": False,
                    "cross_languages": [],
                    "use_kg": False,
                    "toc_enhance": False,
                    "include_knowledge_compilation": False,
                },
                ensure_ascii=False,
                allow_nan=False,
                separators=(",", ":"),
            ).encode("utf-8")
        )

    def decode(self, request: EngineRequest, status: int, body: bytes) -> RetrievalObservation:
        request = self._validate(request)
        if type(status) is not int or status != 200:
            raise KnowledgeEngineError("knowledge_engine_http_failure")
        if type(body) is not bytes or not 0 < len(body) <= RESPONSE_MAX_BYTES:
            raise KnowledgeEngineError("knowledge_engine_response_size")
        try:
            raw = json.loads(
                body.decode("utf-8", errors="strict"),
                object_pairs_hook=_object,
                parse_float=_number,
                parse_constant=_constant,
            )
            if not isinstance(raw, dict) or set(raw) - {"code", "data", "message"}:
                raise ValueError("invalid_envelope")
            if type(raw.get("code")) is not int or raw["code"] != 0:
                raise ValueError("engine_failure")
            data = raw.get("data")
            if not isinstance(data, dict) or set(data) - {"chunks", "total", "doc_aggs"}:
                raise ValueError("invalid_data")
            chunks = data.get("chunks")
            if not isinstance(chunks, list) or len(chunks) > request.limit:
                raise ValueError("invalid_chunks")
            sources = {source.id: source for source in request.generation.sources}
            documents = {
                item.document_id: sources[item.source_id]
                for item in self.mapping.documents
                if item.source_id in request.source_ids
            }
            passages = []
            seen: set[str] = set()
            for chunk in chunks:
                if not isinstance(chunk, dict) or set(chunk) - {
                    "id",
                    "dataset_id",
                    "document_id",
                    "content",
                    "content_ltks",
                    "document_keyword",
                    "highlight",
                    "image_id",
                    "important_keywords",
                    "questions",
                    "tag_kwd",
                    "positions",
                    "similarity",
                    "term_similarity",
                    "vector_similarity",
                }:
                    raise ValueError("invalid_chunk")
                document, identity, content = (
                    chunk.get("document_id"),
                    chunk.get("id"),
                    chunk.get("content"),
                )
                if (
                    chunk.get("dataset_id") != self.mapping.dataset_id
                    or not isinstance(document, str)
                    or document not in documents
                    or not isinstance(identity, str)
                    or not 1 <= len(identity) <= 128
                    or not identity.isascii()
                    or any(not (c.isalnum() or c in "-_") for c in identity)
                    or identity in seen
                    or not isinstance(content, str)
                    or not 1 <= len(content) <= MAX_PASSAGE_CHARACTERS
                    or not content.strip()
                    or any(
                        unicodedata.category(c) in ("Cc", "Cs") and c not in "\t\r\n"
                        for c in content
                    )
                ):
                    raise ValueError("invalid_chunk_identity")
                seen.add(identity)
                source = documents[document]
                reference = sha256(
                    json.dumps(
                        [str(request.generation.id), str(source.id), identity, content],
                        ensure_ascii=False,
                        separators=(",", ":"),
                    ).encode("utf-8")
                ).hexdigest()
                passages.append(
                    ExtractedPassage(
                        reference=reference,
                        source_id=source.id,
                        file_id=source.file_id,
                        sha256=source.sha256,
                        text=content,
                    )
                )
            return RetrievalObservation(
                generation_id=request.generation.id, passages=tuple(passages)
            )
        except (ValueError, TypeError, KeyError, RecursionError, OverflowError):
            raise KnowledgeEngineError("invalid_knowledge_engine_response") from None
