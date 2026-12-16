# ruff: noqa: E501
"""One unknown or stopped knowledge command never blocks the single engine lane for good."""

from __future__ import annotations

import hashlib
import json
import sys
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest
from test_access_postgres import DSN

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.content.autopilot import KnowledgeAutopilot
from agent_platform_api.content.execution_repository import PostgresKnowledgeExecution
from agent_platform_api.content.execution_worker import NormalKnowledgeWorker

ROOT = Path(__file__).resolve().parents[3]
SCHEMA = "platform_knowledge_execution"
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture(scope="module")
def database() -> Iterator[str]:
    assert DSN is not None
    name = "abp_lane_" + uuid4().hex[:8]
    dsn = DSN.rsplit("/", 1)[0] + "/" + name
    with psycopg.connect(DSN, autocommit=True) as admin:
        admin.execute(f'CREATE DATABASE "{name}"')
    sys.path.insert(0, str(ROOT))
    try:
        from tools.deploy.migrate import migrate

        migrate(dsn, out=lambda _line: None)
        yield dsn
    finally:
        with psycopg.connect(DSN, autocommit=True) as admin:
            admin.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


class Lane:
    """Rows are seeded the way the server's history left them (triggers off), then driven by real code."""

    def __init__(self, dsn: str) -> None:
        self.dsn, self.engine, self.asset = dsn, uuid4(), uuid4()
        self.actor = Subject(uuid4(), SubjectKind.HUMAN)
        self.repo = PostgresKnowledgeExecution(dsn)
        self.advanced: list[UUID] = []
        self.clock = datetime(2026, 12, 15, 2, 0, tzinfo=UTC)
        process = SimpleNamespace(
            repository=self.repo, advance=lambda identity: self.advanced.append(identity)
        )
        retrieval = SimpleNamespace(
            execution=process, advance=lambda identity: self.advanced.append(identity)
        )
        self.worker = NormalKnowledgeWorker(process, retrieval, self.engine)  # type: ignore[arg-type]
        self.pilot = KnowledgeAutopilot(
            dsn,
            None,
            SimpleNamespace(
                repository=self.repo,
                read=lambda a, c, actor, t: SimpleNamespace(state=self.repo.state(c)),
            ),
            None,
        )

    def _seed(self, statements: list[tuple[str, tuple[Any, ...]]]) -> None:
        with psycopg.connect(self.dsn) as c:
            c.execute("SET session_replication_role = replica")
            for sql, params in statements:
                c.execute(sql, params)

    def command(
        self, history: list[tuple[str, str | None]], *, dispatch_unknown: bool = False
    ) -> UUID:
        identity, generation, budget, key = uuid4(), uuid4(), uuid4(), uuid4()
        self.clock += timedelta(minutes=1)
        payload = {
            "id": str(identity), "actor_id": str(self.actor.id), "asset_id": str(self.asset),
            "source_revision": 1, "generation_id": str(generation), "source_digest": "a" * 64,
            "configuration_digest": "b" * 64, "budget_id": str(budget), "kind": "process",
            "engine_id": str(self.engine), "idempotency_key": str(key), "trace_id": str(uuid4()),
            "created_at": self.clock.isoformat(), "limit": 5,
        }  # fmt: skip
        status = history[-1][0]
        rows: list[tuple[str, tuple[Any, ...]]] = [
            (
                f"INSERT INTO {SCHEMA}.command (id,actor_id,asset_id,generation_id,budget_id,engine_id,idempotency_key,payload,status,revision,event_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    identity,
                    self.actor.id,
                    self.asset,
                    generation,
                    budget,
                    self.engine,
                    key,
                    json.dumps(payload),
                    status,
                    len(history),
                    uuid4(),
                ),
            )
        ]
        for revision, (state, diagnostic) in enumerate(history, start=1):
            value = {
                "command_id": str(identity),
                "revision": revision,
                "status": state,
                "diagnostic_code": diagnostic,
                "result": None,
                "created_at": self.clock.isoformat(),
            }
            rows.append(
                (
                    f"INSERT INTO {SCHEMA}.state (command_id,revision,payload,event_id) VALUES (%s,%s,%s,%s)",
                    (identity, revision, json.dumps(value), uuid4()),
                )
            )
        if dispatch_unknown:
            dispatch, body = uuid4(), b"embedding request"
            digest = hashlib.sha256(body).hexdigest()
            dispatch_payload = {
                "id": str(dispatch),
                "command_id": str(identity),
                "step": "embed:1",
                "kind": "embedding",
                "request_digest": digest,
                "input_bytes": 17,
                "max_tokens": 10,
                "max_cost_minor": 1,
                "created_at": self.clock.isoformat(),
            }
            rows += [
                (
                    f"INSERT INTO {SCHEMA}.dispatch (id,command_id,step,kind,request_digest,payload,request_body,event_id) VALUES (%s,%s,'embed:1','embedding',%s,%s,%s,%s)",
                    (dispatch, identity, digest, json.dumps(dispatch_payload), body, uuid4()),
                ),
                (
                    f"INSERT INTO {SCHEMA}.claim (dispatch_id,event_id) VALUES (%s,%s)",
                    (dispatch, uuid4()),
                ),
                (
                    f"INSERT INTO {SCHEMA}.result (dispatch_id,payload,response_body,event_id) VALUES (%s,%s,NULL,%s)",
                    (
                        dispatch,
                        json.dumps(
                            {
                                "dispatch_id": str(dispatch),
                                "disposition": "unknown",
                                "created_at": self.clock.isoformat(),
                            }
                        ),
                        uuid4(),
                    ),
                ),
            ]
        self._seed(rows)
        return identity

    def run(self, command: UUID, revision: int, state: str, error: str | None = None) -> None:
        self._seed([
            ("INSERT INTO platform_content.auto_process (asset_id,source_revision,actor_id,command_id,state,error_code) VALUES (%s,%s,%s,%s,%s,%s)", (self.asset, revision, self.actor.id, command, state, error)),
        ])  # fmt: skip

    def status(self, command: UUID) -> tuple[str, str | None]:
        state = self.repo.state(command)
        return state.status, state.diagnostic_code

    def run_state(self, revision: int) -> tuple[str, str | None]:
        with psycopg.connect(self.dsn) as c:
            row = c.execute(
                "SELECT state,error_code FROM platform_content.auto_process WHERE asset_id=%s AND source_revision=%s",
                (self.asset, revision),
            ).fetchone()
        assert row is not None
        return row[0], row[1]


