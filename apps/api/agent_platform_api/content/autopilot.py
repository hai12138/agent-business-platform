"""Automatic knowledge processing (CR-KNOWLEDGE-SIMPLIFY-20261207): after a source change the
platform captures the processing generation with the asset's configuration, starts processing
without a budget, and publishes the result when processing completes. It runs the existing
normal-path services as the person who requested it; no step is skipped, none needs a click."""

from __future__ import annotations

import logging
import threading
from typing import Any
from uuid import UUID, uuid4

import psycopg

from agent_platform_api.authorization.domain import Subject, SubjectKind

from . import progress_board
from .configuration import CaptureConfiguredGeneration
from .execution_publication import PublishKnowledge
from .execution_service import StartKnowledgeCommand

logger = logging.getLogger(__name__)

STOPPED = "stopped_by_user"
DONE = ("completed",)
FAILED = ("failed",)


class KnowledgeAutopilot:
    def __init__(self, dsn: str, configurations: Any, execution: Any, publications: Any) -> None:
        self._dsn = dsn
        self.configurations, self.execution, self.publications = (
            configurations,
            execution,
            publications,
        )

    def _configurations(self) -> Any:
        found = self.configurations() if callable(self.configurations) else self.configurations
        if found is None:
            raise RuntimeError("knowledge_configuration_unavailable")
        return found

    def authorize(self, asset_id: UUID, actor: Subject) -> None:
        """The person may read the asset's processing configuration (same check as the page)."""
        self._configurations().options(asset_id, actor, uuid4())

    def request(self, asset_id: UUID, actor: Subject) -> dict[str, Any]:
        """Capture + start for the asset's current source revision (idempotent per revision)."""
        configurations = self._configurations()
        revision, choices = configurations.options(asset_id, actor, uuid4())
        existing = self._row(asset_id, revision)
        if existing is not None and existing["state"] in ("processing", "published"):
            return existing
        if existing is not None:  # a new run replaces the failed one: nothing of it may linger
            self._release(existing["command_id"], existing["error_code"] or "run_replaced")
        if not choices:
            return self._save(
                asset_id, revision, actor.id, state="failed", error="no_configuration"
            )
        generation = configurations.capture(
            asset_id,
            CaptureConfiguredGeneration(
                expected_revision=revision,
                configuration=choices[0].reference(),
                idempotency_key=uuid4(),
            ),
            actor,
            uuid4(),
        )
        receipt = self.execution.start(
            asset_id,
            StartKnowledgeCommand(
                generation_id=generation.id, kind="process", idempotency_key=uuid4()
            ),
            actor,
            uuid4(),
        )
        return self._save(
            asset_id, revision, actor.id, state="processing",
            generation=generation.id, command=receipt.command.id,
        )  # fmt: skip

    def stop(self, asset_id: UUID, actor: Subject) -> dict[str, Any] | None:
        """终止处理: the platform stops waiting for and publishing this run. It is recorded as a
        failed run coded `stopped_by_user`, so 重新处理 starts a fresh one. The engine is not told:
        what it already accepted may still finish, and its result is never published."""
        self.authorize(asset_id, actor)
        row = self.latest(asset_id)
        if row is None or row["state"] != "processing":
            return row
        saved = self._save(
            asset_id, row["source_revision"], actor.id, state="failed", error=STOPPED,
            generation=row["generation_id"], command=row["command_id"],
        )  # fmt: skip
        self._release(row["command_id"], STOPPED)
        return saved

    def _release(self, command: UUID | None, code: str) -> None:
        """A command nobody waits for any more must not hold the engine lane or run later.

        It is recorded as abandoned (which lets the command guard accept a lost dispatch outcome as
        given up on, nothing about the dispatch is rewritten) and marked failed with the code. Its
        result is never published."""
        repo = getattr(self.execution, "repository", None)
        if command is None or repo is None:
            return
        try:
            with repo.transaction():
                state = repo.state(command)
                if state.status in ("completed", "failed"):
                    return
                repo.abandon(command, code)
                repo.transition(command, state.revision, "failed", diagnostic_code=code)
        except Exception as error:  # noqa: BLE001 - retried on the next tick
            logger.warning("knowledge command release failed: %s", type(error).__name__)

    def _unreleased(self) -> list[tuple[UUID, str]]:
        """Commands of failed or stopped runs that are not finished yet."""
        with psycopg.connect(self._dsn) as c:
            present = c.execute(
                "SELECT to_regclass('platform_content.abandoned_knowledge_command') IS NOT NULL"
            ).fetchone()
            if not present or not present[0]:
                return []
            rows = c.execute(
                "SELECT ap.command_id, COALESCE(ap.error_code, 'run_failed')"
                " FROM platform_content.auto_process ap"
                " JOIN platform_knowledge_execution.command k ON k.id = ap.command_id"
                " WHERE ap.state = 'failed' AND k.status NOT IN ('completed', 'failed') LIMIT 50"
            ).fetchall()
        return [(row[0], row[1]) for row in rows]

    def waiting(self, row: dict[str, Any]) -> str | None:
        """'queued' (next in line) or 'lane_busy' (another document is being processed)."""
        repo = getattr(self.execution, "repository", None)
        if repo is None or row["state"] != "processing" or not row["command_id"]:
            return None
        try:
            with repo.transaction():
                state = repo.state(row["command_id"])
                if state.status != "queued":
                    return None
                active = repo.active(repo.command(row["command_id"]).engine_id)
                return (
                    "lane_busy"
                    if active is not None and active.id != row["command_id"]
                    else "queued"
                )
        except Exception:  # noqa: BLE001 - advisory
            return None

    def tick(self) -> int:
        """Publish completed processing; record failures. Returns rows advanced."""
        advanced = 0
        try:  # self-heal: stopped / failed runs never keep a command that could block or run later
            for command, code in self._unreleased():
                self._release(command, code)
        except Exception as error:  # noqa: BLE001 - advisory, retried next tick
            logger.warning("knowledge lane release scan failed: %s", type(error).__name__)
        for row in self._open():
            actor = Subject(row["actor_id"], SubjectKind.HUMAN)
            asset, command = row["asset_id"], row["command_id"]
            try:
                engine_state = self.execution.read(asset, command, actor, uuid4()).state
                status = engine_state.status
                if status == "unknown":
                    # The outcome of the engine or embedding call was lost: the run is over, the
                    # lane is freed and the person decides (重新处理). Never published.
                    code = engine_state.diagnostic_code or "knowledge_execution_unknown"
                    self._save(
                        asset, row["source_revision"], actor.id, state="failed", error=code,
                        generation=row["generation_id"], command=command,
                    )  # fmt: skip
                    self._release(command, code)
                    advanced += 1
                    continue
                if status in FAILED:
                    self._save(asset, row["source_revision"], actor.id, state="failed",
                               error=engine_state.diagnostic_code or "processing_failed",
                               generation=row["generation_id"], command=command)  # fmt: skip
                    advanced += 1
                    continue
                if status not in DONE:
                    continue
                with self.publications.repository.transaction():
                    report = self.publications.report(
                        command, actor, uuid4(), publish=False, read_only=True
                    )
                published = self.publications.publish(
                    asset,
                    PublishKnowledge(
                        command_id=command,
                        report_digest=report.digest(),
                        expected_revision=row["source_revision"],
                        idempotency_key=uuid4(),
                    ),
                    actor,
                    uuid4(),
                )
                self._save(asset, row["source_revision"], actor.id, state="published",
                           generation=row["generation_id"], command=command,
                           publication=published.id)  # fmt: skip
                advanced += 1
            except Exception as error:  # noqa: BLE001 - recorded, retried by the person
                code = str(getattr(error, "code", None) or type(error).__name__)[:120]
                logger.warning("knowledge auto-process failed for %s: %s", asset, code)
                self._save(asset, row["source_revision"], actor.id, state="failed", error=code,
                           generation=row["generation_id"], command=command)  # fmt: skip
                advanced += 1
        return advanced

    # -- storage ---------------------------------------------------------------------------
    def _row(self, asset_id: UUID, revision: int) -> dict[str, Any] | None:
        with psycopg.connect(self._dsn) as c:
            row = c.execute(
                "SELECT asset_id, source_revision, actor_id, generation_id, command_id,"
                " publication_id, state, error_code FROM platform_content.auto_process"
                " WHERE asset_id = %s AND source_revision = %s",
                (asset_id, revision),
            ).fetchone()
        return None if row is None else _as_dict(row)

    def latest(self, asset_id: UUID) -> dict[str, Any] | None:
        with psycopg.connect(self._dsn) as c:
            row = c.execute(
                "SELECT asset_id, source_revision, actor_id, generation_id, command_id,"
                " publication_id, state, error_code FROM platform_content.auto_process"
                " WHERE asset_id = %s ORDER BY source_revision DESC LIMIT 1",
                (asset_id,),
            ).fetchone()
        shown = with_progress(None if row is None else _as_dict(row))
        if shown is not None:
            shown = {**shown, "queue": self.waiting(shown)}
        return shown

    def _open(self) -> list[dict[str, Any]]:
        with psycopg.connect(self._dsn) as c:
            rows = c.execute(
                "SELECT asset_id, source_revision, actor_id, generation_id, command_id,"
                " publication_id, state, error_code FROM platform_content.auto_process"
                " WHERE state = 'processing' ORDER BY updated_at LIMIT 20"
            ).fetchall()
        return [_as_dict(r) for r in rows]

    def _save(
        self,
        asset_id: UUID,
        revision: int,
        actor: UUID,
        *,
        state: str,
        error: str | None = None,
        generation: UUID | None = None,
        command: UUID | None = None,
        publication: UUID | None = None,
    ) -> dict[str, Any]:
        with psycopg.connect(self._dsn) as c:
            c.execute(
                "INSERT INTO platform_content.auto_process (asset_id, source_revision, actor_id,"
                " generation_id, command_id, publication_id, state, error_code)"
                " VALUES (%s,%s,%s,%s,%s,%s,%s,%s)"
                " ON CONFLICT (asset_id, source_revision) DO UPDATE"
                " SET actor_id = EXCLUDED.actor_id, generation_id = EXCLUDED.generation_id,"
                " command_id = EXCLUDED.command_id, publication_id = EXCLUDED.publication_id,"
                " state = EXCLUDED.state, error_code = EXCLUDED.error_code,"
                " attempts = platform_content.auto_process.attempts + 1, updated_at = now()",
                (asset_id, revision, actor, generation, command, publication, state, error),
            )
        return {
            "asset_id": asset_id, "source_revision": revision, "actor_id": actor,
            "generation_id": generation, "command_id": command, "publication_id": publication,
            "state": state, "error_code": error,
        }  # fmt: skip


