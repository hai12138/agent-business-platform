"""Memory source/governance seams: no PostgreSQL, provider or engine invocation."""

from collections.abc import Iterator
from contextlib import AbstractContextManager, nullcontext
from datetime import UTC, datetime
from hashlib import sha256
from typing import Any, cast
from uuid import UUID, uuid4

import pytest

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.knowledge import LocalAgentKnowledge
from agent_platform_api.agent.online_knowledge import OnlineAgentKnowledge
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.content import extraction
from agent_platform_api.content import published_knowledge as published
from agent_platform_api.content.domain import (
    AssetRecord,
    ContentError,
    Environment,
    FileRecord,
    SourceRecord,
)
from agent_platform_api.content.published_knowledge import PlatformPublishedKnowledge
from agent_platform_api.content.service import ContentService
from agent_platform_api.persistence.content_repository import PostgresContentRepository
from agent_platform_api.request_scope import request_read_memo


class MemorySources:
    def __init__(self) -> None:
        self.actor, self.asset_id, self.file_id = uuid4(), uuid4(), uuid4()
        self.raw = (
            "  设备报修单提交后由部门主管调度，再由设备管理员处理。\r\n处理完成后工单结束。\n"
        ).encode()
        self.hash = sha256(self.raw).hexdigest()
        self.source = SourceRecord(
            id=uuid4(), file_id=self.file_id, sha256=self.hash, label="处理规范", position=0
        )
        self.original = FileRecord(
            id=self.file_id,
            owner_id=self.actor,
            environment="TEST",
            name="维修规范.md",
            media_type="text/markdown",
            byte_length=len(self.raw),
            sha256=self.hash,
            disabled=False,
            created_at=datetime.now(UTC),
            trace_id=uuid4(),
        )
        self.pinned = AssetRecord(
            id=self.asset_id,
            environment="TEST",
            owner_id=self.actor,
            revision=3,
            selected_revision=2,
            name="设备报修检索验证",
            description="",
            sources=(self.source,),
            disabled=False,
            created_at=datetime.now(UTC),
            actor_id=self.actor,
            trace_id=uuid4(),
            reason="fictional revision",
        )
        self.publications = {(self.asset_id, 2): ("报修单提交后由谁处理",)}
        self.read_revisions: list[int | None] = []

    def transaction(self) -> AbstractContextManager[None]:
        return nullcontext()

    def asset(self, identity: UUID, revision: int | None = None) -> AssetRecord:
        self.read_revisions.append(revision)
        if identity != self.asset_id or revision != 2:
            raise ContentError("knowledge_asset_not_found")
        return self.pinned

    def file(self, identity: UUID) -> FileRecord:
        assert identity == self.file_id
        return self.original

    def read_bytes(self, identity: UUID) -> bytes:
        assert identity == self.file_id
        return self.raw

    def published_coverage(self, identity: UUID, revision: int) -> tuple[str, ...] | None:
        return self.publications.get((identity, revision))

    def latest_published_revision(self, identity: UUID) -> int | None:
        revisions = [revision for asset, revision in self.publications if asset == identity]
        return max(revisions) if revisions else None


class CurrentAuthorityContent(ContentService):
    def __init__(self, memory: MemorySources) -> None:
        super().__init__(cast(PostgresContentRepository, memory), cast(AccessApplication, None))
        self.owner = memory.actor
        self.denied: set[str] = set()
        self.checked: list[str] = []

    def human(self, subject: Subject) -> None:
        if subject.id != self.owner or subject.kind != SubjectKind.HUMAN:
            raise AccessDeniedError()

    def require(
        self,
        subject: Subject,
        resource: str,
        action: str,
        identity: UUID | None,
        environment: Environment,
        trace: UUID,
    ) -> None:
        self.human(subject)
        self.checked.append(resource)
        if resource in self.denied:
            raise AccessDeniedError()
        assert action == "read" and environment == "TEST"