@pytest.fixture
def lane(database: str) -> Lane:
    return Lane(database)


UNKNOWN_HISTORY = [
    ("queued", None),
    ("running", None),
    ("waiting_engine", None),
    ("unknown", "embedding_outcome_unknown"),
]


def test_one_unknown_command_blocks_the_lane_before_the_fix_condition_is_resolved(
    lane: Lane,
) -> None:
    blocker = lane.command(UNKNOWN_HISTORY, dispatch_unknown=True)
    lane.command([("queued", None)])
    assert lane.repo.active(lane.engine).id == blocker  # type: ignore[union-attr]
    assert lane.worker.tick() is False and lane.advanced == []


def test_the_server_state_heals_on_the_first_tick_and_the_queued_command_proceeds(
    lane: Lane,
) -> None:
    unknown = lane.command(UNKNOWN_HISTORY, dispatch_unknown=True)
    stopped_3, stopped_4 = lane.command([("queued", None)]), lane.command([("queued", None)])
    waiting = lane.command([("queued", None)])
    lane.run(unknown, 2, "processing")
    lane.run(stopped_3, 3, "failed", "stopped_by_user")
    lane.run(stopped_4, 4, "failed", "stopped_by_user")
    lane.run(waiting, 6, "processing")
    assert lane.worker.tick() is False and lane.advanced == []

    assert lane.pilot.tick() == 1  # only the unknown run advances
    assert lane.run_state(2) == ("failed", "embedding_outcome_unknown")
    assert lane.status(unknown) == ("failed", "embedding_outcome_unknown")
    assert lane.status(stopped_3) == ("failed", "stopped_by_user") and lane.status(stopped_4) == (
        "failed",
        "stopped_by_user",
    )
    assert lane.status(waiting) == ("queued", None) and lane.run_state(6)[0] == "processing"
    assert lane.repo.active(lane.engine) is None

    assert lane.worker.tick() is True
    assert lane.advanced == [waiting]  # not the stopped ones, which are failed now


