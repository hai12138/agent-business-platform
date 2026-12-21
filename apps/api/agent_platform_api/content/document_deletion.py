"""Deleting a document from a knowledge base (CR-KNOWLEDGE-DOCUMENT-DELETE-20261216).

Two parts, in this order. First the deletion fact is recorded: from that moment every retrieval path
leaves the document out (`deleted_files`). Then the document is deleted in the knowledge engine
through one narrow DELETE request; a failure never brings the document back, it stays excluded and
the person can retry explicitly. No automatic retry."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any
from uuid import UUID

from agent_platform_api.analytics.isolation import run_in_clean_thread
from agent_platform_api.authorization.domain import Subject
from agent_platform_api.knowledge_engine.domain import KnowledgeEngineError
from agent_platform_api.knowledge_engine.rc2_codec import Rc2WireRequest, Rc2WireResponse
from agent_platform_api.persistence.connection import platform_connection

from .domain import ContentError
from .service import ContentService

TABLE = "platform_content.document_deletion"
ENGINE_FAILED = "knowledge_engine_delete_failed"
_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")
_GONE = re.compile(r"not found|does not exist|doesn't exist|don't own the document", re.IGNORECASE)

EngineSend = Callable[[Rc2WireRequest, Callable[[], None]], Rc2WireResponse]


def deleted_files(dsn: str, asset_id: UUID) -> frozenset[UUID]:
    """Files of this knowledge base that were deleted; effective at once on every read path."""
    with platform_connection(dsn) as connection:
        present = connection.execute("SELECT to_regclass(%s) IS NOT NULL", (TABLE,)).fetchone()
        if not present or not present[0]:
            return frozenset()
        rows = connection.execute(
            f"SELECT file_id FROM {TABLE} WHERE asset_id=%s", (asset_id,)
        ).fetchall()
    return frozenset(row[0] for row in rows)


def deleted_in(content: Any, asset_id: UUID) -> frozenset[UUID]:
    """The same, for a content service; a store without a database connection has none."""
    dsn = getattr(getattr(content, "repository", None), "dsn", None)
    return deleted_files(dsn, asset_id) if isinstance(dsn, str) and dsn else frozenset()


def documents_in(results: list[Any], file_id: UUID) -> list[tuple[str, str]]:
    """(dataset, document) pairs of one file in the stored processing reports."""
    found: list[tuple[str, str]] = []
    for result in results:
        if not isinstance(result, dict) or not isinstance(result.get("dataset_id"), str):
            continue
        for source in result.get("sources") or ():
            if isinstance(source, dict) and source.get("file_id") == str(file_id):
                pair = (result["dataset_id"], str(source.get("document_id")))
                if pair not in found:
                    found.append(pair)
    return found


def delete_request(dataset_id: str, document_id: str) -> Rc2WireRequest:
    if _ID.fullmatch(dataset_id) is None or _ID.fullmatch(document_id) is None:
        raise KnowledgeEngineError("rc2_wire_request_denied")
    body = json.dumps({"ids": [document_id]}, separators=(",", ":")).encode()
    return Rc2WireRequest("DELETE", f"/api/v1/datasets/{dataset_id}/documents", body)


def engine_outcome(response: Rc2WireResponse) -> str:
    """'deleted' (also when the engine says the document is already gone) or an error code."""
    try:
        parsed = json.loads(response.body.decode("utf-8"))
    except (UnicodeError, ValueError):
        return ENGINE_FAILED
    if not isinstance(parsed, dict) or type(parsed.get("code")) is not int:
        return ENGINE_FAILED
    if parsed["code"] == 0:
        return "deleted"
    message = parsed.get("message")
    if isinstance(message, str) and "document" in message.lower() and _GONE.search(message):
        return "deleted"
    return ENGINE_FAILED


class DocumentDeletionService:
    def __init__(
        self,
        content: ContentService,
        send: EngineSend,
        stop_processing: Callable[[UUID, Subject], Any] | None = None,
    ) -> None:
        self.content, self.send, self.stop_processing = content, send, stop_processing
        self.dsn = content.repository.dsn

    # -- authority -------------------------------------------------------------------------
    def _authorize(self, asset_id: UUID, actor: Subject, trace: UUID) -> Any:
        with self.content.repository.transaction():
            self.content.human(actor)
            record = self.content.repository.asset(asset_id)
            self.content.require(
                actor, "knowledge_asset", "update", asset_id, record.environment, trace
            )
            return record

    # -- operations ------------------------------------------------------------------------
    def delete(self, asset_id: UUID, file_id: UUID, actor: Subject, trace: UUID) -> dict[str, Any]:
        record = self._authorize(asset_id, actor, trace)
        label = next((s.label for s in record.sources if s.file_id == file_id), None)
        with platform_connection(self.dsn) as connection:
            known = connection.execute(
                f"SELECT 1 FROM {TABLE} WHERE asset_id=%s AND file_id=%s", (asset_id, file_id)
            ).fetchone()
        if known is None:
            if label is None:
                raise ContentError("knowledge_document_not_found", 404)
            self._record(asset_id, file_id, label, actor, trace)
        if self.stop_processing is not None:
            try:  # a run that is still processing is stopped (stopped_by_user), never published
                self.stop_processing(asset_id, actor)
            except Exception:  # noqa: BLE001 - the deletion itself must not depend on it
                pass
        return self._engine_delete(asset_id, file_id, actor, trace)

    def retry(self, asset_id: UUID, file_id: UUID, actor: Subject, trace: UUID) -> dict[str, Any]:
        self._authorize(asset_id, actor, trace)
        state = self.state(asset_id, file_id)
        if state is None:
            raise ContentError("knowledge_document_not_found", 404)
        if state["engine_state"] == "deleted":
            return state
        return self._engine_delete(asset_id, file_id, actor, trace)

    def states(self, asset_id: UUID, actor: Subject, trace: UUID) -> list[dict[str, Any]]:
        with self.content.repository.transaction():
            self.content.human(actor)
            record = self.content.repository.asset(asset_id)
            self.content.require(
                actor, "knowledge_asset", "read", asset_id, record.environment, trace
            )
        with platform_connection(self.dsn) as connection:
            rows = connection.execute(
                "SELECT file_id,label,engine_state,engine_code,attempts "
                f"FROM {TABLE} WHERE asset_id=%s ORDER BY requested_at",
                (asset_id,),
            ).fetchall()
        return [_view(asset_id, row) for row in rows]

    def state(self, asset_id: UUID, file_id: UUID) -> dict[str, Any] | None:
        with platform_connection(self.dsn) as connection:
            row = connection.execute(
                "SELECT file_id,label,engine_state,engine_code,attempts "
                f"FROM {TABLE} WHERE asset_id=%s AND file_id=%s",
                (asset_id, file_id),
            ).fetchone()
        return None if row is None else _view(asset_id, row)

    # -- storage ---------------------------------------------------------------------------
    def _record(
        self, asset_id: UUID, file_id: UUID, label: str, actor: Subject, trace: UUID
    ) -> None:
        with self.content.repository.transaction(), platform_connection(self.dsn) as connection:
            connection.execute(
                f"INSERT INTO {TABLE} (asset_id,file_id,label,requested_by,trace_id) "
                "VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                (asset_id, file_id, label[:500] or "document", actor.id, trace),
            )
            self.content.repository.event(
                "knowledge_document.delete", asset_id, actor.id, trace, {"file_id": str(file_id)}
            )

    def _mark(
        self,
        asset_id: UUID,
        file_id: UUID,
        state: str,
        code: str | None,
        actor: Subject,
        trace: UUID,
    ) -> None:
        with self.content.repository.transaction(), platform_connection(self.dsn) as connection:
            connection.execute(
                f"UPDATE {TABLE} SET engine_state=%s,engine_code=%s,engine_at=clock_timestamp(),"
                "attempts=attempts+1 WHERE asset_id=%s AND file_id=%s",
                (state, code, asset_id, file_id),
            )
            self.content.repository.event(
                "knowledge_document.engine_delete",
                asset_id,
                actor.id,
                trace,
                {"file_id": str(file_id), "outcome": state},
            )

    def engine_documents(self, asset_id: UUID, file_id: UUID) -> list[tuple[str, str]]:
        """(dataset, document) of every completed processing run that indexed this file."""
        with platform_connection(self.dsn) as connection:
            rows = connection.execute(
                "SELECT s.payload->'result' FROM platform_knowledge_execution.command c "
                "JOIN platform_knowledge_execution.state s "
                "ON s.command_id=c.id AND s.revision=c.revision "
                "WHERE c.asset_id=%s AND c.payload->>'kind'='process' AND c.status='completed' "
                "ORDER BY c.id",
                (asset_id,),
            ).fetchall()
        return documents_in([row[0] for row in rows], file_id)

    def _engine_delete(
        self, asset_id: UUID, file_id: UUID, actor: Subject, trace: UUID
    ) -> dict[str, Any]:
        outcome, code = "deleted", None
        try:
            documents = self.engine_documents(asset_id, file_id)
            for dataset, document in documents:
                # The deletion fact is checked here, in the request; the one engine call then runs
                # in a clean thread, because the transport refuses an ambient request transaction.
                self._current(asset_id, file_id)
                result = engine_outcome(
                    run_in_clean_thread(self.send, delete_request(dataset, document), _checked)
                )
                if result != "deleted":
                    outcome, code = "failed", result
                    break
        except KnowledgeEngineError:
            outcome, code = "failed", ENGINE_FAILED
        except Exception:  # noqa: BLE001 - recorded as a failed delete, retried by the person
            outcome, code = "failed", ENGINE_FAILED
        self._mark(asset_id, file_id, outcome, code, actor, trace)
        state = self.state(asset_id, file_id)
        assert state is not None
        return state

    def _current(self, asset_id: UUID, file_id: UUID) -> None:
        if self.state(asset_id, file_id) is None:
            raise KnowledgeEngineError("knowledge_document_deletion_unrecorded")


def _checked() -> None:
    """The deletion was confirmed recorded just before the dispatch."""


def _view(asset_id: UUID, row: Any) -> dict[str, Any]:
    return {
        "asset_id": str(asset_id),
        "file_id": str(row[0]),
        "label": row[1],
        "engine_state": row[2],
        "engine_code": row[3],
        "attempts": row[4],
    }
