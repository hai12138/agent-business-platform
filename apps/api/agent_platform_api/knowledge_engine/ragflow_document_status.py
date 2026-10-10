"""Offline v0.27.2 public GET codec. No transport, write, retry or completion authority."""

import json
from dataclasses import dataclass, field
from typing import Literal
from urllib.parse import urlencode
from uuid import UUID

from agent_platform_api.capability.models import ContractModel

from .domain import KnowledgeEngineError
from .ragflow import RESPONSE_MAX_BYTES, RagflowDataset, _constant, _number, _object

DocumentRun = Literal["UNSTART", "RUNNING", "CANCEL", "DONE", "FAIL", "SCHEDULE"]


class DocumentStatusObservation(ContractModel):
    generation_id: UUID
    source_id: UUID
    run: DocumentRun
    provenance: Literal["engine_status_unverified"] = "engine_status_unverified"
    completion_proven: Literal[False] = False
    runtime_eligible: Literal[False] = False


@dataclass(frozen=True)
class EncodedDocumentStatus:
    path: str = field(repr=False)
    method: Literal["GET"] = "GET"


# Fixed public list SELECT, joined display names and attached metadata. The upstream
# model's content_hash is not selected. Nothing except identity/run is projected.
_DOCUMENT_FIELDS = frozenset(
    {
        "id",
        "dataset_id",
        "run",
        "name",
        "chunk_count",
        "token_count",
        "chunk_method",
        "pipeline_id",
        "pipeline_name",
        "nickname",
        "suffix",
        "meta_fields",
        "create_date",
        "create_time",
        "created_by",
        "location",
        "parser_config",
        "process_begin_at",
        "process_duration",
        "progress",
        "progress_msg",
        "size",
        "source_type",
        "status",
        "thumbnail",
        "type",
        "update_date",
        "update_time",
    }
)


class RagflowDocumentStatusCodec:
    """Only a previously known exact mapping; never search by name or infer lost uploads."""

    def __init__(self, mapping: RagflowDataset) -> None:
        self.mapping = RagflowDataset.model_validate(mapping.model_dump())

    def _document(self, source_id: UUID) -> str:
        if type(source_id) is UUID:
            for document in self.mapping.documents:
                if document.source_id == source_id:
                    return document.document_id
        raise KnowledgeEngineError("knowledge_engine_mapping_mismatch")

    def encode(self, source_id: UUID) -> EncodedDocumentStatus:
        document = self._document(source_id)
        query = urlencode({"id": document, "page": 1, "page_size": 1})
        return EncodedDocumentStatus(
            f"/api/v1/datasets/{self.mapping.dataset_id}/documents?{query}"
        )

    def decode(self, source_id: UUID, status: int, body: bytes) -> DocumentStatusObservation:
        document_id = self._document(source_id)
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
                raise ValueError("envelope")
            if type(raw.get("code")) is not int or raw["code"] != 0:
                raise ValueError("engine_failure")
            data = raw.get("data")
            if not isinstance(data, dict) or set(data) != {"docs", "total"}:
                raise ValueError("data")
            if type(data["total"]) is not int or data["total"] != 1:
                raise ValueError("cardinality")
            docs = data["docs"]
            if not isinstance(docs, list) or len(docs) != 1:
                raise ValueError("documents")
            doc = docs[0]
            if (
                not isinstance(doc, dict)
                or set(doc) - _DOCUMENT_FIELDS
                or doc.get("id") != document_id
                or doc.get("dataset_id") != self.mapping.dataset_id
                or doc.get("source_type") != "local"
                or doc.get("status") != "1"
            ):
                raise ValueError("identity")
            return DocumentStatusObservation(
                generation_id=self.mapping.generation_id,
                source_id=source_id,
                run=doc["run"],
            )
        except (ValueError, TypeError, KeyError, RecursionError, OverflowError):
            raise KnowledgeEngineError("invalid_knowledge_engine_response") from None
