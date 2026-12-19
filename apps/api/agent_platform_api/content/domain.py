import base64
import binascii
import json
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from typing import Literal, Self
from uuid import UUID

from pydantic import Field, model_validator

from agent_platform_api.business.domain import Definition
from agent_platform_api.environment import Environment as Environment
from agent_platform_api.knowledge_engine.domain import KnowledgeSource

MAX_SOURCES = 20
State = Literal["blocked", "queued", "dispatching", "pending_verification", "failed", "complete"]


class ContentError(Exception):
    def __init__(self, code: str, status: int = 409) -> None:
        self.code, self.status = code, status
        super().__init__(code)


@dataclass(frozen=True)
class ContentSettings:
    """Finite original-byte test profile, independent from engine format admission."""

    file_max_bytes: int = 52428800
    request_max_bytes: int = 69970604
    stored_bytes_limit: int = 1024 * 1024 * 1024

    def __post_init__(self) -> None:
        for value, maximum in (
            (self.file_max_bytes, 52428800),
            (self.request_max_bytes, 75_000_000),
            (self.stored_bytes_limit, 1073741824),
        ):
            if type(value) is not int or not 1 <= value <= maximum:
                raise ValueError("content_setting_outside_tested_envelope")
        if self.request_max_bytes < 4 * ((self.file_max_bytes + 2) // 3) + 1024:
            raise ValueError("content_request_limit_too_small")


class Command(Definition):
    idempotency_key: UUID


MEDIA_TYPE_PATTERN = re.compile(r"^[a-z0-9][a-z0-9!#$&^_.+-]*/[a-z0-9][a-z0-9!#$&^_.+-]*$")
KNOWLEDGE_MEDIA_TYPES = (
    "text/plain",
    "text/markdown",
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "text/csv",
)
OPAQUE_MEDIA_TYPE = "application/octet-stream"


class Upload(Command):
    name: str = Field(min_length=1, max_length=160)
    media_type: str = Field(max_length=127)
    environment: Environment = "TEST"
    content_base64: str = Field(repr=False)
    purpose: Literal["knowledge", "attachment"] = "knowledge"

    @model_validator(mode="after")
    def safe_name(self) -> Self:
        value = self.media_type.split(";", 1)[0].strip().lower()
        if self.purpose == "knowledge":
            if value not in KNOWLEDGE_MEDIA_TYPES:
                raise ValueError("unsupported_media_type")
        else:
            value = value if MEDIA_TYPE_PATTERN.fullmatch(value) else OPAQUE_MEDIA_TYPE
        object.__setattr__(self, "media_type", value)
        if self.name in (".", "..") or any(
            c in "/\\:" or unicodedata.category(c).startswith("C") for c in self.name
        ):
            raise ValueError("invalid_file_name")
        return self


class Source(Definition):
    file_id: UUID
    label: str = Field(min_length=1, max_length=160)


class KnowledgeModelSelection(Definition):
    """Exact tested model revision chosen for a knowledge draft. Not an engine admission."""

    id: UUID
    revision: int = Field(ge=1, strict=True)


class CreateAsset(Command):
    name: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=4000)
    environment: Environment = "TEST"
    reason: str = Field(min_length=1, max_length=2000)
    embedding_model: KnowledgeModelSelection | None = None
    reranker_model: KnowledgeModelSelection | None = None

    @model_validator(mode="after")
    def tested_model_pair(self) -> Self:
        if self.reranker_model is not None and self.embedding_model is None:
            raise ValueError("reranker_requires_embedding")
        if (
            self.embedding_model is not None
            and self.reranker_model is not None
            and self.embedding_model.id == self.reranker_model.id
        ):
            raise ValueError("distinct_knowledge_models")
        return self


class UpdateAsset(Command):
    expected_revision: int = Field(ge=1, strict=True)
    name: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=4000)
    sources: tuple[Source, ...] = Field(max_length=MAX_SOURCES)
    reason: str = Field(min_length=1, max_length=2000)

    @model_validator(mode="after")
    def distinct_sources(self) -> Self:
        if len({s.file_id for s in self.sources}) != len(self.sources):
            raise ValueError("duplicate_source")
        return self


class StartIngestion(Command):
    expected_revision: int = Field(ge=1, strict=True)


class DisableFile(Command):
    reason: str = Field(min_length=1, max_length=2000)


class DisableAsset(DisableFile):
    expected_revision: int = Field(ge=1, strict=True)


