"""Exact, authorized platform source text; no engine, embedding or model operation."""

from contextlib import AbstractContextManager
from dataclasses import dataclass
from hashlib import sha256
from typing import Protocol
from uuid import UUID

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.business.domain import ResourceReference

from .document_deletion import deleted_in
from .domain import AssetRecord, ContentError, FileRecord, SourceRecord
from .extraction import DocumentText, extract_document_cached
from .service import ContentService

MAX_ORIGINAL_CHARACTERS = 12000


@dataclass(frozen=True)
class PublishedSource:
    file_id: UUID
    name: str
    label: str
    sha256: str
    text: str
    projection: DocumentText | None = None


@dataclass(frozen=True)
class PublishedKnowledge:
    reference: ResourceReference
    name: str
    coverage: tuple[str, ...]
    sources: tuple[PublishedSource, ...]


@dataclass(frozen=True)
class PublishedSourceHead:
    file_id: UUID
    name: str
    label: str
    sha256: str
    media_type: str
    byte_length: int


@dataclass(frozen=True)
class PublishedKnowledgeHead:
    reference: ResourceReference
    name: str
    coverage: tuple[str, ...]
    sources: tuple[PublishedSourceHead, ...]


class PublishedKnowledgeReader(Protocol):
    def transaction(self) -> AbstractContextManager[None]: ...

    def check(
        self, reference: ResourceReference, *, subject: Subject, trace_id: UUID
    ) -> PublishedKnowledgeHead: ...

    def read(
        self, reference: ResourceReference, *, subject: Subject, trace_id: UUID
    ) -> PublishedKnowledge: ...


class PlatformPublishedKnowledge:
    """Every read takes the shared platform latch and the current Human's source grants."""

    def __init__(self, content: ContentService, *, documents: bool = False) -> None:
        self.content = content
        self.documents = documents

    def transaction(self) -> AbstractContextManager[None]:
        return self.content.repository.transaction()

    def _head(
        self, reference: ResourceReference, subject: Subject, trace_id: UUID
    ) -> tuple[ResourceReference, AssetRecord, tuple[str, ...], list[SourceRecord]]:
        """The asset-level checks shared by `check` and `read`; call inside `transaction()`."""
        version = reference.version
        if not version.isascii() or not version.isdecimal() or not 1 <= len(version) <= 9:
            raise ContentError("knowledge_exact_publication_required")
        revision = int(version)
        if revision < 1 or str(revision) != version:
            raise ContentError("knowledge_exact_publication_required")
        asset = self.content.asset(reference.resource_id, subject, trace_id, revision)
        # An assembled knowledge base follows its newest published content, never older than
        # the assembled revision (CR-KNOWLEDGE-SIMPLIFY-20261207); authority is checked first.
        latest = self.content.repository.latest_published_revision(reference.resource_id)
        if latest is not None and latest > revision:
            revision = latest
            reference = reference.model_copy(update={"version": str(latest)})
            asset = self.content.asset(reference.resource_id, subject, trace_id, revision)
        if (
            asset.id != reference.resource_id
            or asset.selected_revision != revision
            or asset.environment != "TEST"
            or asset.disabled
            or not asset.sources
        ):
            raise ContentError("knowledge_published_source_unavailable")
        coverage = self.content.repository.published_coverage(asset.id, revision)
        if coverage is None:
            raise ContentError("knowledge_exact_publication_required")
        gone = deleted_in(self.content, asset.id)
        live = [source for source in asset.sources if source.file_id not in gone]
        if not live:
            raise ContentError("knowledge_published_source_unavailable")
        return reference, asset, coverage, live

    def _metadata_ok(self, file: FileRecord, source: SourceRecord) -> bool:
        return (
            file.id == source.file_id
            and file.environment == "TEST"
            and not file.disabled
            and file.sha256 == source.sha256
            and (self.documents or file.media_type in ("text/plain", "text/markdown"))
        )

    def check(
        self, reference: ResourceReference, *, subject: Subject, trace_id: UUID
    ) -> PublishedKnowledgeHead:
        """`read` without the file contents: same authorization and state checks, on metadata."""
        with self.transaction():
            reference, asset, coverage, live = self._head(reference, subject, trace_id)
            heads: list[PublishedSourceHead] = []
            for source in live:
                file = self.content.file(source.file_id, subject, trace_id)
                if file.disabled:
                    raise ContentError("file_disabled")
                if not self._metadata_ok(file, source):
                    raise ContentError("knowledge_published_source_unavailable")
                heads.append(
                    PublishedSourceHead(
                        file.id, file.name, source.label, source.sha256, file.media_type,
                        file.byte_length,
                    )
                )  # fmt: skip
            return PublishedKnowledgeHead(reference, asset.name, coverage, tuple(heads))

    def read(
        self, reference: ResourceReference, *, subject: Subject, trace_id: UUID
    ) -> PublishedKnowledge:
        with self.transaction():
            reference, asset, coverage, live = self._head(reference, subject, trace_id)
            sources: list[PublishedSource] = []
            for source in live:
                file, raw = self.content.download(source.file_id, subject, trace_id)
                if (
                    not self._metadata_ok(file, source)
                    or sha256(raw).hexdigest() != source.sha256
                    or file.byte_length != len(raw)
                ):
                    raise ContentError("knowledge_published_source_unavailable")
                projection = extract_document_cached(file, raw)
                text = projection.text
                if not text.strip() or (not self.documents and len(text) > MAX_ORIGINAL_CHARACTERS):
                    raise ContentError("knowledge_original_text_unavailable")
                sources.append(
                    PublishedSource(
                        file.id, file.name, source.label, source.sha256, text, projection
                    )
                )
            return PublishedKnowledge(reference, asset.name, coverage, tuple(sources))