type KnowledgeCase = tuple[
    MemorySources, CurrentAuthorityContent, LocalAgentKnowledge, Subject, ResourceReference
]


@pytest.fixture(autouse=True)
def fresh_extraction_cache() -> Iterator[None]:
    extraction.clear_extraction_cache()
    yield
    extraction.clear_extraction_cache()


@pytest.fixture
def setup() -> KnowledgeCase:
    memory = MemorySources()
    content = CurrentAuthorityContent(memory)
    knowledge = LocalAgentKnowledge(PlatformPublishedKnowledge(content))
    actor = Subject(memory.actor, SubjectKind.HUMAN)
    reference = ResourceReference(resource_id=memory.asset_id, version="2")
    return memory, content, knowledge, actor, reference


def test_exact_published_source_quotes_original_and_never_follows_draft(
    setup: KnowledgeCase,
) -> None:
    memory, content, knowledge, actor, reference = setup
    knowledge.validate((reference,), subject=actor, trace_id=uuid4())
    reply = knowledge.answer(
        (reference,),
        "请按知识库原文告诉我，报修单提交后由谁处理？",
        subject=actor,
        trace_id=uuid4(),
    )
    assert reply is not None and memory.raw.decode() in reply
    assert f"{reference.resource_id}@2" in reply and memory.original.name in reply
    assert memory.hash in reply and "修订 2" in reply
    assert memory.read_revisions == [2, 2]
    assert "knowledge_asset" in content.checked and "file" in content.checked


@pytest.mark.parametrize(
    "text", ["你好，今天聊聊音乐吧", "天气怎么样？", "请提交一张新的设备报修", "处理工单并完成"]
)
def test_chitchat_and_business_commands_are_not_replaced_with_source_quotes(
    setup: KnowledgeCase, text: str
) -> None:
    _memory, _content, knowledge, actor, reference = setup
    assert knowledge.answer((reference,), text, subject=actor, trace_id=uuid4()) is None


@pytest.mark.parametrize("resource", ["knowledge_asset", "file"])
def test_current_permissions_are_rechecked_after_prior_success(
    setup: KnowledgeCase, resource: str
) -> None:
    _memory, content, knowledge, actor, reference = setup
    knowledge.validate((reference,), subject=actor, trace_id=uuid4())
    content.denied.add(resource)
    with pytest.raises(AccessDeniedError):
        knowledge.answer((reference,), "报修如何处理？", subject=actor, trace_id=uuid4())
    with pytest.raises(AccessDeniedError):
        knowledge.validate((reference,), subject=actor, trace_id=uuid4())


@pytest.mark.parametrize("version", ["latest", "02", "0", "２", "3", "999999999999"])
def test_invalid_or_unpublished_exact_references_do_not_fall_back(
    setup: KnowledgeCase, version: str
) -> None:
    memory, _content, knowledge, actor, reference = setup
    with pytest.raises(AgentError):
        knowledge.validate(
            (reference.model_copy(update={"version": version}),), subject=actor, trace_id=uuid4()
        )
    assert None not in memory.read_revisions


def test_missing_publication_is_not_replaced_by_asset_or_source_presence(
    setup: KnowledgeCase,
) -> None:
    memory, _content, knowledge, actor, reference = setup
    memory.publications.clear()
    with pytest.raises(AgentError, match="knowledge_exact_publication_required"):
        knowledge.validate((reference,), subject=actor, trace_id=uuid4())


@pytest.mark.parametrize("target", ["asset", "file"])
def test_disabled_current_source_or_asset_blocks_old_published_reference(
    setup: KnowledgeCase, target: str
) -> None:
    memory, _content, knowledge, actor, reference = setup
    knowledge.validate((reference,), subject=actor, trace_id=uuid4())
    if target == "asset":
        memory.pinned = memory.pinned.model_copy(update={"disabled": True})
    else:
        memory.original = memory.original.model_copy(update={"disabled": True})
    with pytest.raises(AgentError):
        knowledge.validate((reference,), subject=actor, trace_id=uuid4())


