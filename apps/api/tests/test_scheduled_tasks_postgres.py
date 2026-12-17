# ruff: noqa: E501
"""CR-AGENT-SCHEDULED-TASKS on the complete platform migration chain (0169 included): proposals,
confirmation, the owner's settings, due runs, the inbox row and the worker."""

from __future__ import annotations

import sys
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from test_access_postgres import DSN, validated_test_dsn

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.schedules.store import ScheduledTasks, ScheduleError
from agent_platform_api.schedules.tools import EVALUATION_MESSAGE, ScheduleTools
from agent_platform_api.schedules.worker import ScheduleWorker

ROOT = Path(__file__).resolve().parents[3]
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]
OWNER, AGENT, CONFIGURATION = uuid4(), uuid4(), uuid4()
NOON = datetime(2026, 12, 17, 4, 0, tzinfo=UTC)  # 12:00 in the platform zone


def _head(c: psycopg.Connection[Any], identity: UUID, owner: UUID = OWNER) -> None:
    c.execute(
        "INSERT INTO platform_conversation.heads (id, owner_id, agent_id, agent_version_id, agent_hash, configuration_id, "
        "entry_revision, entry_digest, mode, channel, title, key, request_hash, status, revision, created_at, updated_at, payload) "
        "SELECT v.id, v.owner_id, v.agent_id, v.agent_version_id, v.h, v.configuration_id, 1, v.h, 'runtime', 'web', 't', "
        "v.id::text, v.h, 'active', 1, v.now, v.now, jsonb_build_object('id', v.id, 'owner_id', v.owner_id, 'agent_id', v.agent_id, "
        "'agent_version_id', v.agent_version_id, 'agent_hash', v.h, 'configuration_id', v.configuration_id, 'entry_revision', 1, "
        "'entry_digest', v.h, 'mode', 'runtime', 'channel', 'web', 'title', 't', 'idempotency_key', v.id::text, 'request_hash', v.h, "
        "'status', 'active', 'revision', 1, 'created_at', v.now, 'updated_at', v.now) "
        "FROM (SELECT %s::uuid id, %s::uuid owner_id, %s::uuid agent_id, %s::uuid agent_version_id, %s::uuid configuration_id, "
        "repeat('a', 64) h, now() now) v",
        (identity, owner, AGENT, uuid4(), CONFIGURATION),
    )


@pytest.fixture(scope="module")
def chain() -> Iterator[str]:
    assert DSN is not None
    base = validated_test_dsn(DSN)
    name = "schedtest_" + uuid4().hex[:12]
    with psycopg.connect(base, autocommit=True) as admin:
        admin.execute(f"CREATE DATABASE {name}")
    dsn = make_conninfo("", **(conninfo_to_dict(base) | {"dbname": name}))
    try:
        sys.path.insert(0, str(ROOT))
        from tools.local_runtime.install import install_platform, load_chain

        install_platform(dsn, load_chain(), out=lambda _line: None)
        with psycopg.connect(dsn, autocommit=True) as c:
            c.execute("SET session_replication_role = replica")
            for user in (OWNER,):
                c.execute(
                    "INSERT INTO platform_identity.platform_users VALUES (%s,'enabled',now(),now())",
                    (user,),
                )
            c.execute(
                "INSERT INTO platform_agent.agents (id, revision, created_by, created_at, updated_at, tenant_id, payload) "
                "SELECT %s, 1, %s, t, t, gen_random_uuid(), jsonb_build_object('id', %s::text, 'revision', 1, 'created_by', %s::text, "
                "'created_at', t, 'updated_at', t, 'configuration', jsonb_build_object('name', '采购助手')) FROM (SELECT now() t) x",
                (AGENT, OWNER, AGENT, OWNER),
            )
        yield dsn
    finally:
        with psycopg.connect(base, autocommit=True) as admin:
            admin.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")


@pytest.fixture
def conversation(chain: str) -> UUID:
    identity = uuid4()
    with psycopg.connect(chain, autocommit=True) as c:
        c.execute("SET session_replication_role = replica")
        _head(c, identity)
    return identity


DAILY = {
    "title": "每日采购情况",
    "instruction": "汇总采购业务昨日新增、在办和超时",
    "kind": "daily",
    "time": "08:00",
}


def tools(chain: str) -> ScheduleTools:
    return ScheduleTools(ScheduledTasks(chain))


def propose(
    chain: str, conversation: UUID, args: dict[str, Any] = DAILY, **extra: Any
) -> dict[str, Any]:
    return tools(chain).run(
        "schedule_task_propose", args, conversation_id=conversation, turn_id=uuid4(), run_id=uuid4(),
        owner_id=OWNER, now=NOON, **extra,
    )  # fmt: skip


