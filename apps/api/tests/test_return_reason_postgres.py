"""CR-RETURN-REASON on a real flow: submit (review) → approve, which approves to boss or rejects
back to the submitter through a gateway."""

from collections.abc import Iterator
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest
from runtime_aggregation_fixtures import aggregation_scenario
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_approver_visibility_postgres import Flow, _grant
from test_business_postgres import modeling_database as modeling_database
from test_runtime_aggregation import observe_synthetic_engine
from test_runtime_postgres import runtime_database as runtime_database
from test_runtime_task_effects import Record, TaskEngine

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.my_tasks import MyTaskList, OfferedTargets
from agent_platform_api.authorization.domain import PermissionDomain, Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.persistence.migrations import MIGRATION_ROOT
from agent_platform_api.persistence.runtime_diagnostics import PostgresRuntimeDiagnostics
from agent_platform_api.runtime.queries import RuntimeQueries
from agent_platform_api.runtime.reminders import ReminderWorker

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def configure(data: dict[str, Any], role: UUID) -> None:
    workflow = data["workflow"]
    workflow["bpmn_xml"] = (
        workflow["bpmn_xml"]
        .replace(
            '<userTask id="review"/>',
            '<userTask id="review"/><userTask id="approve"/><exclusiveGateway id="gate"/>'
            '<userTask id="boss"/>',
        )
        .replace(
            '<sequenceFlow id="f2" sourceRef="review" targetRef="end"/>',
            '<sequenceFlow id="f2" sourceRef="review" targetRef="approve"/>'
            '<sequenceFlow id="f3" sourceRef="approve" targetRef="gate"/>'
            '<sequenceFlow id="f4" sourceRef="gate" targetRef="boss"/>'
            '<sequenceFlow id="f5" sourceRef="gate" targetRef="review"/>'
            '<sequenceFlow id="f6" sourceRef="boss" targetRef="end"/>',
        )
    )
    node = workflow["nodes"][-1]
    review = data["runtime_definition"]["human_tasks"][0]
    pool = {"mode": "pool", "user_ids": [], "scope": {"role_ids": [str(role)]}}
    claim = {"action": "claim", "actor": "candidate"}
    workflow["nodes"].append({"id": "gate", "name": "判断", "kind": "gateway"})
    for identifier, name, actions in (
        (
            "approve",
            "方案部审批",
            [
                {"action": "complete", "outcome": "accepted", "target_node_id": "boss"},
                {"action": "reject", "outcome": "rejected", "target_node_id": "review"},
            ],
        ),
        ("boss", "总经理", [{"action": "complete", "outcome": "accepted"}]),
    ):
        workflow["nodes"].append({**node, "id": identifier, "name": name})
        data["runtime_definition"]["human_tasks"].append(
            {
                **review,
                "node_id": identifier,
                "editable_field_ids": [],
                "assignment": pool,
                "actions": [claim, *({**a, "actor": "assignee"} for a in actions)],
            }
        )


@pytest.fixture
def flow(runtime_database: str) -> Iterator[Flow]:
    with psycopg.connect(runtime_database, autocommit=True) as connection:
        notifications = (MIGRATION_ROOT / "0147_reminders.up.sql").read_text(encoding="utf-8")
        connection.execute((MIGRATION_ROOT / "0104_node_notifications.up.sql").read_text("utf-8"))
        connection.execute(notifications[: notifications.index("-- ## wechat")])
    try:
        scenario = aggregation_scenario(runtime_database, "designated", configure_extra=configure)
        reviewer = next(
            p.role_id
            for p in scenario.authorization.repository.policy_snapshot().policies
            if p.resource_type == "human_task"
        )
        _grant(scenario, PermissionDomain.BUSINESS, reviewer, [("human_task", "read")])
        yield Flow(
            scenario,
            runtime_database,
            TaskEngine(),
            observe_synthetic_engine(scenario),
            RuntimeQueries(scenario.actions, PostgresRuntimeDiagnostics(runtime_database)),
        )
    finally:
        with psycopg.connect(runtime_database, autocommit=True) as connection:
            connection.execute(
                "DROP TABLE platform_runtime.node_notifications, "
                "platform_runtime.node_notification_runs"
            )