def with_progress(row: dict[str, Any] | None) -> dict[str, Any] | None:
    """A processing row carries the engine progress last seen (telemetry, may be absent)."""
    if row is None or row["state"] != "processing" or not row["command_id"]:
        return row
    shown = progress_board.read(row["command_id"])
    return {
        **row,
        "progress": None if shown is None else {"percent": shown.percent, "stage": shown.stage},
    }


def _as_dict(row: Any) -> dict[str, Any]:
    keys = (
        "asset_id", "source_revision", "actor_id", "generation_id", "command_id",
        "publication_id", "state", "error_code",
    )  # fmt: skip
    return dict(zip(keys, row, strict=True))


class _Ticker:
    def __init__(self, autopilot: KnowledgeAutopilot, seconds: float) -> None:
        self._autopilot, self._seconds = autopilot, seconds
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(
                target=self._run, name="knowledge-autopilot", daemon=True
            )
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        while not self._stop.wait(self._seconds):
            try:
                self._autopilot.tick()
            except Exception as error:  # noqa: BLE001 - the loop must survive one bad tick
                logger.warning("knowledge auto-process tick failed: %s", type(error).__name__)


def start_ticker(autopilot: KnowledgeAutopilot, seconds: float = 5.0) -> _Ticker:
    """A daemon thread outside any request transaction; started and stopped with the app."""
    return _Ticker(autopilot, seconds)
