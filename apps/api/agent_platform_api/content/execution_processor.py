"""Restartable normal multi-source processing over public rc2 calls and retained dispatches."""

import json
from base64 import b64decode, b64encode
from collections.abc import Callable
from datetime import datetime
from typing import Protocol, Self
from uuid import UUID, uuid4

from pydantic import Field, model_validator

from agent_platform_api.content_provider.domain import canonical, sha
from agent_platform_api.knowledge_engine.normal_rc2 import DocumentProgress, NormalRc2Codec
from agent_platform_api.knowledge_engine.rc2_codec import (
    Rc2WireCodec,
    Rc2WireRequest,
    Rc2WireResponse,
)
from agent_platform_api.persistence.connection import require_standalone_dispatch

from . import progress_board
from .execution_domain import (
    DispatchPlan,
    DispatchResult,
    ExecutionBudget,
    ExecutionCommand,
    ExecutionError,
    ExecutionState,
    Hash,
    Value,
)
from .execution_repository import PostgresKnowledgeExecution
from .execution_sources import SourceCitation, attribute_chunks
from .extraction import DocumentText


class ProcessedSource(Value):
    file_id: UUID
    source_sha256: Hash
    text_sha256: Hash
    document_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,128}$")
    chunk_ids: tuple[str, ...] = Field(min_length=1, max_length=1000)
    citations: tuple[SourceCitation, ...] = Field(min_length=1, max_length=1000)
    readback_sha256: tuple[Hash, ...] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def exact_citations(self) -> Self:
        if (
            len(set(self.chunk_ids)) != len(self.chunk_ids)
            or len(self.chunk_ids) != len(self.citations)
            or any(
                (c.file_id, c.source_sha256, c.text_sha256)
                != (self.file_id, self.source_sha256, self.text_sha256)
                for c in self.citations
            )
        ):
            raise ValueError("knowledge_report_citation_mismatch")
        return self


class ProcessingReport(Value):
    command_id: UUID
    generation_id: UUID
    source_digest: Hash
    configuration_digest: Hash
    dataset_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,128}$")
    dataset_readback_sha256: Hash
    sources: tuple[ProcessedSource, ...] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def distinct_sources(self) -> Self:
        if len({s.file_id for s in self.sources}) != len(self.sources) or len(
            {s.document_id for s in self.sources}
        ) != len(self.sources):
            raise ValueError("knowledge_report_duplicate_source")
        return self

    def digest(self) -> str:
        return sha(canonical(self.model_dump(mode="json")))


class ProcessingAuthority(Protocol):
    def require(self, command: ExecutionCommand, budget: ExecutionBudget) -> None: ...
    def sources(self, command: ExecutionCommand) -> tuple[DocumentText, ...]: ...


class EngineTransport(Protocol):
    def send(self, request: Rc2WireRequest, *, current: Callable[[], None]) -> Rc2WireResponse: ...


def journal_request(request: Rc2WireRequest) -> bytes:
    """Method/path/format are part of identity, including multipart and an empty body."""
    return canonical(
        {
            "method": request.method,
            "path": request.path,
            "content_type": request.content_type,
            "body_base64": b64encode(request.body).decode("ascii"),
        }
    )