def messages(flow: Flow, task: UUID) -> list[str]:
    with psycopg.connect(flow.dsn) as connection:
        rows = connection.execute(
            "SELECT message FROM platform_runtime.node_notifications WHERE task_id = %s", (task,)
        ).fetchall()
    return [row[0] for row in rows]


def test_the_rework_task_says_who_rejected_it_and_why(flow: Flow) -> None:
    submitter, approver = flow.person(0), flow.person(1)
    flow.complete(flow.start_task, submitter)
    approve = flow.next_task("approve")
    assert flow.query.interaction(approve.id, approver).returned is None
    flow.engine.record = Record(id=approve.engine_task_id, node_id="approve")
    flow.act(approve, approver, "claim")
    flow.act(approve, approver, "reject", "利率太少\n请重新谈")
    instance = flow.scenario.actions.human.runtime.instance(flow.start_task.instance_id)
    rework = flow.next_task_as("task-rework", "review")
    view = flow.query.interaction(rework.id, submitter)
    assert view.returned is not None
    assert (view.returned.node_id, view.returned.node_name) == ("approve", "方案部审批")
    assert (view.returned.action, view.returned.outcome) == ("reject", "rejected")
    assert [item.comment for item in view.returned.items] == ["利率太少\n请重新谈"]

    (row,) = [
        t for t in flow.query.my_work(submitter, with_summary=True).items if t.id == rework.id
    ]
    assert row.summary is not None and row.summary.returned is True
    assert "利率太少" not in row.model_dump_json()  # the list only flags it

    ReminderWorker(flow.dsn).run_once()
    (message,) = messages(flow, rework.id)
    assert message.startswith(
        "【退回待办】Independent business·Review｜处理人 退回：利率太少 请重新谈"
    )
    assert message.endswith(f"（流程编号 {str(instance.id)[:8]}）")

    stranger = Subject(uuid4(), SubjectKind.HUMAN)
    with pytest.raises(AccessDeniedError):
        flow.query.interaction(rework.id, stranger)
    # it stays on the task after it is finished, and the list no longer flags it
    flow.complete(rework, submitter)
    finished = flow.query.interaction(rework.id, submitter)
    assert finished.returned == view.returned
    (row,) = [
        t for t in flow.query.my_work(submitter, with_summary=True).items if t.id == rework.id
    ]
    assert row.summary is None
    # the approver's new task after the resubmission is not "returned"
    again = flow.next_task_as("task-approve-2", "approve")
    assert flow.query.interaction(again.id, approver).returned is None


def test_the_agents_list_shows_a_task_to_who_must_act_on_it(flow: Flow) -> None:
    submitter, approver = flow.person(0), flow.person(1)
    tasks = MyTaskList(flow.query)
    instance = flow.scenario.actions.human.runtime.instance(flow.start_task.instance_id)
    scope = frozenset({(instance.business_id, instance.version_id)})

    def mine(subject: Subject) -> dict[str, Any]:
        return tasks.read(subject, scope, OfferedTargets()).result

    applicant = Subject(flow.scenario.applicant, SubjectKind.HUMAN)
    stranger = Subject(uuid4(), SubjectKind.HUMAN)
    flow.complete(flow.start_task, submitter)
    approve = flow.next_task("approve")
    # a candidate sees the unclaimed task; the applicant, though they may read it, does not
    (row,) = mine(approver)["待办"]
    assert (row["环节"], row["状态"]) == ("方案部审批", "待认领")
    assert mine(applicant)["待办总数"] == 0
    with pytest.raises(AgentError, match="my_tasks_access_denied"):
        mine(stranger)
    flow.engine.record = Record(id=approve.engine_task_id, node_id="approve")
    flow.act(approve, approver, "claim")
    assert mine(approver)["待办"][0]["状态"] == "待办理"
    flow.act(approve, approver, "reject", "利率太少")
    flow.next_task_as("task-rework", "review")
    (row,) = mine(submitter)["待办"]
    assert row["状态"] == "被退回，待办理"
    assert (row["退回"]["环节"], row["退回"]["原因"]) == ("方案部审批", "利率太少")
    assert mine(approver)["待办总数"] == 0
    # another business version is out of the agent's scope
    assert tasks.read(submitter, frozenset(), OfferedTargets()).result["待办总数"] == 0
