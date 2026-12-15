"""Public-wire multi-source flow with synthetic engine responses; no real provider traffic."""

from collections import Counter
from collections.abc import Callable
from typing import cast
from urllib.parse import parse_qs, urlsplit
from uuid import UUID

import pytest
from test_knowledge_execution_broker import Ledger
from test_knowledge_execution_sources import document

from agent_platform_api.content.execution_domain import (
    ExecutionBudget,
    ExecutionCommand,
    ExecutionError,
    ExecutionState,
    Status,
)
from agent_platform_api.content.execution_processor import (
    NormalKnowledgeProcessor,
    ProcessingReport,
)
from agent_platform_api.content.execution_repository import PostgresKnowledgeExecution
from agent_platform_api.content.execution_sources import SourceMappingError
from agent_platform_api.content.extraction import DocumentText
from agent_platform_api.content_provider.domain import canonical
from agent_platform_api.knowledge_engine.domain import KnowledgeEngineError
from agent_platform_api.knowledge_engine.normal_rc2 import projection_filename
from agent_platform_api.knowledge_engine.rc2_codec import Rc2WireRequest, Rc2WireResponse


class ProcessLedger(Ledger):
    def __init__(self) -> None:
        super().__init__()
        self.current = self.current.model_copy(update={"status": "queued", "revision": 1})
        self.recoveries: dict[UUID, tuple[bytes, bytes]] = {}

    def command(self, identity: UUID) -> ExecutionCommand:
        assert identity == self.request.id
        return self.request

    def transition(
        self,
        identity: UUID,
        revision: int,
        status: Status,
        *,
        diagnostic_code: str | None = None,
        result: dict[str, object] | None = None,
    ) -> ExecutionState:
        assert identity == self.request.id and revision == self.current.revision
        if status in ("completed", "failed") or self.current.status == "unknown":
            for claimed in self.claims:
                value = self.result(claimed)
                if (
                    not value or value[0].disposition == "unknown"
                ) and claimed not in self.recoveries:
                    raise ExecutionError("knowledge_unresolved_dispatch")
        self.current = ExecutionState(
            command_id=identity,
            revision=revision + 1,
            status=status,
            diagnostic_code=diagnostic_code,
            result=result,
            created_at=self.now(),
        )
        return self.current

    def engine_response(self, identity: UUID) -> bytes | None:
        if identity in self.recoveries:
            return self.recoveries[identity][1]
        value = self.result(identity)
        return value[1] if value and value[0].disposition in ("succeeded", "acknowledged") else None

    def recover_engine(self, identity: UUID, observation: bytes, response: bytes) -> bytes:
        self.recoveries[identity] = observation, response
        return response


class Authority:
    allowed = True

    def __init__(self) -> None:
        self.documents = (
            document("问题：谁处理？\n答案：调度人员。"),
            document("处理完成后关闭工单。"),
        )

    def require(self, command: ExecutionCommand, budget: ExecutionBudget) -> None:
        if not self.allowed:
            raise ExecutionError("knowledge_denied")

    def sources(self, command: ExecutionCommand) -> tuple[DocumentText, ...]:
        return self.documents


