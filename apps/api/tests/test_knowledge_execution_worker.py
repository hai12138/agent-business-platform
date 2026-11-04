from unittest.mock import Mock

from test_knowledge_execution_processor import Fixture

from agent_platform_api.content.execution_domain import ExecutionError
from agent_platform_api.content.execution_processor import NormalKnowledgeProcessor
from agent_platform_api.content.execution_worker import NormalKnowledgeWorker


def fixture():
    f = Fixture()
    repo = f.repo
    f.service = NormalKnowledgeProcessor(
        repo, f.authority, f.engine, tenant_model="normal-installed"
    )
    repo.next_queued = lambda engine: repo.request if repo.current.status == "queued" else None
    repo.active = lambda engine: (
        repo.request if repo.current.status in ("running", "waiting_engine", "unknown") else None
    )
    retrieval = Mock()
    retrieval.execution = f.service
    worker = NormalKnowledgeWorker(f.service, retrieval, repo.request.engine_id)
    return f, worker


def test_startup_tick_finds_committed_command_and_recreated_worker_finishes_pending():
    f, worker = fixture()
    f.engine.pending = True
    assert worker.tick()
    assert f.repo.current.status == "waiting_engine"
    f.engine.pending = False
    recreated = NormalKnowledgeWorker(f.service, worker.retrieval, f.repo.request.engine_id)
    assert recreated.tick()
    assert f.repo.current.status == "completed"
    assert not recreated.tick()
    assert f.engine.calls["POST /api/v1/datasets"] == 1


def test_unknown_write_waits_for_explicit_original_resume_and_does_not_resend():
    f, worker = fixture()
    f.engine.lose = "POST /api/v1/datasets"
    worker.tick()
    assert f.repo.current.status == "unknown"
    before = f.engine.calls.copy()
    assert not worker.tick()
    assert f.engine.calls == before
    worker.launch(f.repo.request.id)
    worker.tick()
    assert f.repo.current.status == "completed"
    assert f.engine.calls["POST /api/v1/datasets"] == 1


def test_uncommitted_launch_cannot_dispatch_without_a_durable_command():
    f, worker = fixture()
    f.repo.next_queued = lambda engine: None
    worker.launch(f.repo.request.id)
    assert not worker.tick()
    assert not f.engine.calls


def test_queued_current_authority_loss_fails_before_any_network_call():
    f, worker = fixture()
    f.authority.allowed = False
    worker.tick()
    assert f.repo.current.status == "failed" and not f.engine.calls


def test_busy_engine_keeps_queued_request_for_later():
    f, worker = fixture()
    f.service.advance = Mock(side_effect=ExecutionError("knowledge_engine_busy"))
    worker.tick()
    assert f.repo.current.status == "queued"


def test_raw_exception_is_not_retained_as_user_diagnostic():
    f, worker = fixture()
    f.service.advance = Mock(side_effect=RuntimeError("private payload"))
    worker.tick()
    assert f.repo.current.diagnostic_code == "knowledge_execution_unverified"


def test_engine_query_unknown_is_not_automatically_repeated():
    f, worker = fixture()
    f.repo.request = f.repo.request.model_copy(update={"kind": "retrieve"})
    worker.retrieval.advance.side_effect = ExecutionError("knowledge_original_query_unknown")
    f.repo.current = f.repo.current.model_copy(update={"status": "running"})
    worker.tick()
    assert f.repo.current.status == "unknown"
    assert not worker.tick()
    worker.retrieval.advance.assert_called_once()
