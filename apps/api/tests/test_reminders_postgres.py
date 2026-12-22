# ruff: noqa: E501
"""Inbox reminders (new todo, due soon, overdue) against the disposable PostgreSQL."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest
from test_access_postgres import DSN
from test_access_postgres import database as database  # noqa: F401  (fixture)
from test_runtime_blueprint_contract import runtime_blueprint_payload

from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.migrations import MIGRATION_ROOT
from agent_platform_api.runtime import reminders
from agent_platform_api.runtime.reminders import ReminderWorker

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]

UP_0104 = (MIGRATION_ROOT / "0104_node_notifications.up.sql").read_text(encoding="utf-8")
UP_0147 = (MIGRATION_ROOT / "0147_reminders.up.sql").read_text(encoding="utf-8")
UP_0147_RUNTIME = UP_0147[: UP_0147.index("-- ## wechat")]
STUBS = """
CREATE SCHEMA platform_runtime; CREATE SCHEMA platform_business;
CREATE TABLE platform_business.versions (id uuid PRIMARY KEY, snapshot jsonb NOT NULL);
CREATE TABLE platform_runtime.instances (id uuid PRIMARY KEY, applicant_id uuid, version_id uuid NOT NULL, source text NOT NULL DEFAULT 'api', fields jsonb NOT NULL DEFAULT '{}', business_id uuid NOT NULL DEFAULT gen_random_uuid());
CREATE TABLE platform_runtime.human_tasks (id uuid PRIMARY KEY, instance_id uuid NOT NULL REFERENCES platform_runtime.instances(id),
  node_id text NOT NULL, state text NOT NULL, candidate_ids uuid[] NOT NULL DEFAULT '{}', revision int NOT NULL DEFAULT 1,
  created_at timestamptz NOT NULL, updated_at timestamptz NOT NULL,
  engine_task_id text NOT NULL DEFAULT 'engine', pending_command_id uuid, error_code text);
CREATE TABLE platform_runtime.task_participants (id uuid PRIMARY KEY, task_id uuid NOT NULL, user_id uuid NOT NULL, state text NOT NULL, delegate_id uuid,
  placement text NOT NULL DEFAULT 'original', delegated_outcome text, outcome text, "order" int NOT NULL DEFAULT 0);