class FileRecord(Definition):
    id: UUID
    owner_id: UUID
    environment: Environment
    name: str
    media_type: str
    byte_length: int
    sha256: str
    disabled: bool
    created_at: datetime
    trace_id: UUID


class SourceRecord(KnowledgeSource):
    label: str
    position: int


class AssetRecord(Definition):
    id: UUID
    environment: Environment
    owner_id: UUID
    revision: int
    selected_revision: int
    name: str
    description: str
    sources: tuple[SourceRecord, ...]
    disabled: bool
    created_at: datetime
    actor_id: UUID
    trace_id: UUID
    reason: str
    embedding_model: KnowledgeModelSelection | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    reranker_model: KnowledgeModelSelection | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    public: bool = Field(default=False, exclude_if=lambda value: value is False)
    published: Literal[False] = False
    runtime_eligible: Literal[False] = False


class AssetPage(Definition):
    items: tuple[AssetRecord, ...]
    next_offset: int | None


class IndexGeneration(Definition):
    """Immutable captured source plan, not proof that an external index exists."""

    id: UUID
    asset_id: UUID
    revision: int
    sources: tuple[SourceRecord, ...]
    input_digest: str
    adapter_profile: Literal["ragflow0272.pending_admission.v1"] = (
        "ragflow0272.pending_admission.v1"
    )
    engine_source_commit: str
    engine_image_digest: str
    processing_configuration: Literal["unconfigured"] = "unconfigured"
    model_configuration: Literal["unconfigured"] = "unconfigured"
    created_at: datetime


class ProcessingIntent(Definition):
    id: UUID
    generation: IndexGeneration
    state: State
    state_revision: int
    attempt: int
    blockers: tuple[str, ...]
    created_at: datetime
    current_revision: int
    current: bool
    published: Literal[False] = False
    runtime_eligible: Literal[False] = False


class IntentPage(Definition):
    items: tuple[ProcessingIntent, ...]


Operation = Literal[
    "file.create",
    "file.disable",
    "knowledge_asset.create",
    "knowledge_asset.update",
    "knowledge_asset.ingest",
    "knowledge_asset.disable",
]


class CommandReceipt(Definition):
    idempotency_key: UUID
    operation: Operation
    resource_id: UUID
    target_id: UUID
    accepted_revision: int | None
    event_id: UUID
    created_at: datetime


class Capabilities(Definition):
    media_types: tuple[str, ...] = KNOWLEDGE_MEDIA_TYPES
    attachment_media_types: Literal["any"] = "any"
    file_max_bytes: int
    request_max_bytes: int
    stored_bytes_limit: int
    max_sources: int = MAX_SOURCES
    processing_available: bool = False
    retrieval_available: Literal[False] = False
    publication_available: Literal[False] = False
    blockers: tuple[str, ...] = (
        "engine_not_admitted",
        "model_not_admitted",
        "processing_configuration_missing",
    )


def digest(value: object) -> str:
    return sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()
    ).hexdigest()


def decode_file(body: Upload, settings: ContentSettings) -> bytes:
    if len(body.content_base64) > 4 * ((settings.file_max_bytes + 2) // 3):
        raise ContentError("file_too_large", 413)
    try:
        data = base64.b64decode(body.content_base64, validate=True)

    except (binascii.Error, UnicodeError, ValueError):
        raise ContentError("invalid_utf8_content", 422) from None
    if not data or len(data) > settings.file_max_bytes:
        raise ContentError("invalid_file_size", 413)
    if body.media_type == "application/pdf":
        if not data.startswith(b"%PDF-"):
            raise ContentError("document_parse_failed", 422)
        return data
    if body.media_type.endswith("wordprocessingml.document"):
        if not data.startswith(b"PK\x03\x04"):
            raise ContentError("document_parse_failed", 422)
        return data
    if body.media_type.endswith("spreadsheetml.sheet"):
        if not data.startswith(b"PK\x03\x04"):
            raise ContentError("document_parse_failed", 422)
        return data
    if body.media_type == "text/csv":
        return data
    if body.media_type not in ("text/plain", "text/markdown"):
        return data
    try:
        value = data.decode("utf-8", errors="strict")
    except UnicodeError:
        raise ContentError("invalid_utf8_content", 422) from None
    if any(unicodedata.category(c) == "Cc" and c not in "\t\n\r" for c in value):
        raise ContentError("invalid_text_control", 422)
    return data