@pytest.mark.parametrize(
    "corruption", ["bytes", "source_hash", "media_type", "empty", "oversize", "foreign_revision"]
)
def test_unverifiable_original_fails_closed(setup: KnowledgeCase, corruption: str) -> None:
    memory, _content, knowledge, actor, reference = setup
    if corruption == "bytes":
        memory.raw = b"changed"
    elif corruption == "source_hash":
        memory.pinned = memory.pinned.model_copy(
            update={"sources": (memory.source.model_copy(update={"sha256": "0" * 64}),)}
        )
    elif corruption == "media_type":
        memory.original = memory.original.model_copy(update={"media_type": "application/pdf"})
    elif corruption == "foreign_revision":
        memory.pinned = memory.pinned.model_copy(update={"selected_revision": 3})
    else:
        memory.raw = b" " if corruption == "empty" else b"x" * 12001
        checksum = sha256(memory.raw).hexdigest()
        memory.original = memory.original.model_copy(
            update={"sha256": checksum, "byte_length": len(memory.raw)}
        )
        memory.pinned = memory.pinned.model_copy(
            update={"sources": (memory.source.model_copy(update={"sha256": checksum}),)}
        )
    with pytest.raises(AgentError):
        knowledge.validate((reference,), subject=actor, trace_id=uuid4())


def test_quote_selection_is_not_tied_to_one_business_or_question(setup: KnowledgeCase) -> None:
    memory, _content, knowledge, actor, reference = setup
    memory.raw = b"The library closes at 18:30.\n"
    checksum = sha256(memory.raw).hexdigest()
    memory.original = memory.original.model_copy(
        update={"sha256": checksum, "byte_length": len(memory.raw)}
    )
    memory.pinned = memory.pinned.model_copy(
        update={
            "name": "Library hours",
            "sources": (memory.source.model_copy(update={"sha256": checksum}),),
        }
    )
    memory.publications[(memory.asset_id, 2)] = ("Library hours",)
    reply = knowledge.answer(
        (reference,), "When does the library close?", subject=actor, trace_id=uuid4()
    )
    assert reply is not None and memory.raw.decode() in reply


@pytest.mark.parametrize(
    "text",
    [
        "能帮我提交报修吗？",
        "请提交报修，处理方式按原有流程。",
        "完成设备报修可以吗？",
        "Could you please submit the equipment repair?",
    ],
)
def test_execution_requests_with_questions_or_reference_words_stay_with_business_router(
    setup: KnowledgeCase,
    text: str,
) -> None:
    _memory, _content, knowledge, actor, reference = setup
    assert knowledge.answer((reference,), text, subject=actor, trace_id=uuid4()) is None


def test_an_assembled_knowledge_base_follows_its_newest_published_revision(
    setup: KnowledgeCase, monkeypatch: pytest.MonkeyPatch
) -> None:
    # CR-KNOWLEDGE-SIMPLIFY-20261207: published revision 3 supersedes the assembled revision 2
    memory, _content, knowledge, actor, reference = setup
    memory.publications[(memory.asset_id, 3)] = ("报修单提交后由谁处理",)
    newer = memory.pinned.model_copy(update={"selected_revision": 3})
    original = memory.asset

    def asset(identity: UUID, revision: int | None = None) -> AssetRecord:
        if identity == memory.asset_id and revision == 3:
            memory.read_revisions.append(revision)
            return newer
        return original(identity, revision)

    monkeypatch.setattr(memory, "asset", asset)
    reply = knowledge.answer(
        (reference,),
        "请按知识库原文告诉我，报修单提交后由谁处理？",
        subject=actor,
        trace_id=uuid4(),
    )
    assert reply is not None and f"{reference.resource_id}@3" in reply and "修订 3" in reply
    assert 3 in memory.read_revisions