"""
BLUEPRINT = {
    "metadata": {"name": "报修"},
    "workflow": {"nodes": [{"id": "n1", "name": "审批"}, {"id": "n2", "name": "无限时"}]},
    "runtime_definition": {
        "human_tasks": [
            {"node_id": "n1", "time_limit": {"amount": 10, "unit": "hour"}},
            {"node_id": "n2"},
        ]
    },
}
T0 = datetime(2026, 12, 8, 1, 0, tzinfo=UTC)


class World:
    def __init__(self, dsn: str) -> None:
        self.dsn = dsn
        self.clock = T0
        self.identities = IdentityService(PostgresIdentityRepository(dsn))
        self.worker = ReminderWorker(dsn, clock=lambda: self.clock)
        self.version = uuid4()
        with psycopg.connect(dsn, autocommit=True) as c:
            c.execute(
                "INSERT INTO platform_business.versions VALUES (%s, %s)",
                (self.version, json.dumps({"blueprint": BLUEPRINT})),
            )

    def person(self) -> UUID:
        return self.identities.create_platform_user().id

    def task(
        self,
        node: str = "n1",
        state: str = "assigned",
        candidates: list[UUID] | None = None,
        created: datetime = T0,
        participants: list[tuple[UUID, str, UUID | None]] | None = None,
    ) -> UUID:
        instance, task = uuid4(), uuid4()
        with psycopg.connect(self.dsn, autocommit=True) as c:
            c.execute(
                "INSERT INTO platform_runtime.instances VALUES (%s, NULL, %s)",
                (instance, self.version),
            )
            c.execute(
                "INSERT INTO platform_runtime.human_tasks (id, instance_id, node_id, state, candidate_ids, created_at, updated_at) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (task, instance, node, state, candidates or [], created, created),
            )
            for user, status, delegate in participants or []:
                c.execute(
                    "INSERT INTO platform_runtime.task_participants VALUES (%s,%s,%s,%s,%s)",
                    (uuid4(), task, user, status, delegate),
                )
        return task

    def test_source(self, task: UUID) -> None:
        with psycopg.connect(self.dsn, autocommit=True) as c:
            c.execute(
                "UPDATE platform_runtime.instances SET source = 'admin_test' WHERE id = (SELECT instance_id FROM platform_runtime.human_tasks WHERE id = %s)",
                (task,),
            )

    def close(self, task: UUID) -> None:
        with psycopg.connect(self.dsn, autocommit=True) as c:
            c.execute(
                "UPDATE platform_runtime.human_tasks SET state = 'completed' WHERE id = %s", (task,)
            )

    def inbox(self, task: UUID | None = None) -> list[tuple[str, UUID, str]]:
        with psycopg.connect(self.dsn) as c:
            rows = c.execute(
                "SELECT kind, recipient_id, message FROM platform_runtime.node_notifications WHERE (%s::uuid IS NULL OR task_id = %s) ORDER BY kind, recipient_id",
                (task, task),
            ).fetchall()
        return [(r[0], r[1], r[2]) for r in rows]


@pytest.fixture
def world(database: str) -> Iterator[World]:  # noqa: F811
    with psycopg.connect(database, autocommit=True) as c:
        c.execute(STUBS)
        c.execute(UP_0104)
        c.execute(UP_0147_RUNTIME)
    try:
        yield World(database)
    finally:
        with psycopg.connect(database, autocommit=True) as c:
            c.execute(
                "DROP SCHEMA IF EXISTS platform_runtime CASCADE; DROP SCHEMA IF EXISTS platform_business CASCADE"
            )


def kinds(rows: list[tuple[str, UUID, str]]) -> list[str]:
    return [r[0] for r in rows]


def test_a_new_todo_goes_to_each_current_handler_once(world: World) -> None:
    direct, delegator, delegate, candidate_a, candidate_b, disabled = (
        world.person() for _ in range(6)
    )
    world.identities.set_platform_user_status(disabled, LifecycleStatus.DISABLED)
    assigned = world.task(
        participants=[
            (direct, "active", None),
            (delegator, "delegated", delegate),
            (world.person(), "waiting", None),
        ],
        node="n2",
    )
    pool = world.task(state="unclaimed", candidates=[candidate_a, candidate_b, disabled], node="n2")
    assert sorted(world.worker.run_once()) == sorted(
        [(assigned, "task_assigned"), (pool, "task_assigned")]
    )
    assert {r[1] for r in world.inbox(assigned)} == {
        direct,
        delegate,
    }  # the delegator and a waiting participant are not handlers
    assert {r[1] for r in world.inbox(pool)} == {
        candidate_a,
        candidate_b,
    }  # a disabled candidate gets nothing
    assert world.worker.run_once() == []  # no duplicates across cycles
    message = world.inbox(pool)[0][2]
    assert (
        message.startswith("【新待办】报修·无限时，请及时处理")
        and "编号" in message
        and "{" not in message
    )


def test_changed_handlers_get_their_own_row_and_closed_or_old_tasks_get_none(world: World) -> None:
    first, second = world.person(), world.person()
    task = world.task(state="in_progress", participants=[(first, "active", None)], node="n2")
    world.worker.run_once()
    with psycopg.connect(world.dsn, autocommit=True) as c:
        c.execute(
            "UPDATE platform_runtime.task_participants SET state = 'completed' WHERE user_id = %s",
            (first,),
        )
        c.execute(
            "INSERT INTO platform_runtime.task_participants VALUES (%s,%s,%s,'active',NULL)",
            (uuid4(), task, second),
        )
    world.worker.run_once()
    assert {r[1] for r in world.inbox(task)} == {first, second}
    closed = world.task(participants=[(world.person(), "active", None)], node="n2")
    world.close(closed)
    old = world.task(
        participants=[(world.person(), "active", None)], node="n2", created=T0 - timedelta(days=5)
    )
    world.worker.run_once()
    assert world.inbox(closed) == [] and world.inbox(old) == []


def test_due_soon_and_overdue_fire_once_at_their_time_for_open_tasks(world: World) -> None:
    person = world.person()
    task = world.task(
        participants=[(person, "active", None)]
    )  # 10 h limit: due at T0+10h, notice 1 h before
    world.clock = T0 + timedelta(hours=8)
    world.worker.run_once()
    assert kinds(world.inbox(task)) == ["task_assigned"]
    world.clock = T0 + timedelta(hours=9, minutes=30)
    assert world.worker.run_once() == [(task, "task_due_soon")]
    soon = next(r for r in world.inbox(task) if r[0] == "task_due_soon")
    assert (
        soon[2] == "【即将超时】报修·审批将于 19:00 到期（流程编号 " + soon[2].split("流程编号 ")[1]
    )  # 11:00 UTC is 19:00 in Asia/Shanghai
    assert world.worker.run_once() == []
    world.clock = T0 + timedelta(hours=10, minutes=1)
    assert world.worker.run_once() == [(task, "task_overdue")]
    overdue = next(r for r in world.inbox(task) if r[0] == "task_overdue")
    assert overdue[2].startswith("【已超时】报修·审批已超过办理时限")
    assert world.worker.run_once() == []
    assert sorted(kinds(world.inbox(task))) == ["task_assigned", "task_due_soon", "task_overdue"]
    finished = world.task(participants=[(person, "active", None)], created=T0 + timedelta(hours=1))
    world.close(finished)
    world.clock = T0 + timedelta(hours=30)
    world.worker.run_once()
    assert world.inbox(finished) == []  # a completed task is never reminded


def test_a_short_limit_notices_at_twenty_percent_and_a_late_worker_skips_the_notice(
    world: World,
) -> None:
    with psycopg.connect(world.dsn, autocommit=True) as c:
        c.execute(
            'UPDATE platform_business.versions SET snapshot = jsonb_set(snapshot, \'{blueprint,runtime_definition,human_tasks,0,time_limit}\', \'{"amount": 30, "unit": "minute"}\')'
        )
    person = world.person()
    task = world.task(participants=[(person, "active", None)])
    world.clock = T0 + timedelta(minutes=23)  # 20 % of 30 min = 6 min before the due time
    world.worker.run_once()
    assert "task_due_soon" not in kinds(world.inbox(task))
    world.clock = T0 + timedelta(minutes=25)
    world.worker.run_once()
    assert "task_due_soon" in kinds(world.inbox(task))
    late = world.task(participants=[(person, "active", None)], created=T0 + timedelta(hours=1))
    world.clock = T0 + timedelta(hours=3)  # the worker was down: only overdue now makes sense
    world.worker.run_once()
    assert sorted(kinds(world.inbox(late))) == ["task_assigned", "task_overdue"]


def test_existing_rows_keep_the_node_completed_kind_and_uniqueness_is_per_kind(
    world: World,
) -> None:
    person = world.person()
    task = world.task(participants=[(person, "active", None)], node="n2")
    with psycopg.connect(world.dsn, autocommit=True) as c:
        c.execute(
            "INSERT INTO platform_runtime.node_notifications (id, task_id, terminal_revision, recipient_id, instance_id, business_name, node_name, message, created_at) SELECT %s, id, 1, %s, instance_id, 'b', 'n', 'm', now() FROM platform_runtime.human_tasks WHERE id = %s",
            (uuid4(), person, task),
        )
    world.worker.run_once()
    assert sorted(kinds(world.inbox(task))) == ["node_completed", "task_assigned"]
    with psycopg.connect(world.dsn) as c, pytest.raises(psycopg.errors.CheckViolation):
        c.execute("UPDATE platform_runtime.node_notifications SET kind = 'bogus'")


def test_every_open_task_is_visited_even_with_more_tasks_than_the_page(world: World) -> None:
    world.worker = ReminderWorker(
        world.dsn,
        clock=lambda: world.clock,
    )
    people = [world.person() for _ in range(5)]
    tasks = [world.task(participants=[(p, "active", None)]) for p in people]  # 10 h limit
    world.clock = T0 + timedelta(hours=9, minutes=30)  # the due-soon window is open for all
    seen: list[tuple[UUID, str]] = []
    for _ in range(3):
        seen += world.worker.run_once(limit=2)
    assert {t for t, k in seen if k == "task_due_soon"} == set(tasks)
    assert {t for t, k in seen if k == "task_assigned"} == set(tasks)
    assert world.worker.run_once(limit=2) == []  # the 4th cycle wraps around and writes nothing new
    assert sorted(kinds(world.inbox())) == sorted(["task_assigned", "task_due_soon"] * 5)


def test_tasks_of_admin_test_instances_get_no_reminder(world: World) -> None:
    person = world.person()
    test_task = world.task(participants=[(person, "active", None)])
    normal = world.task(participants=[(person, "active", None)])
    world.test_source(test_task)
    world.clock = T0 + timedelta(hours=10, minutes=1)  # past the due time: every kind would fire
    written = world.worker.run_once()
    assert {task for task, _ in written} == {normal}
    assert world.inbox(test_task) == [] and world.inbox(normal)


# -- the applicant and summary in the message ----------------------------------------------------
def detailed(world: World) -> tuple[UUID, str]:
    """A task of a version whose blueprint names a summary field, with a value on its instance."""
    data = runtime_blueprint_payload()
    data["metadata"]["name"] = "采购"
    field = data["fields"][0]["id"]
    data["summary_field_ids"] = [field]
    version = uuid4()
    with psycopg.connect(world.dsn, autocommit=True) as c:
        c.execute(
            "INSERT INTO platform_business.versions VALUES (%s, %s)",
            (version, json.dumps({"blueprint": data})),
        )
    world.version = version
    task = world.task(node="review", participants=[(world.person(), "active", None)])
    with psycopg.connect(world.dsn, autocommit=True) as c:
        c.execute(
            "UPDATE platform_runtime.instances SET fields = %s WHERE version_id = %s",
            (json.dumps({field: "采购笔记本"}), version),
        )
    return task, data["ui_fields"][0]["label"]


def test_the_message_carries_the_summary_and_a_later_cycle_does_not_read_it_again(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    task, label = detailed(world)
    reads: list[int] = []
    original = ReminderWorker._detail

    def counted(self: ReminderWorker, *args: Any) -> str:
        reads.append(1)
        return original(self, *args)

    monkeypatch.setattr(ReminderWorker, "_detail", counted)
    assert world.worker.run_once() == [(task, "task_assigned")]
    ((_, _, message),) = world.inbox(task)
    assert message.startswith(f"【新待办】采购·Review｜{label}：采购笔记本（流程编号 ")
    assert reads == [1]
    assert world.worker.run_once() == []
    assert reads == [1]  # nothing is missing, so the detail is not computed again


def test_a_failing_read_of_the_detail_still_writes_the_plain_reminder(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    task, _label = detailed(world)

    def broken(_tasks: Any, _instance: UUID) -> Any:
        with platform_connection(world.dsn) as connection:
            connection.execute("SELECT * FROM platform_runtime.no_such_table")

    monkeypatch.setattr(reminders, "all_instance_tasks", broken)
    assert world.worker.run_once() == [(task, "task_assigned")]
    ((_, _, message),) = world.inbox(task)
    assert message.startswith("【新待办】采购·Review，请及时处理（流程编号 ")
