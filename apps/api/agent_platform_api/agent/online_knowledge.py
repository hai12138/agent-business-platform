"""Normal published retrieval plus retained legacy original-text answers."""

from uuid import UUID

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.content.agent_retrieval import AgentKnowledgeRetrieval
from agent_platform_api.content.execution_domain import ExecutionError
from agent_platform_api.content.execution_sources import SourceCitation
from agent_platform_api.content.published_knowledge import PublishedKnowledgeReader, PublishedSource
from agent_platform_api.request_scope import memoized

from .errors import AgentError
from .knowledge import (
    KnowledgeSearchResult,
    LocalAgentKnowledge,
    checked_query,
    fit_hits,
    is_knowledge_question,
)


def _verified(source: PublishedSource, citation: SourceCitation) -> tuple[str, str]:
    projection = source.projection
    if (
        projection is None
        or citation.file_id != source.file_id
        or citation.source_sha256 != source.sha256
        or citation.text_sha256 != projection.text_sha256
        or citation.extraction_profile != projection.profile
        or citation.original_bytes != projection.original_bytes
        or not 0 <= citation.start < citation.end <= projection.byte_length
        or citation.locations
        != tuple(
            p for p in projection.locations if p.start < citation.end and p.end > citation.start
        )
    ):
        raise AgentError("knowledge_retrieval_source_changed")
    try:
        quote = projection.text.encode("utf-8")[citation.start : citation.end].decode("utf-8")
    except UnicodeError:
        raise AgentError("knowledge_retrieval_source_changed") from None
    if quote != citation.quote:
        raise AgentError("knowledge_retrieval_source_changed")
    positions = "、".join(
        f"第 {p.number} 页"
        if p.kind == "page"
        else f"第 {p.number} 段"
        if p.kind == "paragraph"
        else "原文"
        for p in citation.locations
    )
    return quote, positions


def _citation(source: PublishedSource, citation: SourceCitation) -> str:
    quote, positions = _verified(source, citation)
    return (
        f"{quote}\n\n来源：{source.label}（{source.name}）；{positions}；"
        f"{'原文' if citation.original_bytes else '提取文字'} "
        f"UTF-8 [{citation.start}, {citation.end})；"
        f"SHA-256：{source.sha256}"
    )


class OnlineAgentKnowledge(LocalAgentKnowledge):
    def __init__(
        self,
        local: LocalAgentKnowledge,
        retrieval: AgentKnowledgeRetrieval,
        reader: PublishedKnowledgeReader | None = None,
    ) -> None:
        super().__init__(reader or local.reader)
        self.local, self.retrieval = local, retrieval

    def validate(
        self, references: tuple[ResourceReference, ...], *, subject: Subject, trace_id: UUID
    ) -> None:
        """Per-turn current check on metadata only, once per request; contents load for search."""

        def run() -> None:
            with self.reader.transaction():
                heads = self._check(references, subject, trace_id)
                legacy = tuple(
                    h.reference for h in heads if self.retrieval.publication(h.reference) is None
                )
                # A legacy publication never acquires new format/size eligibility by installation.
                self.local.validate(legacy, subject=subject, trace_id=trace_id)

        memoized(("knowledge_validate", id(self), subject.id, references), run)

    def answer(
        self,
        references: tuple[ResourceReference, ...],
        text: str,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> str | None:
        # No transaction spans worker progress or supplier/engine latency.
        with self.reader.transaction():
            assets = self._read(references, subject, trace_id)
            if not is_knowledge_question(text):
                return None
            normal = tuple((a, self.retrieval.publication(a.reference)) for a in assets)
        parts: list[str] = []
        legacy: list[ResourceReference] = []
        try:
            for asset, publication in normal:
                if publication is None:
                    legacy.append(asset.reference)
                    continue
                result = self.retrieval.query(publication, text, subject, trace_id)
                sources = {s.file_id: s for s in asset.sources}
                for hit in result.hits:
                    source = sources.get(hit.citation.file_id)
                    if source is None:
                        raise AgentError("knowledge_retrieval_source_changed")
                    part = (
                        f"《{asset.name}》修订 {asset.reference.version}：\n\n"
                        + _citation(source, hit.citation)
                        + f"\n知识：{asset.reference.resource_id}@{asset.reference.version}；"
                        f"检索回执：{result.command_id}"
                    )
                    # Never truncate a citation or silently include an unverified fragment.
                    if len(part) > 15000:
                        raise AgentError("knowledge_original_text_unavailable")
                    if sum(map(len, parts)) + len(part) <= 15000:
                        parts.append(part)
        except ExecutionError as error:
            raise AgentError(error.code) from error
        if parts:
            return "以下为已发布知识的检索原文：\n\n" + "\n\n".join(parts)
        # Only legacy references retain lexical selection; normal no-hit never becomes a local hit.
        return (
            self.local.answer(tuple(legacy), text, subject=subject, trace_id=trace_id)
            if legacy
            else None
        )

    def search(
        self,
        references: tuple[ResourceReference, ...],
        query: str,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> KnowledgeSearchResult:
        checked_query(query)
        # No transaction spans retrieval waits; each read re-checks current authority first.
        with self.reader.transaction():
            assets = self._read(references, subject, trace_id)
            normal = tuple((a, self.retrieval.publication(a.reference)) for a in assets)
        candidates: list[dict[str, str | None]] = []
        legacy: list[ResourceReference] = []
        try:
            for asset, publication in normal:
                if publication is None:
                    legacy.append(asset.reference)
                    continue
                result = self.retrieval.query(publication, query, subject, trace_id)
                sources = {s.file_id: s for s in asset.sources}
                for hit in result.hits:
                    source = sources.get(hit.citation.file_id)
                    if source is None:
                        raise AgentError("knowledge_retrieval_source_changed")
                    quote, positions = _verified(source, hit.citation)
                    candidates.append(
                        {
                            "knowledge": asset.name,
                            "version": asset.reference.version,
                            "source": source.label,
                            "location": positions or "原文",
                            "text": quote,
                            "receipt": str(result.command_id),
                        }
                    )
        except ExecutionError as error:
            raise AgentError(error.code) from error
        if legacy:
            lexical = self.local.search(tuple(legacy), query, subject=subject, trace_id=trace_id)
            candidates.extend(lexical.hits)
        return fit_hits(candidates)
