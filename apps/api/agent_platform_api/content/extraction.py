"""Versioned read-only text projection; original binary bytes remain authoritative."""

import threading
from collections import OrderedDict
from hashlib import sha256
from io import BytesIO
from typing import Final, Literal
from uuid import UUID
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

from pydantic import ConfigDict, Field
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from agent_platform_api.business.domain import Definition

from .domain import ContentError, FileRecord
from .tabular import CSV, XLSX, csv_parts, xlsx_parts

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
MAX_TEXT_BYTES = 2 * 1024 * 1024
PROFILE: Final = "platform-document-text/1;pypdf=6.21.4"
TABLE_PROFILE: Final = "platform-table-text/1"
WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class TextLocation(Definition):
    kind: Literal["page", "paragraph", "original"]
    number: int = Field(ge=1)
    start: int = Field(ge=0)
    end: int = Field(ge=0)


class DocumentText(Definition):
    model_config = ConfigDict(str_strip_whitespace=False)

    file_id: UUID
    source_sha256: str
    profile: Literal[
        "platform-document-text/1;pypdf=6.21.4", "platform-html-text/1", "platform-table-text/1"
    ] = PROFILE
    text: str
    text_sha256: str
    byte_length: int
    locations: tuple[TextLocation, ...]
    original_bytes: bool


def _pdf(data: bytes) -> list[tuple[str, str, int]]:
    try:
        reader = PdfReader(BytesIO(data), strict=True)
        if reader.is_encrypted:
            raise ContentError("document_password_required", 422)
        if len(reader.pages) > 100:
            raise ContentError("document_page_limit", 422)
        parts: list[tuple[str, str, int]] = []
        total = 0
        for i, page in enumerate(reader.pages, 1):
            stream = page.get_contents()
            if stream is not None and len(stream.get_data()) > 16 * 1024 * 1024:
                raise ContentError("document_page_limit", 422)
            text = page.extract_text()
            total += len(text.encode("utf-8"))
            if total > MAX_TEXT_BYTES:
                raise ContentError("document_text_limit", 422)
            parts.append((text, "page", i))
        return parts
    except ContentError:
        raise
    except (
        PdfReadError, ValueError, TypeError, KeyError, IndexError, OverflowError, RecursionError
    ):
        raise ContentError("document_parse_failed", 422) from None


def _docx(data: bytes) -> list[tuple[str, str, int]]:
    try:
        with ZipFile(BytesIO(data)) as archive:
            if len(archive.infolist()) > 1000:
                raise ContentError("document_parse_failed", 422)
            entry = archive.getinfo("word/document.xml")
            if entry.file_size > 8 * 1024 * 1024:
                raise ContentError("document_text_limit", 422)
            xml = archive.read(entry)
        if b"<!DOCTYPE" in xml or b"<!ENTITY" in xml:
            raise ContentError("document_parse_failed", 422)
        root = ElementTree.fromstring(xml)
        body = root.find(WORD + "body")
        if root.tag != WORD + "document" or body is None:
            raise ContentError("document_parse_failed", 422)
        parts: list[tuple[str, str, int]] = []
        total = 0
        for i, paragraph in enumerate(body.iter(WORD + "p"), 1):
            text = "".join(
                node.text or "" if node.tag == WORD + "t"
                else "\t" if node.tag == WORD + "tab"
                else "\n" if node.tag in (WORD + "br", WORD + "cr") else ""
                for node in paragraph.iter()
            )
            total += len(text.encode("utf-8")) + 2
            if i > 10000 or total > MAX_TEXT_BYTES:
                raise ContentError("document_text_limit", 422)
            parts.append((text, "paragraph", i))
        return parts
    except ContentError:
        raise
    except (BadZipFile, KeyError, ValueError, RuntimeError, ElementTree.ParseError):
        raise ContentError("document_parse_failed", 422) from None


_CACHE_SIZE = 32
_cache: OrderedDict[tuple[UUID, str, int, str, str], DocumentText] = OrderedDict()
_cache_lock = threading.Lock()


def clear_extraction_cache() -> None:
    with _cache_lock:
        _cache.clear()


def extract_document_cached(file: FileRecord, data: bytes) -> DocumentText:
    """`extract_document` for immutable originals read again and again (published knowledge).

    A content-addressed derivation cache, not an authorization cache: the caller still downloads and
    authorizes every time, the integrity check runs on every call, and only successes are kept."""
    if len(data) != file.byte_length or sha256(data).hexdigest() != file.sha256:
        raise ContentError("document_original_changed")
    key = (file.id, file.sha256, file.byte_length, file.media_type, file.name)
    with _cache_lock:
        found = _cache.get(key)
        if found is not None:
            _cache.move_to_end(key)
            return found
    result = extract_document(file, data)
    with _cache_lock:
        _cache[key] = result
        _cache.move_to_end(key)
        while len(_cache) > _CACHE_SIZE:
            _cache.popitem(last=False)
    return result


def extract_document(file: FileRecord, data: bytes) -> DocumentText:
    if len(data) != file.byte_length or sha256(data).hexdigest() != file.sha256:
        raise ContentError("document_original_changed")
    binary = file.media_type not in ("text/plain", "text/markdown")
    tabular = file.media_type in (CSV, XLSX)
    if file.media_type == "application/pdf":
        parts = _pdf(data)
    elif file.media_type == DOCX:
        parts = _docx(data)
    elif file.media_type == XLSX:
        parts = xlsx_parts(data)
    elif file.media_type == CSV:
        parts = csv_parts(data, file.name.rsplit(".", 1)[0] or "表格")
    elif file.media_type == "text/html":
        from .html_text import html_parts

        parts = html_parts(data)
    elif not binary:
        try:
            parts = [(data.decode("utf-8", errors="strict"), "original", 1)]
        except UnicodeError:
            raise ContentError("document_parse_failed", 422) from None
    else:
        raise ContentError("document_format_unavailable", 422)
    if not any(value.strip() for value, _, _ in parts):
        raise ContentError("document_text_unavailable", 422)
    text = ""
    locations: list[TextLocation] = []
    offset = 0
    for value, kind, number in parts:
        if not value:
            continue
        separator = "\n\n" if text else ""
        text += separator + value
        start = offset + len(separator.encode("utf-8"))
        offset = start + len(value.encode("utf-8"))
        if offset > MAX_TEXT_BYTES:
            raise ContentError("document_text_limit", 422)
        locations.append(TextLocation.model_validate(
            {"kind": kind, "number": number, "start": start, "end": offset}
        ))
    raw = text.encode("utf-8")
    return DocumentText(
        file_id=file.id, source_sha256=file.sha256, text=text, text_sha256=sha256(raw).hexdigest(),
        byte_length=len(raw), locations=tuple(locations), original_bytes=not binary,
        profile="platform-html-text/1"
        if file.media_type == "text/html"
        else TABLE_PROFILE
        if tabular
        else PROFILE,
    )