def test_stopping_a_run_fails_its_queued_command_and_frees_a_running_one(lane: Lane) -> None:
    queued = lane.command([("queued", None)])
    running = lane.command(
        [("queued", None), ("running", None), ("waiting_engine", None)], dispatch_unknown=True
    )
    lane.run(queued, 1, "processing")
    lane.run(running, 2, "processing")
    stopped = KnowledgeAutopilot(
        lane.dsn, SimpleNamespace(options=lambda *a: None), lane.pilot.execution, None
    )
    stopped.configurations = SimpleNamespace(options=lambda *a: (1, []))
    assert stopped.stop(lane.asset, lane.actor)["state"] == "failed"  # type: ignore[index]
    # `latest` is the newest revision, the running one
    assert (
        lane.status(running) == ("failed", "stopped_by_user")
        and lane.repo.active(lane.engine) is None
    )
    assert lane.run_state(2) == ("failed", "stopped_by_user")
    lane.pilot.tick()  # the older, still processing run is untouched; the stopped one's leftovers stay failed
    assert lane.status(running)[0] == "failed"


def test_a_stopped_run_whose_command_is_still_queued_never_runs_later(lane: Lane) -> None:
    command = lane.command([("queued", None)])
    lane.run(command, 3, "failed", "stopped_by_user")
    assert lane.worker.tick() is True and lane.advanced == [
        command
    ]  # before the release it would have run
    fresh = Lane(lane.dsn)
    command = fresh.command([("queued", None)])
    fresh.run(command, 3, "failed", "stopped_by_user")
    fresh.pilot.tick()
    assert fresh.status(command) == ("failed", "stopped_by_user")
    assert fresh.worker.tick() is False and fresh.advanced == []


def test_a_new_run_replacing_a_failed_one_releases_the_old_command(lane: Lane) -> None:
    old = lane.command(UNKNOWN_HISTORY, dispatch_unknown=True)
    lane.run(old, 5, "failed", "embedding_outcome_unknown")
    lane.pilot._release(old, "run_replaced")
    assert lane.status(old)[0] == "failed" and lane.repo.active(lane.engine) is None


def test_the_command_guard_still_refuses_to_fail_an_unresolved_command_nobody_gave_up_on(
    lane: Lane,
) -> None:
    unknown = lane.command(UNKNOWN_HISTORY, dispatch_unknown=True)
    state = lane.repo.state(unknown)
    with pytest.raises(Exception, match="knowledge_unresolved_dispatch"):
        lane.repo.transition(unknown, state.revision, "failed", diagnostic_code="x")
    with (
        psycopg.connect(lane.dsn) as c,
        pytest.raises(psycopg.Error, match="knowledge_unresolved_dispatch"),
    ):
        c.execute(
            f"UPDATE {SCHEMA}.command SET status='failed',revision=revision+1 WHERE id=%s",
            (unknown,),
        )
    assert lane.status(unknown)[0] == "unknown"


def test_the_waiting_label_distinguishes_next_in_line_from_a_busy_lane(lane: Lane) -> None:
    queued = lane.command([("queued", None)])
    lane.run(queued, 6, "processing")
    row = lane.pilot._row(lane.asset, 6)
    assert lane.pilot.waiting(row) == "queued"  # type: ignore[arg-type]
    busy = lane.command([("queued", None), ("running", None)])
    assert busy and lane.pilot.waiting(row) == "lane_busy"  # type: ignore[arg-type]
    latest = lane.pilot.latest(lane.asset)
    assert latest is not None and latest["queue"] == "lane_busy"