class Engine:
    def __init__(self, ledger: ProcessLedger, authority: Authority) -> None:
        self.ledger, self.authority = ledger, authority
        self.calls: Counter[str] = Counter()
        self.lose: str | None = None
        self.pending = False
        self.forged = False
        self.absent = False
        self.ambiguous = False
        self.parse_status = "COMPLETED"
        self.document_states: dict[int, str] = {}
        self.document_extras: dict[int, dict[str, object]] = {}
        self.get_lost = False
        self.dataset = {
            "id": "dataset1",
            "name": "knowledge-command-" + str(ledger.request.id),
            "embedding_model": "normal-installed",
            "parser_id": "general",
        }

    def source_row(self, index: int) -> dict[str, object]:
        source = self.authority.documents[index]
        return {
            "id": f"document{index}",
            "name": projection_filename(source.file_id),
            "dataset_id": "dataset1",
            "status": "1",
            "size": source.byte_length,
            "ingestion_status": self.document_states.get(
                index, "RUNNING" if self.pending else self.parse_status
            ),
            "chunk_method": "general",
            "chunk_count": 1,
            **self.document_extras.get(index, {}),
        }

    def send(self, request: Rc2WireRequest, *, current: Callable[[], None]) -> Rc2WireResponse:
        assert self.ledger.depth == 0
        current()
        path, query = request.path.split("?", 1) if "?" in request.path else (request.path, "")
        key = request.method + " " + path
        self.calls[key] += 1
        data: object = None
        if request.method == "POST":
            assert self.ledger.claims
            if path == "/api/v1/datasets":
                data = self.dataset
            elif path.endswith("/documents"):
                index = next(
                    i
                    for i, source in enumerate(self.authority.documents)
                    if projection_filename(source.file_id).encode() in request.body
                )
                data = [self.source_row(index)]
            elif not path.endswith("/chunks"):
                raise AssertionError(request.path)
            if self.lose == key:
                self.lose = None
                raise TimeoutError("synthetic response lost after write")
        else:
            if self.get_lost and path.endswith("/documents"):
                self.get_lost = False
                raise TimeoutError("synthetic read failure")
            params = parse_qs(query)
            if path == "/api/v1/datasets":
                rows = [] if self.absent else [self.dataset] * (2 if self.ambiguous else 1)
                return Rc2WireResponse(
                    200, canonical({"code": 0, "data": rows, "total_datasets": len(rows)})
                )
            if path.endswith("/documents"):
                if "name" in params:
                    index = next(
                        i
                        for i, source in enumerate(self.authority.documents)
                        if projection_filename(source.file_id) == params["name"][0]
                    )
                else:
                    index = int(params["id"][0].removeprefix("document"))
                data = {"total": 1, "docs": [self.source_row(index)]}
            elif path.endswith("/chunks"):
                index = int(path.split("/")[-2].removeprefix("document"))
                data = {
                    "total": 1,
                    "doc": self.source_row(index),
                    "chunks": [
                        {
                            "chunk_id": f"chunk{index}",
                            "content_with_weight": "伪造答案"
                            if self.forged
                            else self.authority.documents[index].text.replace("\n", ""),
                            "available": True,
                        }
                    ],
                }
            else:
                raise AssertionError(urlsplit(request.path))
        return Rc2WireResponse(200, canonical({"code": 0, "data": data}))


class Fixture:
    def __init__(self) -> None:
        self.repo, self.authority = ProcessLedger(), Authority()
        self.engine = Engine(self.repo, self.authority)

    def run(self) -> ExecutionState:
        # Reconstruct coordinator each pass to avoid accidental in-memory progress recovery.
        return NormalKnowledgeProcessor(
            cast(PostgresKnowledgeExecution, self.repo),
            self.authority,
            self.engine,
            tenant_model="normal-installed",
        ).advance(self.repo.request.id)


def test_multi_source_completes_only_after_readback_and_preserves_quotes() -> None:
    f = Fixture()
    f.engine.pending = True
    assert f.run().status == "waiting_engine"
    assert len(f.repo.plans) == 4  # dataset, two uploads, parse; GETs are not dispatch claims.
    f.engine.pending = False
    result = f.run()
    assert result.status == "completed"
    report = ProcessingReport.model_validate(result.result)
    assert len(report.sources) == 2
    assert report.sources[0].citations[0].quote == f.authority.documents[0].text
    assert f.engine.calls["POST /api/v1/datasets"] == 1
    assert f.engine.calls["POST /api/v1/datasets/dataset1/documents"] == 2
    assert f.engine.calls["POST /api/v1/datasets/dataset1/chunks"] == 1
    before = f.engine.calls.copy()
    assert f.run() == result and f.engine.calls == before


