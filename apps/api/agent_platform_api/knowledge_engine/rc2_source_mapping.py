"""Approved H candidate mapping and measured comparison, never engine qualification.

The caller derives and retains a declaration before dispatch under a current trusted
transform reference. A readback cannot authorize a new transform. Original File bytes
and quote offsets remain authoritative; the legacy exact comparator is untouched.
"""

import re
from dataclasses import dataclass
from hashlib import sha256
from typing import Annotated, Final, Literal

from pydantic import BaseModel, ConfigDict, Field

from agent_platform_api.content.configuration import ExactConfigurationReference
from agent_platform_api.content.domain import digest

from .domain import KnowledgeEngineError
from .rc2_codec import _id
from .rc2_readback import MAX_SOURCE_BYTES, Rc2TextReadback

MAPPING_POLICY: Final = "rc2-md-heading-paragraph-map/1"
MAX_MAPPING_BYTES: Final = 512
_HASH = re.compile(r"[0-9a-f]{64}")
_TEXT = re.compile(
    r"[A-Za-z0-9\u3400-\u4dbf\u4e00-\u9fff]"
    r"[A-Za-z0-9\u3400-\u4dbf\u4e00-\u9fff ，。、；：！？,;!?]*"
)
Offset = Annotated[int, Field(strict=True, ge=0, le=MAX_MAPPING_BYTES)]
Hash = Annotated[str, Field(strict=True, pattern=r"^[0-9a-f]{64}$")]


