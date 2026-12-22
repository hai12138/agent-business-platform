"""Bounded platform-local original-text answers.

Original text of the Agent's selected exact published knowledge may enter the model only through
the session `search_knowledge` tool (user decision 2026-11-19: selecting a knowledge base in the
Agent is the consent). The single-turn `answer` path still never sends knowledge text to a model.
"""

import re
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.content.domain import ContentError
from agent_platform_api.content.published_knowledge import (
    PublishedKnowledge,
    PublishedKnowledgeHead,
    PublishedKnowledgeReader,
)
from agent_platform_api.request_scope import memoized

from .errors import AgentError

SEARCH_TEXT_LIMIT = 15000
SEARCH_QUERY_LIMIT = 500


@dataclass(frozen=True)
class KnowledgeSearchResult:
    hits: tuple[dict[str, str | None], ...]
    omitted: int


def checked_query(query: str) -> str:
    if not query.strip() or len(query) > SEARCH_QUERY_LIMIT:
        raise AgentError("knowledge_query_invalid")
    return query


def fit_hits(candidates: list[dict[str, str | None]]) -> KnowledgeSearchResult:
    """Whole citations only: a hit that does not fit the total budget is skipped and counted."""
    hits: list[dict[str, str | None]] = []
    used = omitted = 0
    for hit in candidates:
        size = len(hit["text"] or "")
        if size > SEARCH_TEXT_LIMIT or used + size > SEARCH_TEXT_LIMIT:
            omitted += 1
            continue
        hits.append(hit)
        used += size
    return KnowledgeSearchResult(tuple(hits), omitted)