@pytest.mark.parametrize(
    "path",
    ["/api/v1/datasets", "/api/v1/datasets/dataset1/documents", "/api/v1/datasets/dataset1/chunks"],
)
def test_lost_write_recovers_exact_original_without_repeating_post(path: str) -> None:
    f = Fixture()
    f.engine.lose = "POST " + path
    with pytest.raises(ExecutionError, match="unknown"):
        f.run()
    assert f.repo.current.status == "unknown"
    result = f.run()
    assert result.status == "completed"
    assert f.engine.calls["POST " + path] == (2 if path.endswith("/documents") else 1)
    assert len(f.repo.recoveries) == 1
    assert any(r.disposition == "unknown" for r, _ in f.repo.results.values())


@pytest.mark.parametrize("condition", ["absent", "ambiguous"])
def test_missing_or_ambiguous_original_never_repeats_create(condition: str) -> None:
    f = Fixture()
    f.engine.lose = "POST /api/v1/datasets"
    with pytest.raises(ExecutionError):
        f.run()
    setattr(f.engine, condition, True)
    with pytest.raises(KnowledgeEngineError, match="unverified"):
        f.run()
    assert f.repo.current.status == "unknown" and f.engine.calls["POST /api/v1/datasets"] == 1


def test_transient_read_failure_reuses_original_writes() -> None:
    f = Fixture()
    f.engine.get_lost = True
    with pytest.raises(TimeoutError):
        f.run()
    assert f.repo.current.status == "waiting_engine"
    assert f.run().status == "completed"
    assert f.engine.calls["POST /api/v1/datasets/dataset1/chunks"] == 1


def test_engine_fabrication_cannot_be_published_as_processed_source() -> None:
    f = Fixture()
    f.engine.forged = True
    with pytest.raises(SourceMappingError):
        f.run()
    assert f.repo.current.status == "waiting_engine" and f.repo.current.result is None


def test_engine_terminal_failure_is_not_success_and_does_not_retry_parse() -> None:
    f = Fixture()
    f.engine.parse_status = "FAILED"
    assert f.run().status == "failed"
    assert f.run().status == "failed"
    assert f.engine.calls["POST /api/v1/datasets/dataset1/chunks"] == 1


def test_current_authority_revocation_prevents_following_readback() -> None:
    f = Fixture()
    f.engine.pending = True
    f.run()
    before = f.engine.calls.copy()
    f.authority.allowed = False
    with pytest.raises(ExecutionError, match="denied"):
        f.run()
    assert f.engine.calls == before


def test_one_failed_document_does_not_release_other_running_embedding_work() -> None:
    f = Fixture()
    f.engine.document_states = {0: "FAILED", 1: "RUNNING"}
    assert f.run().status == "waiting_engine"
    f.engine.document_states[1] = "COMPLETED"
    assert f.run().status == "failed"
    assert f.engine.calls["POST /api/v1/datasets/dataset1/chunks"] == 1