def test_a_proposal_waits_for_confirmation_and_a_new_one_supersedes_it(
    chain: str, conversation: UUID
) -> None:
    first = propose(chain, conversation)
    assert (
        first["state"] == "proposed"
        and first["schedule"] == "每天 08:00"
        and first["first_run"] == "2026-12-18 08:00"
    )
    assert "不要说已创建" in first["note"]
    store = ScheduledTasks(chain)
    second = propose(chain, conversation, DAILY | {"time": "09:00"})
    assert store.get(UUID(first["proposal_id"]))["state"] == "superseded"
    row = store.confirm(UUID(second["proposal_id"]), OWNER, NOON)
    assert row["state"] == "active" and row["next_run_at"] == datetime(
        2026, 12, 18, 1, 0, tzinfo=UTC
    )
    with pytest.raises(ScheduleError, match="schedule_not_open"):
        store.confirm(row["id"], OWNER, NOON)
    with pytest.raises(ScheduleError, match="schedule_not_found"):
        store.confirm(row["id"], uuid4(), NOON)
    assert propose(chain, conversation, evaluation=True) == {"message": EVALUATION_MESSAGE}


@pytest.mark.parametrize(
    ("args", "code"),
    [
        (DAILY | {"time": "8点"}, "schedule_time_invalid"),
        (DAILY | {"title": ""}, "schedule_title_invalid"),
        (DAILY | {"kind": "once", "date": "2026-12-01"}, "schedule_no_future_run"),
        (DAILY | {"cron": "0 8 * * *"}, "session_tool_input_invalid"),
    ],
)
def test_invalid_proposals_are_refused(
    chain: str, conversation: UUID, args: dict[str, Any], code: str
) -> None:
    with pytest.raises(AgentError, match=code):
        propose(chain, conversation, args)


def test_the_owner_lists_pauses_resumes_replaces_and_deletes(
    chain: str, conversation: UUID
) -> None:
    store, run = ScheduledTasks(chain), tools(chain).run
    task = store.confirm(UUID(propose(chain, conversation)["proposal_id"]), OWNER, NOON)
    common = dict(
        conversation_id=conversation, turn_id=uuid4(), run_id=uuid4(), owner_id=OWNER, now=NOON
    )
    listed = run("schedule_task_list", {}, **common)["tasks"]
    assert any(item["id"] == str(task["id"]) and item["state"] == "运行中" for item in listed)
    assert (
        run("schedule_task_pause", {"task_id": str(task["id"])}, **common)["task"]["state"]
        == "已暂停"
    )
    with pytest.raises(AgentError, match="schedule_already_paused"):
        run("schedule_task_pause", {"task_id": str(task["id"])}, **common)
    assert (
        run("schedule_task_resume", {"task_id": str(task["id"])}, **common)["task"]["next_run"]
        == "2026-12-18 08:00"
    )
    changed = propose(
        chain, conversation, DAILY | {"time": "07:30", "replaces_task_id": str(task["id"])}
    )
    store.confirm(UUID(changed["proposal_id"]), OWNER, NOON)
    assert store.get(task["id"])["state"] == "replaced"
    assert (
        run("schedule_task_delete", {"task_id": changed["proposal_id"]}, **common)["task"]["state"]
        == "已删除"
    )
    with pytest.raises(AgentError, match="schedule_not_found"):
        run("schedule_task_delete", {"task_id": changed["proposal_id"]}, **common)


class FakeTurns:
    def __init__(self, conversation: UUID, error: Exception | None = None) -> None:
        self.started: list[tuple[str, str]] = []
        self.error = error
        target = conversation

        def create(request: Any, *, subject: Any, trace_id: Any) -> Any:
            if self.error is not None:
                raise self.error
            self.started.append((request.title, request.idempotency_key))
            return SimpleNamespace(id=target, revision=1)

        self.conversations = SimpleNamespace(create=create, create_test=create)

    def send(self, conversation_id: UUID, request: Any, *, subject: Any, trace_id: Any) -> Any:
        self.started.append(("send", request.text))
        return SimpleNamespace(id=uuid4())


def inbox(chain: str) -> list[tuple[Any, ...]]:
    with psycopg.connect(chain) as c:
        return c.execute(
            "SELECT kind, business_name, node_name, message, conversation_id, task_id, instance_id "
            "FROM platform_runtime.node_notifications WHERE recipient_id=%s ORDER BY created_at",
            (OWNER,),
        ).fetchall()