class AgentKnowledge(Protocol):
    def validate(
        self, references: tuple[ResourceReference, ...], *, subject: Subject, trace_id: UUID
    ) -> None: ...

    def answer(
        self,
        references: tuple[ResourceReference, ...],
        text: str,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> str | None: ...

    def search(
        self,
        references: tuple[ResourceReference, ...],
        query: str,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> KnowledgeSearchResult: ...


class ConfiguredAgentKnowledge:
    """One port shared by admission and all runtime services during startup composition."""

    def __init__(self, delegate: AgentKnowledge) -> None:
        self.delegate = delegate

    def validate(
        self, references: tuple[ResourceReference, ...], *, subject: Subject, trace_id: UUID
    ) -> None:
        self.delegate.validate(references, subject=subject, trace_id=trace_id)

    def answer(
        self,
        references: tuple[ResourceReference, ...],
        text: str,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> str | None:
        return self.delegate.answer(references, text, subject=subject, trace_id=trace_id)

    def search(
        self,
        references: tuple[ResourceReference, ...],
        query: str,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> KnowledgeSearchResult:
        return self.delegate.search(references, query, subject=subject, trace_id=trace_id)


# Language-only retrieval cues, never Business names, workflow actions or permission rules.
_QUESTION = re.compile(
    r"[?？]|谁|如何|怎么|什么|何时|哪里|为何|为什么|方式|原文|知识|说明|解释|资料|"
    r"\b(?:who|what|when|where|why|how|explain|describe|documentation|source)\b",
    re.I,
)
# An interrogative suffix does not turn an explicit execution request into a source query.
# These are generic language cues, not Business-specific action IDs or eligibility rules.
_ACTION_WORDS = "提交|创建|新建|办理|执行|完成|取消|撤回|转交|领取|认领"
_ACTION_REQUEST = re.compile(
    rf"(?:帮我|替我|给我|为我|我要|我想|请|麻烦)\s*(?:帮我|替我)?\s*(?:{_ACTION_WORDS})"
    rf"|^\s*(?:{_ACTION_WORDS})"
    r"|\b(?:(?:could|can|would) you (?:please )?|please |I want to |I would like to )"
    r"(?:submit|create|start|complete|cancel|withdraw|transfer|claim|execute)\b",
    re.I,
)
_STOP = frozenset(
    (
        "如何",
        "怎么",
        "什么",
        "请问",
        "告诉",
        "我请",
        "一下",
        "原文",
        "知识",
        "方式",
        "说明",
        "解释",
        "资料",
        "可以",
        "是否",
        "the",
        "and",
        "what",
        "when",
        "where",
        "why",
        "how",
        "who",
        "please",
        "explain",
        "describe",
        "source",
    )
)


def _terms(text: str) -> set[str]:
    terms = set(re.findall(r"[a-z0-9_]{3,}", text.casefold()))
    for run in re.findall(r"[\u3400-\u9fff]+", text):
        terms.update(run[index : index + 2] for index in range(len(run) - 1))
    return terms - _STOP


def is_knowledge_question(text: str) -> bool:
    return not _ACTION_REQUEST.search(text) and bool(_QUESTION.search(text))


class LocalAgentKnowledge:
    """Lexical source selection, never semantic answer generation or a RAG admission claim."""

    def __init__(self, reader: PublishedKnowledgeReader) -> None:
        self.reader = reader

    def _read(
        self, references: tuple[ResourceReference, ...], subject: Subject, trace_id: UUID
    ) -> tuple[PublishedKnowledge, ...]:
        if len(references) > 100 or len(set(references)) != len(references):
            raise AgentError("agent_knowledge_policy_unresolved")
        try:
            result = tuple(
                self.reader.read(reference, subject=subject, trace_id=trace_id)
                for reference in references
            )
        except ContentError as error:
            raise AgentError(error.code) from error
        # same knowledge base; its newest published revision, never older than the assembled one
        # (CR-KNOWLEDGE-SIMPLIFY-20261207)
        if any(
            item.reference.resource_id != reference.resource_id
            or int(item.reference.version) < int(reference.version)
            for item, reference in zip(result, references, strict=True)
        ):
            raise AgentError("agent_knowledge_source_mismatch")
        return result

    def _check(
        self, references: tuple[ResourceReference, ...], subject: Subject, trace_id: UUID
    ) -> tuple[PublishedKnowledgeHead, ...]:
        """`_read` without the file contents (same checks, same errors, metadata only)."""
        if len(references) > 100 or len(set(references)) != len(references):
            raise AgentError("agent_knowledge_policy_unresolved")
        try:
            result = tuple(
                self.reader.check(reference, subject=subject, trace_id=trace_id)
                for reference in references
            )
        except ContentError as error:
            raise AgentError(error.code) from error
        if any(
            item.reference.resource_id != reference.resource_id
            or int(item.reference.version) < int(reference.version)
            for item, reference in zip(result, references, strict=True)
        ):
            raise AgentError("agent_knowledge_source_mismatch")
        return result

    def validate(
        self, references: tuple[ResourceReference, ...], *, subject: Subject, trace_id: UUID
    ) -> None:
        def run() -> None:
            with self.reader.transaction():
                self._read(references, subject, trace_id)

        memoized(("knowledge_validate", id(self), subject.id, references), run)

    def answer(
        self,
        references: tuple[ResourceReference, ...],
        text: str,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> str | None:
        with self.reader.transaction():
            assets = self._read(references, subject, trace_id)
            if not is_knowledge_question(text):
                return None
            terms = _terms(text)
            if not terms:
                return None
            ranked: list[tuple[int, str]] = []
            for asset in assets:
                for source in asset.sources:
                    available = _terms(
                        " ".join((asset.name, *asset.coverage, source.label, source.text))
                    )
                    overlap = terms & available
                    if not overlap or (len(overlap) < 2 and len(overlap) / len(terms) < 0.3):
                        continue
                    # Quote the complete bounded original. No generated summary or guessed location.
                    reply = (
                        f"以下为已发布知识《{asset.name}》"
                        f"修订 {asset.reference.version} 的原文：\n\n"
                        f"{source.text}\n\n"
                        f"出处：{asset.name} / "
                        f"{asset.reference.resource_id}@{asset.reference.version}；"
                        f"来源：{source.label}（{source.name}）；SHA-256：{source.sha256}"
                    )
                    if len(reply) > 16000:
                        raise AgentError("knowledge_original_text_unavailable")
                    ranked.append((len(overlap), reply))
            if not ranked:
                return None
            ranked.sort(key=lambda item: item[0], reverse=True)
            return ranked[0][1]

    def search(
        self,
        references: tuple[ResourceReference, ...],
        query: str,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> KnowledgeSearchResult:
        checked_query(query)
        with self.reader.transaction():
            assets = self._read(references, subject, trace_id)
            terms = _terms(query)
            ranked: list[tuple[int, dict[str, str | None]]] = []
            for asset in assets:
                for source in asset.sources:
                    available = _terms(
                        " ".join((asset.name, *asset.coverage, source.label, source.text))
                    )
                    overlap = terms & available
                    if not overlap or (len(overlap) < 2 and len(overlap) / len(terms) < 0.3):
                        continue
                    ranked.append(
                        (
                            len(overlap),
                            {
                                "knowledge": asset.name,
                                "version": asset.reference.version,
                                "source": source.label,
                                "location": "原文",
                                "text": source.text,
                                "receipt": None,
                            },
                        )
                    )
            ranked.sort(key=lambda item: item[0], reverse=True)
            return fit_hits([hit for _, hit in ranked])