class NormalKnowledgeProcessor:
    def __init__(
        self,
        repository: PostgresKnowledgeExecution,
        authority: ProcessingAuthority,
        transport: EngineTransport,
        *,
        tenant_model: str,
        tenant_model_display: str | None = None,
    ) -> None:
        self.repository, self.authority, self.transport = repository, authority, transport
        self.tenant_model, self.codec = tenant_model, NormalRc2Codec()
        self.tenant_model_display = tenant_model_display

    def _current(self, command: ExecutionCommand, budget: ExecutionBudget) -> None:
        with self.repository.transaction():
            if self.repository.active(command.engine_id) != command:
                raise ExecutionError("knowledge_workload_inactive")
            self.authority.require(command, budget)

    def reconcile_dataset_insert_rejection(
        self, identity: UUID, dispatch_id: UUID, engine_log_line: str
    ) -> ExecutionState:
        """Explicit operator repair for rc2's observed MySQL 1406 insert rejection.

        Not an HTTP command or automatic absence retry. The original server diagnostic and
        a fresh empty exact-name read are both required. No engine write/model call is made.
        """
        require_standalone_dispatch()
        repo = self.repository
        with repo.transaction():
            command = repo.command(identity)
            budget = repo.budget(command.budget_id)
            state = repo.state(identity)
            if (
                state.status == "failed"
                and state.diagnostic_code == "knowledge_dataset_insert_rejected"
            ):
                return state
            self._current(command, budget)
            plan, encoded = repo.dispatch(dispatch_id)
            result = repo.result(dispatch_id)
            if (
                command.kind != "process"
                or state.status != "unknown"
                or (plan.command_id, plan.kind, plan.step) != (identity, "engine", "dataset")
                or not result
                or result[0].disposition != "unknown"
            ):
                raise ExecutionError("knowledge_rejection_unverified")
            try:
                envelope = json.loads(encoded)
                body = json.loads(b64decode(envelope["body_base64"], validate=True))
                parts = engine_log_line.split("\t")
                metadata = json.loads(parts[-1])
                occurred = datetime.fromisoformat(parts[0])
                valid = (
                    len(engine_log_line) <= 4096
                    and len(parts) == 5
                    and parts[1:3] == ["error", "api_server_9380"]
                    and parts[3]
                    == (
                        "failed to save dataset, Error 1406 (22001): "
                        "Data too long for column 'embd_id' at row 1"
                    )
                    and metadata["name"] == body["name"] == "knowledge-command-" + str(identity)
                    and 0 <= (occurred - plan.created_at).total_seconds() <= 60
                    and envelope["method"] == "POST"
                    and envelope["path"] == "/api/v1/datasets"
                    and isinstance(body["embedding_model"], str)
                    and len(body["embedding_model"]) > 128
                    and sha(encoded) == plan.request_digest
                )
            except (ValueError, KeyError, TypeError, IndexError):
                valid = False
            if not valid:
                raise ExecutionError("knowledge_rejection_unverified")
        observed = self._read(command, budget, self.codec.find_dataset(identity))
        try:
            value = json.loads(observed.body)
            empty = (
                observed.status == 200
                and type(value.get("code")) is int
                and value["code"] == 0
                and type(value.get("total_datasets")) is int
                and value["total_datasets"] == 0
                and value.get("data") == []
            )
        except (ValueError, AttributeError):
            empty = False
        if not empty:
            raise ExecutionError("knowledge_rejection_unverified")
        evidence = canonical(
            {
                "kind": "rc2_dataset_insert_rejection/1",
                "engine_log_line": engine_log_line,
                "dataset_readback_base64": b64encode(observed.body).decode(),
            }
        )
        rejection = canonical(
            {
                "kind": "confirmed_engine_rejection/1",
                "dispatch_id": str(dispatch_id),
                "diagnostic_code": "knowledge_dataset_insert_rejected",
            }
        )
        with repo.transaction():
            self._current(command, budget)
            repo.recover_engine(dispatch_id, evidence, rejection)
            state = repo.state(identity)
            return repo.transition(
                identity,
                state.revision,
                "failed",
                diagnostic_code="knowledge_dataset_insert_rejected",
            )

    @staticmethod
    def _show_progress(identity: UUID, observed: tuple[DocumentProgress, ...]) -> None:
        known = [item.percent for item in observed if item.percent is not None]
        if any(item.failure for item in observed):
            progress_board.record(identity, progress_board.Progress(None, "failed"))
            return
        if all(item.status == "COMPLETED" for item in observed):
            stage = "done"
        elif any(item.status == "RUNNING" for item in observed):
            stage = "parsing"
        else:
            stage = "queued"
        total = len(observed)
        percent = sum(known) // total if known and len(known) == total else None
        progress_board.record(identity, progress_board.Progress(percent, stage))

    def _read(
        self, command: ExecutionCommand, budget: ExecutionBudget, request: Rc2WireRequest
    ) -> Rc2WireResponse:
        if request.method != "GET":
            raise ExecutionError("knowledge_readback_method")
        value = self.transport.send(request, current=lambda: self._current(command, budget))
        self._current(command, budget)
        return value

    def _resume(self, command: ExecutionCommand, *, allow_pending: bool = False) -> None:
        state = self.repository.state(command.id)
        if state.status == "unknown":
            # SQL also refuses resumption while another claim (including embedding) is unknown.
            try:
                self.repository.transition(command.id, state.revision, "waiting_engine")
            except ExecutionError as error:
                if not allow_pending or error.code != "knowledge_unresolved_dispatch":
                    raise

    def _write(
        self,
        command: ExecutionCommand,
        budget: ExecutionBudget,
        step: str,
        request: Rc2WireRequest,
        validate: Callable[[Rc2WireResponse], object],
        recover: Callable[[], tuple[bytes, bytes]],
    ) -> Rc2WireResponse:
        repo = self.repository
        encoded = journal_request(request)
        with repo.transaction():
            self._current(command, budget)
            plan = repo.reserve(
                DispatchPlan(
                    id=uuid4(),
                    command_id=command.id,
                    step=step,
                    kind="engine",
                    request_digest=sha(encoded),
                    input_bytes=0,
                    max_tokens=0,
                    max_cost_minor=0,
                    created_at=repo.now(),
                ),
                encoded,
            )
            retained = repo.engine_response(plan.id)
            if retained is not None:
                response = Rc2WireResponse(200, retained)
                validate(response)
                self._resume(command, allow_pending=True)
                return response
            result = repo.result(plan.id)
            claimed = False if result is not None else repo.claim(plan.id)
        if not claimed:
            # No write is repeated. A missing/ambiguous readback keeps the original claim locked.
            observation, recovered = recover()
            response = Rc2WireResponse(200, recovered)
            validate(response)
            with repo.transaction():
                self._current(command, budget)
                repo.recover_engine(plan.id, observation, recovered)
                self._resume(command)
            return response
        try:
            response = self.transport.send(request, current=lambda: self._current(command, budget))
            validate(response)
        except Exception:
            with repo.transaction():
                repo.finish(
                    DispatchResult(
                        dispatch_id=plan.id,
                        disposition="unknown",
                        diagnostic_code="engine_outcome_unknown",
                        created_at=repo.now(),
                    ),
                    None,
                )
                state = repo.state(command.id)
                if state.status in ("running", "waiting_engine"):
                    repo.transition(
                        command.id,
                        state.revision,
                        "unknown",
                        diagnostic_code="engine_outcome_unknown",
                    )
            raise ExecutionError("knowledge_engine_outcome_unknown") from None
        with repo.transaction():
            repo.finish(
                DispatchResult(
                    dispatch_id=plan.id,
                    disposition="acknowledged",
                    response_sha256=sha(response.body),
                    created_at=repo.now(),
                ),
                response.body,
            )
        self._current(command, budget)
        return response

    def advance(self, identity: UUID) -> ExecutionState:
        """One bounded pass, no sleep or automatic parse retry; pending work retains its ID."""
        require_standalone_dispatch()
        repo = self.repository
        with repo.transaction():
            command = repo.command(identity)
            if command.kind != "process":
                raise ExecutionError("knowledge_command_kind")
            budget = repo.budget(command.budget_id)
            self.authority.require(command, budget)
            state = repo.state(identity)
            if state.status in ("completed", "failed"):
                return state
            if state.status == "queued":
                repo.transition(identity, state.revision, "running")
            documents = self.authority.sources(command)
            if not 1 <= len(documents) <= 20 or len({d.file_id for d in documents}) != len(
                documents
            ):
                raise ExecutionError("knowledge_source_context")

        def recover_dataset() -> tuple[bytes, bytes]:
            observed = self._read(command, budget, self.codec.find_dataset(command.id))
            return observed.body, self.codec.recovered_dataset(
                command.id,
                self.tenant_model,
                observed,
                embedding_display=self.tenant_model_display,
            )

        response = self._write(
            command,
            budget,
            "dataset",
            self.codec.create_dataset(command.id, self.tenant_model),
            lambda r: self.codec.dataset_id(command.id, r),
            recover_dataset,
        )
        dataset = self.codec.dataset_id(command.id, response)
        observed_dataset = self._read(command, budget, self.codec.find_dataset(command.id))
        verified_dataset = self.codec.recovered_dataset(
            command.id,
            self.tenant_model,
            observed_dataset,
            embedding_display=self.tenant_model_display,
        )
        if self.codec.dataset_id(command.id, Rc2WireResponse(200, verified_dataset)) != dataset:
            raise ExecutionError("knowledge_engine_dataset_changed")
        document_ids = []
        for source in documents:

            def validate_document(response: Rc2WireResponse, source: DocumentText = source) -> str:
                return self.codec.document_id(dataset, source, response)

            def recover_document(source: DocumentText = source) -> tuple[bytes, bytes]:
                observed = self._read(command, budget, self.codec.find_document(dataset, source))
                return observed.body, self.codec.recovered_document(dataset, source, observed)

            uploaded = self._write(
                command,
                budget,
                "upload:" + source.file_id.hex,
                self.codec.upload_projection(dataset, source),
                validate_document,
                recover_document,
            )
            document_ids.append(self.codec.document_id(dataset, source, uploaded))
        if len(set(document_ids)) != len(document_ids):
            raise ExecutionError("knowledge_engine_duplicate_document")

        def recover_parse() -> tuple[bytes, bytes]:
            observations = []
            for document in document_ids:
                observed = self._read(
                    command, budget, self.codec.document_status(dataset, document)
                )
                status = self.codec.decode_status(dataset, document, observed)
                if status not in (
                    "SCHEDULED",
                    "RUNNING",
                    "COMPLETED",
                    "FAILED",
                    "STOPPING",
                    "STOPPED",
                ):
                    raise ExecutionError("knowledge_original_parse_unverified")
                observations.append(
                    {
                        "document_id": document,
                        "body_base64": b64encode(observed.body).decode("ascii"),
                    }
                )
            return canonical({"observations": observations}), canonical({"code": 0, "data": None})

        self._write(
            command,
            budget,
            "parse",
            Rc2WireCodec().parse(dataset, tuple(document_ids)),
            self.codec.parse_ack,
            recover_parse,
        )
        with repo.transaction():
            state = repo.state(identity)
            if state.status == "running":
                state = repo.transition(identity, state.revision, "waiting_engine")
        observed_documents = tuple(
            self.codec.decode_progress(
                dataset,
                document,
                self._read(command, budget, self.codec.document_status(dataset, document)),
            )
            for document in document_ids
        )
        statuses = tuple(item.status for item in observed_documents)
        self._show_progress(identity, observed_documents)
        if any(status not in ("COMPLETED", "FAILED", "STOPPED") for status in statuses):
            return repo.state(identity)
        if any(status in ("FAILED", "STOPPED") for status in statuses):
            embedding = any(item.failure == "embedding" for item in observed_documents)
            with repo.transaction():
                state = repo.state(identity)
                return repo.transition(
                    identity,
                    state.revision,
                    "failed",
                    diagnostic_code="knowledge_embedding_failed"
                    if embedding
                    else "knowledge_engine_processing_failed",
                )
        sources = []
        for source, document in zip(documents, document_ids, strict=True):
            first = self.codec.decode_chunks(
                dataset,
                document,
                1,
                self._read(command, budget, self.codec.chunks(dataset, document, 1)),
            )
            pages = [first]
            for page in range(2, (first.total + 19) // 20 + 1):
                pages.append(
                    self.codec.decode_chunks(
                        dataset,
                        document,
                        page,
                        self._read(command, budget, self.codec.chunks(dataset, document, page)),
                    )
                )
            ids = tuple(chunk for page in pages for chunk in page.chunk_ids)
            if len(set(ids)) != first.total or any(page.total != first.total for page in pages):
                raise ExecutionError("knowledge_readback_changed")
            coverage = attribute_chunks(
                source, tuple(text for page in pages for text in page.texts)
            )
            if not coverage.complete:
                raise ExecutionError("knowledge_source_coverage_incomplete")
            sources.append(
                ProcessedSource(
                    file_id=source.file_id,
                    source_sha256=source.source_sha256,
                    text_sha256=source.text_sha256,
                    document_id=document,
                    chunk_ids=ids,
                    citations=coverage.citations,
                    readback_sha256=tuple(page.response_sha256 for page in pages),
                )
            )
        report = ProcessingReport(
            command_id=identity,
            generation_id=command.generation_id,
            source_digest=command.source_digest,
            configuration_digest=command.configuration_digest,
            dataset_id=dataset,
            dataset_readback_sha256=sha(observed_dataset.body),
            sources=tuple(sources),
        )
        with repo.transaction():
            self._current(command, budget)
            state = repo.state(identity)
            return repo.transition(
                identity, state.revision, "completed", result=report.model_dump(mode="json")
            )