def test_a_due_task_runs_once_as_its_owner_and_its_result_reaches_the_inbox(
    chain: str, conversation: UUID
) -> None:
    store = ScheduledTasks(chain)
    task = store.confirm(UUID(propose(chain, conversation)["proposal_id"]), OWNER, NOON)
    turns = FakeTurns(conversation)
    worker = ScheduleWorker(store, turns)  # type: ignore[arg-type]
    later = NOON + timedelta(days=3)  # three missed mornings: one run, then the next morning
    assert worker.run_once(later) >= 1  # earlier tests left other active tasks in this database
    turns.started = [
        item for item in turns.started if "每日采购情况" in item[0] or item[0] == "send"
    ]
    assert turns.started[0][0].startswith("定时任务：每日采购情况 · 12-18 08:00")
    assert "汇总采购业务昨日新增、在办和超时" in turns.started[1][1]
    assert store.get(task["id"])["next_run_at"] == datetime(2026, 12, 21, 0, 0, tzinfo=UTC)
    assert worker.run_once(later) == 0  # the run waits for its turn
    (running,) = [r for r in store.running() if r["task_id"] == task["id"]]
    store.answer = lambda _turn: "昨日新增 3 单，在办 5 单，超时 1 单。"  # type: ignore[method-assign]
    store.pending_offers = lambda _turn: 0  # type: ignore[method-assign]
    assert worker._complete(running | {"turn_status": "completed"}, later) == 1  # noqa: SLF001
    kind, agent, title, message, conversation_id, task_id, instance_id = inbox(chain)[-1]
    assert (kind, agent, title, conversation_id, task_id, instance_id) == (
        "scheduled_task",
        "采购助手",
        "每日采购情况",
        conversation,
        None,
        None,
    )
    assert message.startswith("定时任务「每日采购情况」（2026-12-18 08:00）：\n昨日新增 3 单")


def test_three_failures_pause_the_task_and_say_so(chain: str, conversation: UUID) -> None:
    store = ScheduledTasks(chain)
    task = store.confirm(
        UUID(
            propose(chain, conversation, DAILY | {"kind": "interval", "every_minutes": 1})[
                "proposal_id"
            ]
        ),
        OWNER,
        NOON,
    )
    worker = ScheduleWorker(store, FakeTurns(conversation, AgentError("agent_entry_unavailable")))  # type: ignore[arg-type]
    moment = NOON
    for _ in range(3):
        moment += timedelta(minutes=1)
        worker.run_once(moment)
    paused = store.get(task["id"])
    assert paused["state"] == "paused" and paused["end_reason"] == "failed_repeatedly"
    last = inbox(chain)[-1]
    assert (
        last[0] == "scheduled_task"
        and last[4] is None
        and "agent_entry_unavailable" in last[3]
        and "已连续 3 次失败" in last[3]
    )


def test_a_once_task_ends_after_its_run_and_runs_never_propose(
    chain: str, conversation: UUID
) -> None:
    store = ScheduledTasks(chain)
    task = store.confirm(
        UUID(
            propose(
                chain, conversation, DAILY | {"kind": "once", "date": "2026-12-17", "time": "13:00"}
            )["proposal_id"]
        ),
        OWNER,
        NOON,
    )
    ScheduleWorker(store, FakeTurns(conversation)).run_once(NOON + timedelta(hours=2))  # type: ignore[arg-type]
    assert store.get(task["id"])["state"] == "ended"
    with pytest.raises(AgentError, match="schedule_not_allowed_in_run"):
        propose(chain, conversation)


def test_the_down_migration_refuses_while_tasks_exist(chain: str) -> None:
    down = (ROOT / "migrations/platform/0169_agent_scheduled_tasks.down.sql").read_text()
    with (
        psycopg.connect(chain) as c,
        pytest.raises(psycopg.Error, match="scheduled tasks retained"),
    ):
        c.execute(down)


def test_a_scheduled_inbox_row_is_pushed_to_a_bound_wechat_and_listed_with_its_conversation(
    chain: str, conversation: UUID
) -> None:
    from agent_platform_api.channels.wechat_clawbot.repository import ClawbotStore

    store = ScheduledTasks(chain)
    task = store.confirm(UUID(propose(chain, conversation)["proposal_id"]), OWNER, NOON)
    worker = ScheduleWorker(store, FakeTurns(conversation))  # type: ignore[arg-type]
    with psycopg.connect(chain, autocommit=True) as c:
        c.execute(
            "INSERT INTO platform_channel_wechat.bindings (id, platform_user_id, ilink_bot_id, ilink_user_id, base_url, "
            "token_ciphertext, token_nonce, token_key_id, state, created_at) VALUES (%s,%s,'bot','wx','https://x.example',"
            "'\\x00', '\\x000000000000000000000000', %s, 'active', %s) ON CONFLICT DO NOTHING",
            (uuid4(), OWNER, uuid4(), NOON - timedelta(days=1)),
        )
    worker.run_once(task["next_run_at"])
    (running,) = [r for r in store.running() if r["task_id"] == task["id"]]
    store.answer = lambda _turn: "完成"  # type: ignore[method-assign]
    store.pending_offers = lambda _turn: 1  # type: ignore[method-assign]
    worker._complete(running | {"turn_status": "completed"}, task["next_run_at"])  # noqa: SLF001
    pushed = ClawbotStore(chain, Path("/nonexistent")).due_deliveries(datetime.now(UTC))
    assert any("完成" in row["message"] and "有待确认的操作" in row["message"] for row in pushed)
    with psycopg.connect(chain) as c:
        row = c.execute(
            "SELECT conversation_id, agent_id FROM platform_runtime.node_notifications WHERE scheduled_run_id=%s",
            (running["id"],),
        ).fetchone()
    assert row == (conversation, AGENT)