def rejection_fixture():
    import json
    from uuid import uuid4

    from agent_platform_api.content.execution_domain import DispatchPlan, DispatchResult
    from agent_platform_api.content.execution_processor import journal_request
    from agent_platform_api.content_provider.domain import sha

    f = Fixture()
    f.repo.current = f.repo.current.model_copy(update={"status": "running"})
    request = Rc2WireRequest(
        "POST",
        "/api/v1/datasets",
        canonical(
            {
                "name": "knowledge-command-" + str(f.repo.request.id),
                "embedding_model": "x" * 160,
            }
        ),
    )
    raw = journal_request(request)
    plan = DispatchPlan(
        id=uuid4(),
        command_id=f.repo.request.id,
        step="dataset",
        kind="engine",
        request_digest=sha(raw),
        input_bytes=0,
        max_tokens=0,
        max_cost_minor=0,
        created_at=f.repo.now(),
    )
    f.repo.reserve(plan, raw)
    f.repo.claim(plan.id)
    f.repo.finish(
        DispatchResult(dispatch_id=plan.id, disposition="unknown", created_at=f.repo.now()), None
    )
    f.repo.current = f.repo.current.model_copy(update={"status": "unknown"})
    f.repo.dispatch = lambda identity: (plan, raw)
    f.engine.absent = True
    log = (
        f.repo.now().isoformat()
        + "\terror\tapi_server_9380\t"
        + (
            "failed to save dataset, Error 1406 (22001): "
            "Data too long for column 'embd_id' at row 1\t"
        )
        + json.dumps({"name": "knowledge-command-" + str(f.repo.request.id)})
    )
    processor = NormalKnowledgeProcessor(
        cast(PostgresKnowledgeExecution, f.repo),
        f.authority,
        f.engine,
        tenant_model="normal-installed",
    )
    return f, processor, plan, log


def test_explicit_insert_rejection_retains_failure_without_repeating_write():
    f, processor, plan, log = rejection_fixture()
    result = processor.reconcile_dataset_insert_rejection(f.repo.request.id, plan.id, log)
    assert (
        result.status == "failed" and result.diagnostic_code == "knowledge_dataset_insert_rejected"
    )
    assert len(f.repo.recoveries) == 1
    assert f.engine.calls["POST /api/v1/datasets"] == 0
    before = f.engine.calls.copy()
    assert processor.reconcile_dataset_insert_rejection(f.repo.request.id, plan.id, log) == result
    assert f.engine.calls == before


@pytest.mark.parametrize("change", ["foreign_log", "other_error", "present_dataset", "revoked"])
def test_absence_alone_or_other_diagnostic_cannot_resolve_unknown_create(change):
    f, processor, plan, log = rejection_fixture()
    if change == "foreign_log":
        log = log.replace(str(f.repo.request.id), "other-command")
    elif change == "other_error":
        log = log.replace("1406", "2006")
    elif change == "present_dataset":
        f.engine.absent = False
    else:
        f.authority.allowed = False
    with pytest.raises(ExecutionError):
        processor.reconcile_dataset_insert_rejection(f.repo.request.id, plan.id, log)
    assert not f.repo.recoveries and f.repo.current.status == "unknown"
    assert f.engine.calls["POST /api/v1/datasets"] == 0


def test_the_engine_progress_is_shown_while_parsing_and_never_completes_anything() -> None:
    from agent_platform_api.content import progress_board

    f = Fixture()
    f.engine.document_states = {0: "RUNNING", 1: "RUNNING"}
    f.engine.document_extras = {0: {"progress": 0.5}, 1: {"progress": 0.25}}
    assert f.run().status == "waiting_engine"
    shown = progress_board.read(f.repo.current.command_id)
    assert shown == progress_board.Progress(37, "parsing")
    f.engine.document_states = {0: "COMPLETED", 1: "RUNNING"}
    f.engine.document_extras = {1: {"progress": 0.9}}
    assert f.run().status == "waiting_engine"
    assert progress_board.read(f.repo.current.command_id) == progress_board.Progress(95, "parsing")


def test_a_failed_embedding_task_is_failed_with_its_own_reason_and_no_engine_text() -> None:
    from agent_platform_api.content import progress_board

    f = Fixture()
    f.engine.document_states = {0: "RUNNING", 1: "COMPLETED"}
    f.engine.document_extras = {
        0: {"progress": -1, "progress_msg": "Tokenizer: vLLM embeddings API error: 503 SECRET"}
    }
    state = f.run()
    assert state.status == "failed" and state.diagnostic_code == "knowledge_embedding_failed"
    assert progress_board.read(f.repo.current.command_id) == progress_board.Progress(None, "failed")
    assert "SECRET" not in repr(f.repo.current)
