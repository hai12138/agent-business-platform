from __future__ import annotations

from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest

from agent_platform_api.runtime import node_notifications as module
from agent_platform_api.runtime.node_notifications import (
    NodeNotificationWorker,
    _node_config,
    format_message,
    outcome_label,
)

APPLICANT, ACTOR, PERSON, HANDLER, MEMBER = (uuid4() for _ in range(5))
TASK, INSTANCE, VERSION = uuid4(), uuid4(), uuid4()
BLUEPRINT = {
    "metadata": {"name": "借用审批"},
    "workflow": {"nodes": [{"id": "approve", "name": "审批"}]},
    "runtime_definition": {
        "human_tasks": [
            {
                "node_id": "approve",
                "completion_notification": {
                    "enabled": True,
                    "recipients": [
                        {"kind": "applicant"},
                        {"kind": "person", "user_ids": [str(PERSON), str(ACTOR)]},
                        {"kind": "node_handlers", "node_ids": ["submit"]},
                        {
                            "kind": "org_unit",
                            "unit_ids": [str(uuid4())],
                            "include_descendants": True,
                        },
                    ],
                },
            }
        ]
    },
}


class Result:
    def __init__(self, rows: list[Any] | None = None, count: int = 0) -> None:
        self.rows, self.rowcount = rows or [], count

    def fetchone(self) -> Any:
        return self.rows[0] if self.rows else None

    def fetchall(self) -> list[Any]:
        return self.rows

    def __iter__(self) -> Any:
        return iter(self.rows)


class Connection:
    def __init__(self, enabled: set[Any], fail: bool = False) -> None:
        self.inserted: list[tuple[Any, ...]] = []
        self.markers: list[tuple[Any, ...]] = []
        self.enabled, self.fail = enabled, fail
        self.seen: set[tuple[Any, ...]] = set()

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> Result:
        if self.fail:
            raise RuntimeError("boom")
        if "FROM platform_runtime.human_tasks task\n                   JOIN" in sql:
            return Result([("approve", INSTANCE, APPLICANT, VERSION, 3)])
        if "snapshot->'blueprint'" in sql:
            return Result([(BLUEPRINT,)])
        if "task_commands link" in sql:
            return Result([(ACTOR,)])
        if "task_participants participant" in sql and "delegate_id" in sql:
            return Result([(HANDLER, None)])
        if "organization_memberships" in sql:
            return Result([(MEMBER,), (APPLICANT,)])
        if "platform_users WHERE id" in sql:
            return Result([(i,) for i in params[0] if i in self.enabled])
        if "human_profiles" in sql:
            return Result([(ACTOR, "张三")])
        if "SELECT outcome" in sql:
            return Result([("approved",)])
        if "INSERT INTO platform_runtime.node_notifications" in sql:
            key = (params[1], params[2], params[3])
            if key in self.seen:
                return Result(count=0)
            self.seen.add(key)
            self.inserted.append(params)
            return Result(count=1)
        if "node_notification_runs" in sql:
            self.markers.append(params)
            return Result()
        raise AssertionError(sql[:80])


def worker(monkeypatch: pytest.MonkeyPatch, connection: Connection) -> NodeNotificationWorker:
    @contextmanager
    def fake(_dsn: str, **_k: Any) -> Any:
        yield connection

    monkeypatch.setattr(module, "platform_connection", fake)
    return NodeNotificationWorker("dsn")


def test_recipients_are_deduped_exclude_the_actor_and_only_enabled_people(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connection = Connection({APPLICANT, PERSON, HANDLER, ACTOR})  # MEMBER is not enabled
    assert worker(monkeypatch, connection).deliver(TASK, 3) == 3
    assert {row[3] for row in connection.inserted} == {APPLICANT, PERSON, HANDLER}
    message = connection.inserted[0][7]
    assert message.startswith("借用审批：流程「编号 ") and "节点「审批」已由张三通过" in message
    assert connection.markers[0][3] == 3


def test_delivery_is_idempotent_per_task_revision_and_recipient(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connection = Connection({APPLICANT, PERSON})
    w = worker(monkeypatch, connection)
    assert w.deliver(TASK, 3) == 2
    assert w.deliver(TASK, 3) == 0
    assert len(connection.inserted) == 2


def test_a_failure_is_isolated_and_the_task_is_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    connection = Connection({APPLICANT})
    w = worker(monkeypatch, connection)
    monkeypatch.setattr(w, "deliver", lambda *_: (_ for _ in ()).throw(RuntimeError("boom")))
    original = connection.execute
    connection.execute = lambda sql, params=(): (
        Result([(TASK, 3)]) if "ORDER BY task.updated_at" in sql else original(sql, params)
    )  # type: ignore[method-assign]
    assert w.run_once() == []
    assert connection.markers == []


def test_node_config_ignores_missing_or_disabled_nodes() -> None:
    assert _node_config(BLUEPRINT, "approve") is not None
    assert _node_config(BLUEPRINT, "other") is None
    assert _node_config({}, "approve") is None
    assert SimpleNamespace  # keep import used


def test_message_is_a_readable_space_free_sentence() -> None:
    instance = UUID("f63a425f-dba6-40c7-8cef-48f50147b5b9")
    assert format_message("借用审批", instance, "主管审批", "张三", "approved") == (
        "借用审批：流程「编号 f63a425f」的节点「主管审批」已由张三通过"
    )
    assert format_message("借用审批", instance, "主管审批", None, "rejected").endswith(
        "已由未命名用户驳回"
    )


def test_outcome_codes_map_to_chinese_and_unknown_codes_to_a_neutral_verb() -> None:
    assert [outcome_label(code) for code in ("approved", "rejected", "returned", "completed")] == [
        "通过",
        "驳回",
        "退回",
        "完成",
    ]
    assert outcome_label("转交了") == "处理" and outcome_label(None) == "处理"