def count_extractions(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    calls: list[int] = []
    original = extraction.extract_document

    def counted(file: FileRecord, data: bytes) -> extraction.DocumentText:
        calls.append(1)
        return original(file, data)

    monkeypatch.setattr(extraction, "extract_document", counted)
    return calls


def test_the_same_published_original_is_extracted_once_but_downloaded_and_authorized_every_time(
    setup: KnowledgeCase, monkeypatch: pytest.MonkeyPatch
) -> None:
    memory, content, knowledge, actor, reference = setup
    extracted = count_extractions(monkeypatch)
    downloads: list[int] = []
    read_bytes = memory.read_bytes

    def counted_read(identity: UUID) -> bytes:
        downloads.append(1)
        return read_bytes(identity)

    memory.read_bytes = counted_read  # type: ignore[method-assign]
    for _ in range(3):
        knowledge.validate((reference,), subject=actor, trace_id=uuid4())
    assert len(extracted) == 1
    assert len(downloads) == 3
    assert content.checked.count("file") >= 3 and content.checked.count("knowledge_asset") >= 3


def test_another_original_is_extracted_again(
    setup: KnowledgeCase, monkeypatch: pytest.MonkeyPatch
) -> None:
    memory, _content, knowledge, actor, reference = setup
    extracted = count_extractions(monkeypatch)
    knowledge.validate((reference,), subject=actor, trace_id=uuid4())
    memory.raw = "新的原文：报修单由主管处理。".encode()
    checksum = sha256(memory.raw).hexdigest()
    memory.original = memory.original.model_copy(
        update={"sha256": checksum, "byte_length": len(memory.raw)}
    )
    memory.pinned = memory.pinned.model_copy(
        update={"sources": (memory.source.model_copy(update={"sha256": checksum}),)}
    )
    knowledge.validate((reference,), subject=actor, trace_id=uuid4())
    assert len(extracted) == 2


def test_a_cached_entry_never_hides_changed_bytes(
    setup: KnowledgeCase, monkeypatch: pytest.MonkeyPatch
) -> None:
    memory, _content, knowledge, actor, reference = setup
    extracted = count_extractions(monkeypatch)
    knowledge.validate((reference,), subject=actor, trace_id=uuid4())
    with pytest.raises(ContentError, match="document_original_changed"):
        extraction.extract_document_cached(memory.original, b"x" * len(memory.raw))
    with pytest.raises(ContentError, match="document_original_changed"):
        extraction.extract_document_cached(memory.original, memory.raw + b"!")
    assert len(extracted) == 1


def test_a_failed_extraction_is_not_cached_and_the_cache_is_bounded(
    setup: KnowledgeCase, monkeypatch: pytest.MonkeyPatch
) -> None:
    memory, _content, _knowledge, _actor, _reference = setup
    original = extraction.extract_document
    attempts: list[int] = []

    def flaky(file: FileRecord, data: bytes) -> extraction.DocumentText:
        attempts.append(1)
        if len(attempts) == 1:
            raise ContentError("document_parse_failed", 422)
        return original(file, data)

    monkeypatch.setattr(extraction, "extract_document", flaky)
    with pytest.raises(ContentError, match="document_parse_failed"):
        extraction.extract_document_cached(memory.original, memory.raw)
    first = extraction.extract_document_cached(memory.original, memory.raw)
    assert len(attempts) == 2
    assert extraction.extract_document_cached(memory.original, memory.raw) is first
    assert len(attempts) == 2
    monkeypatch.setattr(extraction, "extract_document", original)
    for index in range(40):
        raw = f"原文 {index}".encode()
        record = memory.original.model_copy(
            update={"id": uuid4(), "sha256": sha256(raw).hexdigest(), "byte_length": len(raw)}
        )
        extraction.extract_document_cached(record, raw)
    assert len(extraction._cache) == 32


# -- the per-turn metadata-only check ------------------------------------------------------------
def forbid_contents(monkeypatch: pytest.MonkeyPatch, memory: MemorySources) -> None:
    def no_bytes(identity: UUID) -> bytes:
        raise AssertionError("the per-turn check must not read file contents")

    def no_extraction(file: FileRecord, data: bytes) -> extraction.DocumentText:
        raise AssertionError("the per-turn check must not extract text")

    monkeypatch.setattr(memory, "read_bytes", no_bytes)
    monkeypatch.setattr(extraction, "extract_document", no_extraction)


def outcome(call: Any) -> tuple[str, str] | None:
    try:
        call()
    except (ContentError, AccessDeniedError) as error:
        return type(error).__name__, str(getattr(error, "code", ""))
    return None


def test_check_authorizes_the_asset_and_each_file_but_never_reads_contents(
    setup: KnowledgeCase, monkeypatch: pytest.MonkeyPatch
) -> None:
    memory, content, _knowledge, actor, reference = setup
    forbid_contents(monkeypatch, memory)
    head = PlatformPublishedKnowledge(content).check(reference, subject=actor, trace_id=uuid4())
    assert head.reference == reference and head.name == memory.pinned.name
    assert head.coverage == ("报修单提交后由谁处理",)
    (source,) = head.sources
    assert (source.file_id, source.sha256, source.byte_length) == (
        memory.file_id,
        memory.hash,
        len(memory.raw),
    )
    assert source.media_type == "text/markdown" and source.label == "处理规范"
    assert "knowledge_asset" in content.checked and "file" in content.checked


@pytest.mark.parametrize(
    "case",
    [
        "disabled_file",
        "disabled_asset",
        "source_hash",
        "file_hash",
        "media_type",
        "missing_coverage",
        "foreign_revision",
        "deleted_source",
        "denied_file",
        "denied_asset",
    ],
)
def test_check_refuses_exactly_what_read_refuses(
    setup: KnowledgeCase, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    memory, content, _knowledge, actor, reference = setup
    if case == "disabled_file":
        memory.original = memory.original.model_copy(update={"disabled": True})
    elif case == "disabled_asset":
        memory.pinned = memory.pinned.model_copy(update={"disabled": True})
    elif case == "source_hash":
        memory.pinned = memory.pinned.model_copy(
            update={"sources": (memory.source.model_copy(update={"sha256": "0" * 64}),)}
        )
    elif case == "file_hash":
        memory.original = memory.original.model_copy(update={"sha256": "1" * 64})
    elif case == "media_type":
        memory.original = memory.original.model_copy(update={"media_type": "application/pdf"})
    elif case == "missing_coverage":
        memory.publications.clear()
    elif case == "foreign_revision":
        memory.pinned = memory.pinned.model_copy(update={"selected_revision": 3})
    elif case == "deleted_source":
        monkeypatch.setattr(published, "deleted_in", lambda _content, _asset: {memory.file_id})
    elif case == "denied_file":
        content.denied.add("file")
    else:
        content.denied.add("knowledge_asset")
    reader = PlatformPublishedKnowledge(content)
    read = outcome(lambda: reader.read(reference, subject=actor, trace_id=uuid4()))
    checked = outcome(lambda: reader.check(reference, subject=actor, trace_id=uuid4()))
    assert read is not None
    assert checked == read


def test_check_follows_the_newest_published_revision_like_read(
    setup: KnowledgeCase, monkeypatch: pytest.MonkeyPatch
) -> None:
    memory, content, _knowledge, actor, reference = setup
    memory.publications[(memory.asset_id, 3)] = ("报修单提交后由谁处理",)
    newer = memory.pinned.model_copy(update={"selected_revision": 3})
    original = memory.asset

    def asset(identity: UUID, revision: int | None = None) -> AssetRecord:
        return (
            newer if identity == memory.asset_id and revision == 3 else original(identity, revision)
        )

    monkeypatch.setattr(memory, "asset", asset)
    forbid_contents(monkeypatch, memory)
    head = PlatformPublishedKnowledge(content).check(reference, subject=actor, trace_id=uuid4())
    assert head.reference.version == "3"


class Retrieval:
    def __init__(self, indexed: bool) -> None:
        self.indexed = indexed

    def publication(self, reference: ResourceReference) -> object | None:
        return object() if self.indexed else None


def online(content: CurrentAuthorityContent, indexed: bool) -> OnlineAgentKnowledge:
    local = LocalAgentKnowledge(PlatformPublishedKnowledge(content))
    return OnlineAgentKnowledge(local, Retrieval(indexed))  # type: ignore[arg-type]


def test_online_validate_reads_no_bytes_for_an_engine_publication_but_the_legacy_one_still_does(
    setup: KnowledgeCase, monkeypatch: pytest.MonkeyPatch
) -> None:
    memory, content, _knowledge, actor, reference = setup
    downloads: list[int] = []
    read_bytes = memory.read_bytes

    def counted(identity: UUID) -> bytes:
        downloads.append(1)
        return read_bytes(identity)

    monkeypatch.setattr(memory, "read_bytes", counted)
    online(content, True).validate((reference,), subject=actor, trace_id=uuid4())
    assert downloads == []
    online(content, False).validate((reference,), subject=actor, trace_id=uuid4())
    assert downloads == [1]  # the legacy publication still gets its full local validation


def test_online_validate_still_refuses_what_the_full_read_refused(setup: KnowledgeCase) -> None:
    memory, content, _knowledge, actor, reference = setup
    memory.original = memory.original.model_copy(update={"disabled": True})
    with pytest.raises(AgentError):
        online(content, True).validate((reference,), subject=actor, trace_id=uuid4())
    with pytest.raises(AgentError, match="agent_knowledge_policy_unresolved"):
        online(content, True).validate((reference, reference), subject=actor, trace_id=uuid4())


def count_checks(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    calls: list[int] = []
    original = PlatformPublishedKnowledge.check

    def counted(self: PlatformPublishedKnowledge, *args: Any, **kwargs: Any) -> Any:
        calls.append(1)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(PlatformPublishedKnowledge, "check", counted)
    return calls


def test_validate_checks_once_per_request_scope_and_every_time_outside_one(
    setup: KnowledgeCase, monkeypatch: pytest.MonkeyPatch
) -> None:
    _memory, content, _knowledge, actor, reference = setup
    calls = count_checks(monkeypatch)
    knowledge = online(content, True)
    with request_read_memo():
        knowledge.validate((reference,), subject=actor, trace_id=uuid4())
        knowledge.validate((reference,), subject=actor, trace_id=uuid4())
    assert len(calls) == 1
    knowledge.validate((reference,), subject=actor, trace_id=uuid4())
    knowledge.validate((reference,), subject=actor, trace_id=uuid4())
    assert len(calls) == 3
    with request_read_memo():  # a new scope checks again
        knowledge.validate((reference,), subject=actor, trace_id=uuid4())
    assert len(calls) == 4


def test_a_denied_validation_is_not_remembered(
    setup: KnowledgeCase, monkeypatch: pytest.MonkeyPatch
) -> None:
    memory, content, local, actor, reference = setup
    calls = count_checks(monkeypatch)
    knowledge = online(content, True)
    memory.original = memory.original.model_copy(update={"disabled": True})
    with request_read_memo():
        for _ in range(2):
            with pytest.raises(AgentError):
                knowledge.validate((reference,), subject=actor, trace_id=uuid4())
        assert len(calls) == 2
        memory.original = memory.original.model_copy(update={"disabled": False})
        knowledge.validate((reference,), subject=actor, trace_id=uuid4())  # recovers at once
        assert len(calls) == 3
    # the pure local validation is deduplicated the same way
    reads: list[int] = []
    original = PlatformPublishedKnowledge.read

    def counted(self: PlatformPublishedKnowledge, *a: Any, **k: Any) -> Any:
        reads.append(1)
        return original(self, *a, **k)

    monkeypatch.setattr(PlatformPublishedKnowledge, "read", counted)
    with request_read_memo():
        local.validate((reference,), subject=actor, trace_id=uuid4())
        local.validate((reference,), subject=actor, trace_id=uuid4())
    assert len(reads) == 1
