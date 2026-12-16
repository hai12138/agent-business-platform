"""Exact published normal-index retrieval; no-hit and original citations are retained results."""

import math
from collections.abc import Callable
from uuid import UUID

from pydantic import Field

from agent_platform_api.content_provider.domain import sha
from agent_platform_api.knowledge_engine.domain import KnowledgeEngineError
from agent_platform_api.knowledge_engine.rc2_codec import (
    Rc2WireRequest,
    Rc2WireResponse,
    _data,
    _id,
    _json_request,
)
from agent_platform_api.persistence.connection import require_standalone_dispatch

from .document_deletion import deleted_files
from .execution_domain import ExecutionError, ExecutionState, Hash, Value
from .execution_processor import NormalKnowledgeProcessor, ProcessingReport
from .execution_publication import NormalKnowledgePublications
from .execution_sources import SourceCitation


class KnowledgeHit(Value):
    chunk_id: str
    citation: SourceCitation


class KnowledgeRetrieval(Value):
    command_id: UUID
    publication_id: UUID
    generation_id: UUID
    query: str = Field(repr=False)
    response_sha256: Hash
    hits: tuple[KnowledgeHit, ...] = Field(max_length=20)


NORMAL_MIN_SIMILARITY = 0.3


def retrieval_request(report: ProcessingReport, query: str, limit: int) -> Rc2WireRequest:
    if not query.strip() or len(query) > 500 or type(limit) is not int or not 1 <= limit <= 20:
        raise ExecutionError("knowledge_query_invalid")
    return _json_request(
        "/api/v1/retrieval",
        {
            "question": query,
            "dataset_ids": [report.dataset_id],
            "document_ids": [source.document_id for source in report.sources],
            "page": 1,
            "page_size": limit,
            "similarity_threshold": NORMAL_MIN_SIMILARITY,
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
    )


def retrieval_hits(
    report: ProcessingReport,
    limit: int,
    response: Rc2WireResponse,
    deleted_documents: frozenset[str] = frozenset(),
) -> tuple[KnowledgeHit, ...]:
    data = _data(response)
    if (
        not isinstance(data, dict)
        or set(data) - {"chunks", "total", "doc_aggs", "labels"}
        or data.get("labels") not in (None, {})
        or not isinstance(data.get("chunks"), list)
        or len(data["chunks"]) > limit
        or type(data.get("total")) is not int
        or data["total"] < len(data["chunks"])
        or (data["total"] == 0) != (not data["chunks"])
    ):
        raise KnowledgeEngineError("invalid_rc2_retrieval_response")
    citations = {
        (source.document_id, chunk): citation
        for source in report.sources
        for chunk, citation in zip(source.chunk_ids, source.citations, strict=True)
    }
    hits = []
    seen: set[tuple[str, str]] = set()
    for chunk in data["chunks"]:
        if not isinstance(chunk, dict):
            raise KnowledgeEngineError("invalid_rc2_chunk")
        document, identity, text = (
            _id(chunk.get("document_id")),
            _id(chunk.get("id")),
            chunk.get("content"),
        )
        if document in deleted_documents:
            continue  # a deleted document never comes back, whatever the engine still returns
        citation = citations.get((document, identity))
        similarity = chunk.get("similarity")
        if (
            not isinstance(similarity, (int, float))
            or isinstance(similarity, bool)
            or not math.isfinite(similarity)
            or not 0 <= similarity <= 1
        ):
            raise KnowledgeEngineError("invalid_rc2_similarity")
        if (
            citation is None
            or chunk.get("dataset_id") != report.dataset_id
            or (document, identity) in seen
            or not isinstance(text, str)
            or len(text.encode()) > 65536
            or sha(text.encode()) != citation.engine_text_sha256
            or chunk.get("image_id") not in (None, "")
            or chunk.get("row_id") is not None
            or chunk.get("doc_type_kwd") not in (None, "", "text")
            or chunk.get("mom_id") not in (None, "")
        ):
            raise KnowledgeEngineError("knowledge_retrieved_chunk_changed")
        seen.add((document, identity))
        if similarity >= NORMAL_MIN_SIMILARITY:
            hits.append(KnowledgeHit(chunk_id=identity, citation=citation))
    return tuple(hits)


class NormalKnowledgeRetrieval:
    def __init__(
        self,
        execution: NormalKnowledgeProcessor,
        publications: NormalKnowledgePublications,
        deleted: Callable[[UUID], frozenset[UUID]] | None = None,
    ) -> None:
        if execution.repository is not publications.repository:
            raise ValueError("cross_repository_knowledge_retrieval")
        self.execution, self.publications = execution, publications
        dsn = getattr(execution.repository, "dsn", None)
        self.deleted = deleted or (
            (lambda asset: deleted_files(dsn, asset)) if dsn else (lambda asset: frozenset())
        )

    def advance(self, identity: UUID) -> ExecutionState:
        require_standalone_dispatch()
        engine, repo = self.execution, self.execution.repository
        with repo.transaction():
            command = repo.command(identity)
            if (
                command.kind != "retrieve"
                or command.query is None
                or command.publication_id is None
            ):
                raise ExecutionError("knowledge_command_kind")
            budget = repo.budget(command.budget_id)
            engine.authority.require(command, budget)
            self.publications.require(command)
            publication = self.publications.by_id(command.publication_id)
            report = ProcessingReport.model_validate(repo.state(publication.command_id).result)
            gone = self.deleted(command.asset_id)
            state = repo.state(identity)
            if state.status in ("completed", "failed"):
                return state
            if state.status == "queued":
                repo.transition(identity, state.revision, "running")

        def unknown_query() -> tuple[bytes, bytes]:
            # rc2 has no original retrieval-receipt endpoint. Never label another query response
            # as original readback or silently buy a new embedding after a lost provider response.
            raise ExecutionError("knowledge_original_query_unknown")

        # Deleted documents are out of the request and out of the answer, before any republish.
        live = report.model_copy(
            update={"sources": tuple(s for s in report.sources if s.file_id not in gone)}
        )
        dropped = frozenset(s.document_id for s in report.sources if s.file_id in gone)
        if not live.sources:
            # Nothing left to retrieve from: no knowledge, and no engine call.
            result = KnowledgeRetrieval(
                command_id=command.id,
                publication_id=publication.id,
                generation_id=command.generation_id,
                query=command.query,
                response_sha256=sha(b""),
                hits=(),
            )
            with repo.transaction():
                engine._current(command, budget)
                state = repo.state(command.id)
                return repo.transition(
                    command.id, state.revision, "completed", result=result.model_dump(mode="json")
                )
        response = engine._write(
            command,
            budget,
            "retrieve",
            retrieval_request(live, command.query, command.limit),
            lambda r: retrieval_hits(live, command.limit, r, dropped),
            unknown_query,
        )
        result = KnowledgeRetrieval(
            command_id=command.id,
            publication_id=publication.id,
            generation_id=command.generation_id,
            query=command.query,
            response_sha256=sha(response.body),
            hits=retrieval_hits(live, command.limit, response, dropped),
        )
        with repo.transaction():
            engine._current(command, budget)
            state = repo.state(command.id)
            return repo.transition(
                command.id, state.revision, "completed", result=result.model_dump(mode="json")
            )