class MappingValue(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class MarkdownSegment(MappingValue):
    kind: Literal["copy", "omit_separator"]
    source_start: Offset
    source_end: Offset
    extracted_start: Offset
    extracted_end: Offset


class MarkdownSourceMapping(MappingValue):
    policy: Literal["rc2-md-heading-paragraph-map/1"] = MAPPING_POLICY
    source_sha256: Hash
    source_bytes: int = Field(strict=True, ge=1, le=MAX_MAPPING_BYTES)
    extracted_sha256: Hash
    extracted_bytes: int = Field(strict=True, ge=1, le=MAX_MAPPING_BYTES - 1)
    segments: tuple[MarkdownSegment, ...] = Field(min_length=3, max_length=4)
    transform: ExactConfigurationReference

    def digest(self) -> str:
        return digest(self.model_dump(mode="json"))


@dataclass(frozen=True)
class MappedMarkdownFidelity:
    """Local measurement only; deliberately distinct from ExactTextFidelity."""

    source_digest: str
    source_bytes: int
    extracted_bytes: int
    mapping_digest: str
    readback_digest: str
    comparison_digest: str
    mapping: MarkdownSourceMapping
    chunk_count: Literal[1] = 1
    kind: Literal["mapped_markdown"] = "mapped_markdown"
    policy: Literal["rc2-md-heading-paragraph-map/1"] = MAPPING_POLICY


def _blocks(source: bytes, expected_sha256: str) -> tuple[bytes, bytes, bool]:
    if (
        type(source) is not bytes
        or not 1 <= len(source) <= min(MAX_MAPPING_BYTES, MAX_SOURCE_BYTES)
        or type(expected_sha256) is not str
        or _HASH.fullmatch(expected_sha256) is None
        or sha256(source).hexdigest() != expected_sha256
    ):
        raise KnowledgeEngineError("rc2_source_mapping_unsupported")
    try:
        text = source.decode("utf-8", errors="strict")
    except UnicodeError:
        raise KnowledgeEngineError("rc2_source_mapping_unsupported") from None
    match = re.fullmatch(r"(#{1,6}) ([^\n]+)\n\n([^\n]+)(\n?)", text)
    if match is None or any(
        _TEXT.fullmatch(part) is None or part != part.strip() or "  " in part
        for part in (match[2], match[3])
    ):
        raise KnowledgeEngineError("rc2_source_mapping_unsupported")
    return (match[1] + " " + match[2]).encode("utf-8"), match[3].encode("utf-8"), bool(match[4])


def derive_markdown_mapping(
    source: bytes, expected_sha256: str, transform: ExactConfigurationReference
) -> MarkdownSourceMapping:
    """Predict only the approved one-heading/one-paragraph grammar before I/O.

    The 512-byte bound requires the separately qualified General 512-token template,
    exact cl100k byte-BPE assets, zero overlap/children/context and fixed delimiter set.
    This finite value cannot prove those facts or create a trusted transform receipt.
    """
    heading, paragraph, final_lf = _blocks(source, expected_sha256)
    if not isinstance(transform, ExactConfigurationReference):
        raise KnowledgeEngineError("rc2_source_mapping_unqualified")
    transform = ExactConfigurationReference.model_validate(transform.model_dump())
    first_end = len(heading) + 1
    body_start = first_end + 1
    body_end = body_start + len(paragraph)
    extracted = heading + b"\n" + paragraph
    segments: tuple[MarkdownSegment, ...] = (
        MarkdownSegment(
            kind="copy",
            source_start=0,
            source_end=first_end,
            extracted_start=0,
            extracted_end=first_end,
        ),
        MarkdownSegment(
            kind="omit_separator",
            source_start=first_end,
            source_end=body_start,
            extracted_start=first_end,
            extracted_end=first_end,
        ),
        MarkdownSegment(
            kind="copy",
            source_start=body_start,
            source_end=body_end,
            extracted_start=first_end,
            extracted_end=len(extracted),
        ),
    )
    if final_lf:
        segments += (
            MarkdownSegment(
                kind="omit_separator",
                source_start=body_end,
                source_end=body_end + 1,
                extracted_start=len(extracted),
                extracted_end=len(extracted),
            ),
        )
    return MarkdownSourceMapping(
        source_sha256=expected_sha256,
        source_bytes=len(source),
        extracted_sha256=sha256(extracted).hexdigest(),
        extracted_bytes=len(extracted),
        segments=segments,
        transform=transform,
    )


def mapped_extraction(source: bytes, declared: MarkdownSourceMapping) -> bytes:
    """Recompute the complete predeclared partition; return only its exact copied bytes."""
    if not isinstance(declared, MarkdownSourceMapping):
        raise KnowledgeEngineError("rc2_source_mapping_mismatch")
    try:
        declared = MarkdownSourceMapping.model_validate(declared.model_dump(warnings=False))
    except (ValueError, TypeError):
        raise KnowledgeEngineError("rc2_source_mapping_mismatch") from None
    canonical = derive_markdown_mapping(source, declared.source_sha256, declared.transform)
    if declared != canonical:
        raise KnowledgeEngineError("rc2_source_mapping_mismatch")
    return b"".join(
        source[s.source_start : s.source_end] for s in canonical.segments if s.kind == "copy"
    )


def validate_mapped_markdown(
    source: bytes, declared: MarkdownSourceMapping, readback: Rc2TextReadback
) -> MappedMarkdownFidelity:
    """Compare a predeclared mapping against one codec-validated public chunk.

    Rc2ReadbackCodec must first enforce current engine mapping, completed document,
    availability and no enrichment. G then separately verifies current qualification,
    File authority, provider completion and Human acceptance; none is inferred here.
    """
    expected = mapped_extraction(source, declared)
    if (
        not isinstance(readback, Rc2TextReadback)
        or readback.mapping.sha256 != declared.source_sha256
        or readback.observed_status != "COMPLETED"
        or len(readback.chunks) != 1
        or len(readback.chunk_ids) != 1
        or type(readback.chunks[0]) is not str
        or readback.chunks[0] != expected.decode("utf-8")
        or type(readback.response_digest) is not str
        or _HASH.fullmatch(readback.response_digest) is None
    ):
        raise KnowledgeEngineError("rc2_source_mapping_mismatch")
    _id(readback.chunk_ids[0])
    mapping_digest = declared.digest()
    return MappedMarkdownFidelity(
        declared.source_sha256,
        declared.source_bytes,
        declared.extracted_bytes,
        mapping_digest,
        readback.response_digest,
        digest(
            {
                "policy": MAPPING_POLICY,
                "mapping": mapping_digest,
                "readback": readback.response_digest,
                "engine_mapping": readback.mapping.model_dump(mode="json"),
                "chunks": readback.chunk_ids,
            }
        ),
        declared,
    )


def link_original_quote(
    source: bytes,
    declared: MarkdownSourceMapping,
    start_byte: int,
    end_byte: int,
    text: str,
) -> tuple[MarkdownSegment, ...]:
    """Keep original quote bytes and link every copied/structural subrange exactly."""
    extracted = mapped_extraction(source, declared)
    if (
        type(start_byte) is not int
        or type(end_byte) is not int
        or not 0 <= start_byte < end_byte <= len(source)
        or type(text) is not str
        or not text.strip()
    ):
        raise KnowledgeEngineError("rc2_source_mapping_quote_mismatch")
    try:
        if source[start_byte:end_byte].decode("utf-8", errors="strict") != text:
            raise ValueError
        source[:start_byte].decode("utf-8", errors="strict")
        source[:end_byte].decode("utf-8", errors="strict")
    except (ValueError, UnicodeError):
        raise KnowledgeEngineError("rc2_source_mapping_quote_mismatch") from None
    result = []
    for segment in declared.segments:
        start, end = max(start_byte, segment.source_start), min(end_byte, segment.source_end)
        if start >= end:
            continue
        output_start = segment.extracted_start
        if segment.kind == "copy":
            output_start += start - segment.source_start
            output_end = output_start + end - start
            if source[start:end] != extracted[output_start:output_end]:
                raise KnowledgeEngineError("rc2_source_mapping_quote_mismatch")
        else:
            output_end = output_start
        result.append(
            MarkdownSegment(
                kind=segment.kind,
                source_start=start,
                source_end=end,
                extracted_start=output_start,
                extracted_end=output_end,
            )
        )
    return tuple(result)
