"""search_knowledge: the port, the fixed session tool, its retained calls and migration 0099."""

from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from test_access_postgres import database as database  # noqa: F401 -- fixture

from agent_platform_api.agent.agent_session import fixed_tools, tools_hash
from agent_platform_api.agent.agent_session_worker import KNOWLEDGE_LINE, DshAgentSessionWorker
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.knowledge import (
    ConfiguredAgentKnowledge,
    LocalAgentKnowledge,
    fit_hits,
)
from agent_platform_api.agent.online_knowledge import OnlineAgentKnowledge
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.content.domain import ContentError


class _Transaction:
    def __enter__(self) -> None:
        return None

    def __exit__(self, *_exc: object) -> None:
        return None


def source(text: str, label: str = "制度") -> Any:
    return SimpleNamespace(
        file_id=uuid4(),
        label=label,
        name=label + ".txt",
        sha256="a" * 64,
        text=text,
        projection=None,
    )


def asset(name: str, *sources: Any, version: str = "3") -> Any:
    return SimpleNamespace(
        reference=ResourceReference(resource_id=uuid4(), version=version),
        name=name,
        coverage=(),
        sources=tuple(sources),
    )


class Reader:
    def __init__(self, *assets: Any, denied: bool = False) -> None:
        self.assets, self.denied = {a.reference: a for a in assets}, denied

    def transaction(self) -> _Transaction:
        return _Transaction()

    def read(self, reference: ResourceReference, **_kw: Any) -> Any:
        if self.denied:
            raise ContentError("knowledge_published_source_unavailable")
        return self.assets[reference]


def subject() -> Any:
    return SimpleNamespace(id=uuid4())


def test_legacy_lexical_hit_carries_name_version_source_and_text() -> None:
    page = asset("设备报修", source("设备报修流程：先提交工单，再由维修组领取。"))
    knowledge = LocalAgentKnowledge(Reader(page))  # type: ignore[arg-type]
    found = knowledge.search(
        (page.reference,), "设备报修流程怎么走", subject=subject(), trace_id=uuid4()
    )
    assert found.omitted == 0 and len(found.hits) == 1
    hit = found.hits[0]
    assert hit["knowledge"] == "设备报修" and hit["version"] == "3" and hit["source"] == "制度"
    assert (
        hit["location"] == "原文" and "提交工单" in (hit["text"] or "") and hit["receipt"] is None
    )


def test_no_hit_and_invalid_queries() -> None:
    page = asset("设备报修", source("设备报修流程"))
    knowledge = LocalAgentKnowledge(Reader(page))  # type: ignore[arg-type]
    assert (
        knowledge.search(
            (page.reference,), "完全无关 zzzz", subject=subject(), trace_id=uuid4()
        ).hits
        == ()
    )
    for bad in ("", "   ", "x" * 501):
        with pytest.raises(AgentError, match="knowledge_query_invalid"):
            knowledge.search((page.reference,), bad, subject=subject(), trace_id=uuid4())


def test_budget_skips_whole_hits_and_counts_them() -> None:
    hits = [{"text": "a" * 9000}, {"text": "b" * 9000}, {"text": "c" * 5000}, {"text": "d" * 16000}]
    found = fit_hits(hits)  # type: ignore[arg-type]
    assert [len(h["text"] or "") for h in found.hits] == [9000, 5000] and found.omitted == 2


def test_revoked_read_is_a_denial_not_a_hit() -> None:
    page = asset("设备报修", source("设备报修流程"))
    knowledge = LocalAgentKnowledge(Reader(page, denied=True))  # type: ignore[arg-type]
    with pytest.raises(AgentError, match="knowledge_published_source_unavailable"):
        knowledge.search((page.reference,), "设备报修流程", subject=subject(), trace_id=uuid4())


def online_asset(text: str) -> tuple[Any, Any]:
    projection = SimpleNamespace(
        text=text,
        text_sha256="b" * 64,
        profile="text/1",
        original_bytes=True,
        byte_length=len(text.encode()),
        locations=(),
    )
    src = SimpleNamespace(
        file_id=uuid4(),
        label="手册",
        name="手册.txt",
        sha256="a" * 64,
        text=text,
        projection=projection,
    )
    return asset("在线知识", src), src


def citation(src: Any, quote: str, *, start: int = 0) -> Any:
    return SimpleNamespace(
        file_id=src.file_id,
        source_sha256="a" * 64,
        text_sha256="b" * 64,
        extraction_profile="text/1",
        original_bytes=True,
        start=start,
        end=start + len(quote.encode()),
        locations=(),
        quote=quote,
    )


def online(page: Any, hits: list[Any]) -> OnlineAgentKnowledge:
    retrieval = SimpleNamespace(
        publication=lambda _r: SimpleNamespace(id=uuid4()),
        query=lambda *_a: SimpleNamespace(
            command_id=uuid4(), hits=[SimpleNamespace(citation=c) for c in hits]
        ),
    )
    return OnlineAgentKnowledge(
        SimpleNamespace(),
        retrieval,
        Reader(page),  # type: ignore[arg-type]
    )


def test_normal_publication_hit_is_a_verified_citation_with_a_receipt() -> None:
    page, src = online_asset("报修后两小时内响应。")
    found = online(page, [citation(src, "报修后两小时内响应。")]).search(
        (page.reference,), "响应时间", subject=subject(), trace_id=uuid4()
    )
    assert found.hits[0]["text"] == "报修后两小时内响应。" and found.hits[0]["receipt"]
    assert found.hits[0]["knowledge"] == "在线知识" and found.hits[0]["location"] == "原文"


