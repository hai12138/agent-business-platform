"""Bounded rc2 public chunk readback and exact TXT/Markdown fidelity, without admission.

A successful value proves only the measured source/extraction comparison. It never
manufactures model usage, budget, current authority, human acceptance or completion receipts.
"""

import re
import unicodedata
from dataclasses import dataclass, field
from hashlib import sha256
from typing import Literal

from agent_platform_api.content.domain import digest
from agent_platform_api.content.live_domain import EngineMapping

from .domain import KnowledgeEngineError
from .rc2_codec import Rc2WireRequest, Rc2WireResponse, _data, _id

MAX_READBACK_CHUNKS = 20
MAX_SOURCE_BYTES = 2 * 1024 * 1024
_DOCUMENT_KEYS = frozenset(
    {
        "id",
        "thumbnail",
        "dataset_id",
        "chunk_method",
        "pipeline_id",
        "parser_config",
        "source_type",
        "type",
        "created_by",
        "name",
        "location",
        "size",
        "token_count",
        "chunk_count",
        "progress",
        "progress_msg",
        "process_begin_at",
        "process_duration",
        "content_hash",
        "suffix",
        "ingestion_status",
        "status",
        "create_time",
        "create_date",
        "update_time",
        "update_date",
    }
)
_CHUNK_KEYS = frozenset(
    {
        "chunk_id",
        "_index",
        "content_with_weight",
        "available",
        "image_id",
        "positions",
        "docnm_kwd",
        "important_kwd",
        "question_kwd",
        "entities_kwd",
        "entity_kwd",
        "entity_type_kwd",
        "from_entity_kwd",
        "name_kwd",
        "raptor_kwd",
        "removed_kwd",
        "source_id",
        "tag_kwd",
        "to_entity_kwd",
        "toc_kwd",
        "doc_type_kwd",
    }
)
_ENRICHMENT_KEYS = _CHUNK_KEYS - {
    "chunk_id",
    "content_with_weight",
    "available",
    "positions",
    "docnm_kwd",
    "image_id",
    "_index",
    "doc_type_kwd",
}


@dataclass(frozen=True)
class Rc2TextReadback:
    mapping: EngineMapping
    chunks: tuple[str, ...] = field(repr=False)
    chunk_ids: tuple[str, ...] = field(repr=False)
    response_digest: str
    observed_status: Literal["COMPLETED"] = "COMPLETED"


@dataclass(frozen=True)
class ExactTextFidelity:
    """Local measured comparison; deliberately not ExactConfigurationReference/qualification."""

    source_digest: str
    readback_digest: str
    comparison_digest: str
    media_type: Literal["text/plain", "text/markdown"]
    chunk_count: int


class Rc2ReadbackCodec:
    def request(self, mapping: EngineMapping) -> Rc2WireRequest:
        mapping = EngineMapping.model_validate(mapping.model_dump())
        dataset, document = _id(mapping.dataset_id), _id(mapping.document_id)
        return Rc2WireRequest(
            "GET",
            f"/api/v1/datasets/{dataset}/documents/{document}/chunks"
            f"?page=1&page_size={MAX_READBACK_CHUNKS}",
        )

    def decode(self, mapping: EngineMapping, response: Rc2WireResponse) -> Rc2TextReadback:
        mapping = EngineMapping.model_validate(mapping.model_dump())
        data = _data(response)
        if not isinstance(data, dict) or set(data) != {"total", "chunks", "doc"}:
            raise KnowledgeEngineError("invalid_rc2_readback")
        total, chunks, document = data["total"], data["chunks"], data["doc"]
        if (
            type(total) is not int
            or not 1 <= total <= MAX_READBACK_CHUNKS
            or not isinstance(chunks, list)
            or len(chunks) != total
            or not isinstance(document, dict)
            or set(document) - _DOCUMENT_KEYS
        ):
            raise KnowledgeEngineError("incomplete_rc2_readback")
        if (
            document.get("id") != mapping.document_id
            or document.get("dataset_id") != mapping.dataset_id
            or document.get("chunk_method") != "general"
            or document.get("pipeline_id") not in (None, "")
            or document.get("ingestion_status") != "COMPLETED"
            or document.get("status") != "1"
            or type(document.get("chunk_count")) is not int
            or document["chunk_count"] != total
        ):
            raise KnowledgeEngineError("invalid_rc2_document_readback")
        identities, contents = [], []
        index_names: set[str] = set()
        for chunk in chunks:
            if (
                not isinstance(chunk, dict)
                or set(chunk) - _CHUNK_KEYS
                or chunk.get("available") is not True
                or chunk.get("image_id") not in (None, "")
                or chunk.get("doc_type_kwd") not in (None, "", [], {}, "text")
                or any(chunk.get(key) not in (None, "", [], {}) for key in _ENRICHMENT_KEYS)
            ):
                raise KnowledgeEngineError("invalid_rc2_source_chunk")
            # rc2 includes Elasticsearch routing metadata. It never selects a source or
            # supplies text; exact document/dataset identity and fidelity remain mandatory.
            if "_index" in chunk:
                index = chunk["_index"]
                if (
                    not isinstance(index, str)
                    or re.fullmatch(r"ragflow_[0-9a-f]{32}", index) is None
                ):
                    raise KnowledgeEngineError("invalid_rc2_source_chunk")
                index_names.add(index)
                if len(index_names) != 1:
                    raise KnowledgeEngineError("invalid_rc2_source_chunk")
            identity, content = _id(chunk.get("chunk_id")), chunk.get("content_with_weight")
            if (
                identity in identities
                or not isinstance(content, str)
                or not 1 <= len(content) <= 16000
                or not content.strip()
                or any(
                    unicodedata.category(c) in ("Cc", "Cs") and c not in "\t\r\n" for c in content
                )
            ):
                raise KnowledgeEngineError("invalid_rc2_source_chunk")
            identities.append(identity)
            contents.append(content)
        return Rc2TextReadback(
            mapping, tuple(contents), tuple(identities), sha256(response.body).hexdigest()
        )


def validate_exact_text(
    source: bytes, media_type: Literal["text/plain", "text/markdown"], readback: Rc2TextReadback
) -> ExactTextFidelity:
    """No whitespace normalization, Markdown stripping, guessed separators or truncation.

    Other parser transformations need their own reviewed format profile. A mismatch
    remains a blocker; this function does not rewrite original or extracted content.
    """
    if (
        type(source) is not bytes
        or not 0 < len(source) <= MAX_SOURCE_BYTES
        or media_type not in ("text/plain", "text/markdown")
        or sha256(source).hexdigest() != readback.mapping.sha256
    ):
        raise KnowledgeEngineError("invalid_rc2_fidelity_source")
    try:
        original = source.decode("utf-8", errors="strict")
    except UnicodeError:
        raise KnowledgeEngineError("invalid_rc2_fidelity_source") from None
    if (
        not 1 <= len(readback.chunks) <= MAX_READBACK_CHUNKS
        or len(readback.chunk_ids) != len(readback.chunks)
        or len(set(readback.chunk_ids)) != len(readback.chunk_ids)
        or "".join(readback.chunks) != original
    ):
        raise KnowledgeEngineError("rc2_source_fidelity_mismatch")
    return ExactTextFidelity(
        readback.mapping.sha256,
        readback.response_digest,
        digest(
            {
                "source": readback.mapping.sha256,
                "readback": readback.response_digest,
                "chunks": readback.chunk_ids,
                "media_type": media_type,
                "comparison": "exact-utf8-partition/1",
            }
        ),
        media_type,
        len(readback.chunks),
    )
