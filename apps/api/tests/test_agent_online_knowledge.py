"""Online knowledge joins real normal receipt semantics without paying an external model."""

from contextlib import nullcontext
from datetime import UTC, datetime
from hashlib import sha256
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from test_agent_published_knowledge import CurrentAuthorityContent, MemorySources
from test_knowledge_execution_authority import Fixture

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.knowledge import LocalAgentKnowledge
from agent_platform_api.agent.online_knowledge import OnlineAgentKnowledge
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.content import agent_retrieval
from agent_platform_api.content.agent_retrieval import AgentKnowledgeRetrieval
from agent_platform_api.content.execution_domain import ExecutionError, ExecutionState
from agent_platform_api.content.execution_retrieval import KnowledgeHit, KnowledgeRetrieval
from agent_platform_api.content.execution_service import KnowledgeCommandReceipt
from agent_platform_api.content.execution_sources import attribute_chunks
from agent_platform_api.content.extraction import extract_document
from agent_platform_api.content.published_knowledge import PlatformPublishedKnowledge


class Queries:
    def __init__(self):
        fixture = Fixture()
        self.actor = Subject(fixture.budget.owner_id, SubjectKind.HUMAN)
        self.trace = uuid4()
        self.publication = SimpleNamespace(
            id=uuid4(),
            asset_id=fixture.command.asset_id,
            generation_id=fixture.command.generation_id,
        )
        self.command = fixture.command.model_copy(
            update={
                "kind": "retrieve",
                "publication_id": self.publication.id,
                "query": "How does it work?",
                "trace_id": self.trace,
            }
        )
        self.result = KnowledgeRetrieval(
            command_id=self.command.id,
            publication_id=self.publication.id,
            generation_id=self.publication.generation_id,
            query=self.command.query,
            response_sha256="a" * 64,
            hits=(),
        )
        self.state = ExecutionState(
            command_id=self.command.id,
            revision=3,
            status="completed",
            result=self.result.model_dump(mode="json"),
            created_at=datetime.now(UTC),
        )
        self.committed = False
        self.repository = SimpleNamespace(
            transaction=nullcontext,
            receipt=lambda actor, asset, key: (
                self.command
                if self.committed
                and (actor, asset, key)
                == (self.command.actor_id, self.command.asset_id, self.command.idempotency_key)
                else None
            ),
            dsn="memory-only",
            now=lambda: datetime.now(UTC),
        )
        self.service = SimpleNamespace(
            repository=self.repository,
            start=Mock(side_effect=self.start),
            read=Mock(side_effect=self.read),
        )
        self.publications = SimpleNamespace(repository=self.repository, require=Mock())
        self.elapsed = 0.0
        self.reader = AgentKnowledgeRetrieval(
            self.service,
            self.publications,
            clock=lambda: self.elapsed,
            sleep=self.sleep,
            wait_seconds=1,
        )
        self.reader._shared_budget = Mock(return_value=fixture.budget.id)

    def sleep(self, duration):
        self.elapsed += duration

    def start(self, asset, body, actor, trace):
        assert asset == self.publication.asset_id and actor == self.actor and trace == self.trace
        self.command = self.command.model_copy(update={"idempotency_key": body.idempotency_key})
        self.committed = True
        return self.read(asset, self.command.id, actor, trace)

    def read(self, asset, identity, actor, trace):
        assert (asset, identity, actor, trace) == (
            self.publication.asset_id,
            self.command.id,
            self.actor,
            self.trace,
        )
        return KnowledgeCommandReceipt(command=self.command, state=self.state)

    def query(self):
        return self.reader.query(self.publication, self.command.query, self.actor, self.trace)


def test_routing_revalidation_reads_exact_original_without_budget_or_second_launch(monkeypatch):
    q = Queries()
    assert q.query() == q.result
    q.reader._shared_budget.side_effect = AssertionError("must not require another budget")
    monkeypatch.setattr(
        agent_retrieval,
        "require_standalone_dispatch",
        Mock(side_effect=AssertionError("read under commit cannot dispatch")),
    )
    assert q.query() == q.result
    assert q.service.start.call_count == 1
    assert q.publications.require.call_count == 2


def test_lost_queue_response_recovers_committed_result_without_repurchase():
    q = Queries()

    def lose(*args):
        q.start(*args)
        raise ConnectionError("synthetic response loss")

    q.service.start.side_effect = lose
    with pytest.raises(ConnectionError):
        q.query()
    assert q.query() == q.result
    assert q.service.start.call_count == 1


def test_wait_timeout_retains_original_and_later_reads_completion():
    q = Queries()
    completed = q.state
    q.state = q.state.model_copy(update={"status": "queued", "result": None})
    with pytest.raises(ExecutionError, match="knowledge_agent_query_pending"):
        q.query()
    assert 1 <= q.elapsed < 1.3
    q.state = completed
    assert q.query() == q.result
    assert q.service.start.call_count == 1


@pytest.mark.parametrize("status", ["unknown", "failed"])
def test_unverified_original_never_launches_again(status):
    q = Queries()
    q.state = q.state.model_copy(update={"status": status, "result": None})
    for _ in range(2):
        with pytest.raises(ExecutionError, match="unverified"):
            q.query()
    assert q.service.start.call_count == 1


def test_current_publication_authority_is_rechecked_for_original_result():
    q = Queries()
    q.query()
    q.publications.require.side_effect = ExecutionError("knowledge_execution_context_changed")
    with pytest.raises(ExecutionError, match="context_changed"):
        q.query()
    assert q.service.start.call_count == 1


