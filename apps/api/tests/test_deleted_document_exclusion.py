# ruff: noqa: E501
"""A deleted document is out of every read path at once (CR-KNOWLEDGE-DOCUMENT-DELETE-20261216)."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast
from uuid import UUID, uuid4

import pytest
from test_agent_published_knowledge import CurrentAuthorityContent, MemorySources
from test_ragflow_rc2_candidate import ClientDouble, IndexDouble, passage

from agent_platform_api.agent.knowledge import LocalAgentKnowledge
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.content import document_deletion
from agent_platform_api.content.domain import AssetRecord, ContentError, SourceRecord
from agent_platform_api.content.live_commands import LiveCommandService
from agent_platform_api.content.published_knowledge import PlatformPublishedKnowledge


@pytest.fixture
def gone(monkeypatch: pytest.MonkeyPatch) -> set[UUID]:
    deleted: set[UUID] = set()
    monkeypatch.setattr(document_deletion, "deleted_files", lambda dsn, asset: frozenset(deleted))
    return deleted


def test_the_content_store_without_a_database_has_no_deletions() -> None:
    assert (
        document_deletion.deleted_in(SimpleNamespace(repository=SimpleNamespace()), uuid4())
        == frozenset()
    )
    assert document_deletion.deleted_in(object(), uuid4()) == frozenset()


def test_original_text_reads_leave_the_deleted_document_out(gone: set[UUID]) -> None:
    memory = MemorySources()
    memory.dsn = "memory"  # type: ignore[attr-defined]
    content = CurrentAuthorityContent(memory)
    reader = PlatformPublishedKnowledge(content)
    actor = Subject(memory.actor, SubjectKind.HUMAN)
    reference = ResourceReference(resource_id=memory.asset_id, version="2")
    assert len(reader.read(reference, subject=actor, trace_id=uuid4()).sources) == 1
    gone.add(memory.file_id)
    with pytest.raises(ContentError, match="knowledge_published_source_unavailable"):
        reader.read(reference, subject=actor, trace_id=uuid4())
    knowledge = LocalAgentKnowledge(reader)
    with pytest.raises(Exception, match="knowledge_published_source_unavailable|published_source"):
        knowledge.answer((reference,), "报修单提交后由谁处理", subject=actor, trace_id=uuid4())


def two_documents() -> IndexDouble:
    sources = tuple(
        SourceRecord(
            id=uuid4(), file_id=uuid4(), sha256=letter * 64, label=letter + ".md", position=i
        )
        for i, letter in enumerate("ab")
    )
    asset = AssetRecord(
        id=uuid4(), environment="TEST", owner_id=uuid4(), revision=2, selected_revision=2,
        name="离线", description="", disabled=False, created_at=datetime.now(UTC),
        actor_id=uuid4(), trace_id=uuid4(), reason="离线", sources=sources,
    )  # fmt: skip
    index = IndexDouble(asset)
    index.access.repository = SimpleNamespace(dsn="memory")  # type: ignore[attr-defined]
    for row, name in zip(index.rows, ("document_a", "document_b"), strict=True):
        row["document_id"] = name
    index.engine = cast(ClientDouble, index.engine)
    return index


def test_the_engine_retrieval_test_asks_only_for_live_documents_and_drops_deleted_chunks(
    gone: set[UUID],
) -> None:
    index = two_documents()
    gone.add(index.rows[0]["file_id"])
    index.engine.response = {
        "chunks": [
            passage(document_id="document_b", id="chunk_b"),
        ]
    }
    result = index.run()
    assert [hit["label"] for hit in result["hits"]] == ["b.md"]
    assert index.engine.calls[0][2]["document_ids"] == ["document_b"]


def test_all_documents_deleted_is_no_knowledge_and_no_engine_call(gone: set[UUID]) -> None:
    index = two_documents()
    gone.update(row["file_id"] for row in index.rows)
    assert index.run() == {"revision": 2, "hits": []}
    assert index.engine.calls == []


def test_the_live_retrieval_scope_skips_deleted_files(gone: set[UUID]) -> None:
    keep, drop = (SimpleNamespace(id=uuid4(), file_id=uuid4(), sha256="a" * 64) for _ in range(2))
    asset = uuid4()
    gone.add(drop.file_id)
    record = SimpleNamespace(
        asset_id=asset, source_revision=3, sources=(keep, drop),
        configuration=SimpleNamespace(reference=lambda: None),
    )  # fmt: skip
    fake: Any = SimpleNamespace(
        _asset=lambda *_a: SimpleNamespace(revision=3),
        content=SimpleNamespace(
            require=lambda *_a: None,
            file=lambda file_id, *_a: SimpleNamespace(
                disabled=False, environment="TEST", sha256="a" * 64
            ),
            repository=SimpleNamespace(dsn="memory"),
        ),
        live=SimpleNamespace(
            configurations=SimpleNamespace(
                repository=SimpleNamespace(generation=lambda _id: record),
                catalog=SimpleNamespace(resolve=lambda _ref: None),
            )
        ),
    )
    _record, allowed = LiveCommandService._retrieval_scope(
        fake, asset, uuid4(), Subject(uuid4(), SubjectKind.HUMAN), uuid4()
    )
    assert allowed == (keep.id,)