def test_changed_source_fails_closed() -> None:
    page, src = online_asset("报修后两小时内响应。")
    bad = citation(src, "被篡改的引用")
    with pytest.raises(AgentError, match="knowledge_retrieval_source_changed"):
        online(page, [bad]).search(
            (page.reference,), "响应时间", subject=subject(), trace_id=uuid4()
        )


def test_configured_port_delegates_search() -> None:
    page = asset("设备报修", source("设备报修流程"))
    port = ConfiguredAgentKnowledge(LocalAgentKnowledge(Reader(page)))  # type: ignore[arg-type]
    assert port.search((page.reference,), "设备报修流程", subject=subject(), trace_id=uuid4()).hits


def test_tool_is_offered_only_with_knowledge_and_changes_the_hash() -> None:
    assert [t["name"] for t in fixed_tools(True, True)][-1] == "search_knowledge"
    assert "search_knowledge" not in [t["name"] for t in fixed_tools(True, False)]
    assert tools_hash((), fixed_tools(True, True)) != tools_hash((), fixed_tools(True, False))
    assert "search_knowledge" in KNOWLEDGE_LINE and "不得编造" in KNOWLEDGE_LINE


def worker_with(found: Any, calls: list[dict[str, Any]]) -> DshAgentSessionWorker:
    value = DshAgentSessionWorker.__new__(DshAgentSessionWorker)
    value.attachments = None
    value.knowledge = SimpleNamespace(search=lambda *_a, **_k: found)  # type: ignore[assignment]
    value.repository = SimpleNamespace(add_attachment_call=calls.append)  # type: ignore[assignment]
    return value


def run_tool(worker: DshAgentSessionWorker, args: dict[str, Any]) -> dict[str, Any]:
    state = {"knowledge": (ResourceReference(resource_id=uuid4(), version="1"),)}
    return worker._attachment_tool(
        {"name": "search_knowledge", "args": args, "id": "1"},
        uuid4(),
        uuid4(),
        uuid4(),
        subject(),
        uuid4(),
        state,
    )


def test_tool_result_and_logged_row() -> None:
    calls: list[dict[str, Any]] = []
    hit = {
        "knowledge": "k",
        "version": "1",
        "source": "s",
        "location": "原文",
        "text": "t",
        "receipt": None,
    }
    ok = run_tool(worker_with(SimpleNamespace(hits=(hit,), omitted=1), calls), {"query": "问题"})
    assert ok == {"result": {"hits": [hit], "omitted": 1}}
    empty = run_tool(worker_with(SimpleNamespace(hits=(), omitted=0), calls), {"query": "问题"})
    assert empty == {"result": {"hits": [], "note": "未找到相关原文"}}
    bad = run_tool(worker_with(SimpleNamespace(hits=(), omitted=0), calls), {"q": "x"})
    assert bad == {"error": "session_tool_input_invalid"}
    assert [c["tool_name"] for c in calls] == ["search_knowledge"] * 3
    assert [c["status"] for c in calls] == ["ok", "ok", "error"]


def test_migration_0099_up_down_up_and_down_refuses_retained_calls(database: str) -> None:  # noqa: F811
    import psycopg

    from agent_platform_api.persistence.agent_session_attachment_migrations import (
        AgentSessionAttachmentCallMigrationRunner,
    )
    from agent_platform_api.persistence.agent_session_current_time_migrations import (
        AgentSessionCurrentTimeMigrationRunner,
    )
    from agent_platform_api.persistence.agent_session_search_knowledge_migrations import (
        AgentSessionSearchKnowledgeMigrationRunner,
    )

    with psycopg.connect(database) as connection:
        connection.execute("CREATE SCHEMA IF NOT EXISTS platform_conversation")
        connection.execute(
            "CREATE TABLE platform_conversation.session_runs (id uuid, turn_id uuid, "
            "conversation_id uuid, owner_id uuid, UNIQUE (id, turn_id, conversation_id, owner_id))"
        )
    AgentSessionAttachmentCallMigrationRunner(database).up()
    AgentSessionCurrentTimeMigrationRunner(database).up()
    runner = AgentSessionSearchKnowledgeMigrationRunner(database)
    try:
        runner.up()
        assert runner.is_applied()
        runner.down()
        assert not runner.is_applied()
        runner.up()
        ids = [uuid4() for _ in range(4)]
        with psycopg.connect(database) as connection:
            connection.execute(
                "INSERT INTO platform_conversation.session_runs VALUES (%s,%s,%s,%s)", ids
            )
            connection.execute(
                "INSERT INTO platform_conversation.session_attachment_calls (id,run_id,turn_id,"
                "conversation_id,owner_id,tool_name,input,status,created_at,integrity_hash) "
                "VALUES (%s,%s,%s,%s,%s,'search_knowledge','{}','ok',now(),%s)",
                [uuid4(), *ids, "a" * 64],
            )
        with pytest.raises(psycopg.Error, match="search_knowledge calls retained"):
            runner.down()
    finally:
        with psycopg.connect(database) as connection:
            connection.execute("DROP SCHEMA platform_conversation CASCADE")