@pytest.mark.parametrize("field", ["command_id", "publication_id", "generation_id", "query"])
def test_foreign_result_never_becomes_answer(field):
    q = Queries()
    q.state = q.state.model_copy(
        update={
            "result": q.result.model_copy(
                update={
                    field: "different" if field == "query" else uuid4(),
                }
            ).model_dump(mode="json")
        }
    )
    with pytest.raises(ExecutionError, match="result_changed"):
        q.query()


@pytest.mark.parametrize("count,code", [(0, "required"), (2, "ambiguous"), (1, None)])
def test_online_budget_requires_one_explicit_shared_current_generation(monkeypatch, count, code):
    q = Queries()
    identity = uuid4()
    connection = Mock()
    connection.execute.return_value.fetchall.return_value = [(identity,)] * count
    monkeypatch.setattr(agent_retrieval, "platform_connection", lambda dsn: nullcontext(connection))
    if code:
        with pytest.raises(ExecutionError, match=code):
            AgentKnowledgeRetrieval._shared_budget(q.reader, q.publication)
    else:
        assert AgentKnowledgeRetrieval._shared_budget(q.reader, q.publication) == identity
    sql, args = connection.execute.call_args.args
    assert "authorized_knowledge_readers" in sql and "expires_at" in sql and "LIMIT 2" in sql
    assert args[0] == q.publication.generation_id


class Online:
    def __init__(self):
        self.sources = MemorySources()
        self.content = CurrentAuthorityContent(self.sources)
        self.actor = Subject(self.sources.actor, SubjectKind.HUMAN)
        self.ref = ResourceReference(resource_id=self.sources.asset_id, version="2")
        self.local = LocalAgentKnowledge(PlatformPublishedKnowledge(self.content))
        self.retrieval = Mock()
        self.publication = SimpleNamespace(id=uuid4())
        self.retrieval.publication.return_value = self.publication
        self.online = OnlineAgentKnowledge(
            self.local, self.retrieval, PlatformPublishedKnowledge(self.content, documents=True)
        )
        self.hits()

    def hits(self):
        projection = extract_document(self.sources.original, self.sources.raw)
        citation = attribute_chunks(projection, (projection.text,)).citations[0]
        self.result = KnowledgeRetrieval(
            command_id=uuid4(),
            publication_id=self.publication.id,
            generation_id=uuid4(),
            query="报修单如何处理？",
            response_sha256="b" * 64,
            hits=(KnowledgeHit(chunk_id="chunk-1", citation=citation),),
        )
        self.retrieval.query.return_value = self.result

    def answer(self, text="报修单如何处理？"):
        return self.online.answer((self.ref,), text, subject=self.actor, trace_id=uuid4())


def test_online_quotes_actual_engine_hit_and_retains_exact_reference_and_receipt():
    f = Online()
    reply = f.answer()
    assert f.result.hits[0].citation.quote in reply
    assert str(f.result.command_id) in reply and f"{f.ref.resource_id}@2" in reply
    assert f.sources.hash in reply and "UTF-8" in reply
    assert f.retrieval.query.call_count == 1


def test_normal_empty_hit_does_not_fall_back_to_lexical_source():
    f = Online()
    assert f.local.answer((f.ref,), "报修单如何处理？", subject=f.actor, trace_id=uuid4())
    f.retrieval.query.return_value = f.result.model_copy(update={"hits": ()})
    assert f.answer() is None


def test_legacy_reference_preserves_original_answer_without_engine():
    f = Online()
    f.retrieval.publication.return_value = None
    assert f.sources.raw.decode() in f.answer()
    f.retrieval.query.assert_not_called()


@pytest.mark.parametrize("text", ["你好，聊聊音乐", "请帮我提交报修吗？", "完成设备报修工单"])
def test_action_or_plain_conversation_never_buys_retrieval(text):
    f = Online()
    assert f.answer(text) is None
    f.retrieval.query.assert_not_called()


@pytest.mark.parametrize(
    "field,value",
    [
        ("source_sha256", "c" * 64),
        ("text_sha256", "c" * 64),
        ("quote", "invented"),
        ("start", 1),
        ("locations", ()),
        ("original_bytes", False),
        ("file_id", uuid4()),
    ],
)
def test_citation_revalidated_against_current_authorized_original(field, value):
    f = Online()
    hit = f.result.hits[0]
    changed = hit.model_copy(update={"citation": hit.citation.model_copy(update={field: value})})
    f.retrieval.query.return_value = f.result.model_copy(update={"hits": (changed,)})
    with pytest.raises(AgentError, match="source_changed"):
        f.answer()


def test_published_html_uses_retained_projection_and_paragraph_positions():
    f = Online()
    raw = (
        "<html><head><title>Not body</title></head>"
        "<body><p>报修提交后转交处理。</p></body></html>"
    ).encode()
    checksum = sha256(raw).hexdigest()
    f.sources.raw = raw
    f.sources.original = f.sources.original.model_copy(
        update={
            "media_type": "text/html",
            "sha256": checksum,
            "byte_length": len(raw),
        }
    )
    f.sources.pinned = f.sources.pinned.model_copy(
        update={"sources": (f.sources.source.model_copy(update={"sha256": checksum}),)}
    )
    f.hits()
    reply = f.answer()
    assert "报修提交后转交处理。" in reply and "第 1 段" in reply and "提取文字" in reply
    assert "Not body" not in reply and "<html>" not in reply
    f.online.validate((f.ref,), subject=f.actor, trace_id=uuid4())
    f.retrieval.publication.return_value = None
    with pytest.raises(AgentError, match="published_source_unavailable"):
        f.online.validate((f.ref,), subject=f.actor, trace_id=uuid4())


def test_online_references_recheck_permission_before_any_query():
    f = Online()
    f.content.denied.add("file")
    with pytest.raises(Exception, match="denied"):
        f.answer()
    f.retrieval.query.assert_not_called()
