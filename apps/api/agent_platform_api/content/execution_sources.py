"""Explicit whitespace-only source attribution for normal multi-document processing."""

from dataclasses import dataclass, field
from hashlib import sha256
from typing import Literal
from uuid import UUID

from pydantic import Field

from .execution_domain import Hash, Value
from .extraction import DocumentText, TextLocation


class SourceMappingError(Exception):
    pass


class SourceCitation(Value):
    file_id: UUID
    source_sha256: Hash
    text_sha256: Hash
    extraction_profile: str
    mapping_profile: Literal["whitespace-only/1"] = "whitespace-only/1"
    original_bytes: bool
    start: int = Field(strict=True, ge=0)
    end: int = Field(strict=True, gt=0)
    quote: str = Field(repr=False)
    engine_text_sha256: Hash
    locations: tuple[TextLocation, ...]


@dataclass(frozen=True)
class SourceCoverage:
    citations: tuple[SourceCitation, ...]
    complete: bool
    covered_characters: int
    total_characters: int
    normalization: str = "whitespace-only/1"


@dataclass(frozen=True)
class _Normalized:
    text: str = field(repr=False)
    starts: tuple[int, ...]
    ends: tuple[int, ...]


def _normalize(text: str) -> _Normalized:
    kept: list[str] = []
    starts: list[int] = []
    ends: list[int] = []
    offset = 0
    for char in text:
        end = offset + len(char.encode("utf-8"))
        if not char.isspace():
            kept.append(char)
            starts.append(offset)
            ends.append(end)
        offset = end
    return _Normalized("".join(kept), tuple(starts), tuple(ends))


def attribute_chunks(document: DocumentText, chunks: tuple[str, ...]) -> SourceCoverage:
    """Map source excerpts without altering punctuation/words or claiming semantic coverage.

    Duplicate passages consume distinct positions before overlap is reused. Engine order need not
    equal document order; omitted repetitions still make full-source coverage incomplete.
    Binary-document offsets address the explicitly versioned text projection, never PDF/ZIP bytes.
    """
    try:
        original = document.text.encode("utf-8")
        if (
            len(original) != document.byte_length
            or sha256(original).hexdigest() != document.text_sha256
            or not 0 < len(original) <= 2 * 1024 * 1024
            or type(chunks) is not tuple
            or not 1 <= len(chunks) <= 1000
            or any(
                type(text) is not str or not text.strip() or len(text.encode()) > 65536
                for text in chunks
            )
        ):
            raise SourceMappingError("knowledge_source_mapping_invalid")
        for position in document.locations:
            if not 0 <= position.start <= position.end <= len(original):
                raise SourceMappingError("knowledge_source_location_invalid")
        normalized = _normalize(document.text)
        if not normalized.text:
            raise SourceMappingError("knowledge_source_text_empty")
        locations_by_start = sorted(document.locations, key=lambda item: (item.start, item.end))
        location_index = 0
        for start, end in zip(normalized.starts, normalized.ends, strict=True):
            while (
                location_index < len(locations_by_start)
                and locations_by_start[location_index].end <= start
            ):
                location_index += 1
            if (
                location_index == len(locations_by_start)
                or locations_by_start[location_index].start > start
                or locations_by_start[location_index].end < end
            ):
                raise SourceMappingError("knowledge_source_location_missing")
        covered = bytearray(len(normalized.text))
        citations: list[SourceCitation] = []
        for chunk in chunks:
            matching = _normalize(chunk).text
            cursor = normalized.text.find(matching)
            best, score = -1, -1
            matches = 0
            while cursor >= 0:
                matches += 1
                if matches > 10000:
                    raise SourceMappingError("knowledge_source_mapping_ambiguous")
                end = cursor + len(matching)
                remaining = len(matching) - sum(covered[cursor:end])
                if remaining > score:
                    best, score = cursor, remaining
                if score == len(matching):
                    break
                cursor = normalized.text.find(matching, cursor + 1)
            if best < 0:
                raise SourceMappingError("knowledge_chunk_not_in_source")
            end = best + len(matching)
            covered[best:end] = b"\1" * len(matching)
            byte_start, byte_end = normalized.starts[best], normalized.ends[end - 1]
            locations = tuple(
                location
                for location in document.locations
                if location.start < byte_end and location.end > byte_start
            )
            if not locations:
                raise SourceMappingError("knowledge_source_location_missing")
            citations.append(
                SourceCitation(
                    file_id=document.file_id,
                    source_sha256=document.source_sha256,
                    text_sha256=document.text_sha256,
                    extraction_profile=document.profile,
                    original_bytes=document.original_bytes,
                    start=byte_start,
                    end=byte_end,
                    quote=original[byte_start:byte_end].decode("utf-8"),
                    engine_text_sha256=sha256(chunk.encode("utf-8")).hexdigest(),
                    locations=locations,
                )
            )
        return SourceCoverage(tuple(citations), all(covered), sum(covered), len(covered))
    except (UnicodeError, ValueError, IndexError):
        raise SourceMappingError("knowledge_source_mapping_invalid") from None
