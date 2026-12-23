"""CR-APPROVER-VISIBILITY on a real three-step flow (submit → approve → boss) under own_nodes."""

import base64
from collections.abc import Iterator
from dataclasses import dataclass, replace
from typing import Any, cast
from uuid import UUID, uuid4

import pytest
from runtime_aggregation_fixtures import AggregationScenario, aggregation_scenario
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_runtime_aggregation import observe_synthetic_engine
from test_runtime_postgres import runtime_database as runtime_database
from test_runtime_task_effects import Record, TaskEngine

from agent_platform_api.agent.agent_session import filter_result
from agent_platform_api.agent.attachment_bridge import AgentAttachments
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.business.domain import TaskActionName
from agent_platform_api.content.domain import Upload
from agent_platform_api.content.instance_attachment_service import InstanceAttachmentService
from agent_platform_api.content.instance_attachments import AttachFile
from agent_platform_api.content.service import ContentService
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.content_migrations import ContentMigrationRunner
from agent_platform_api.persistence.content_repository import PostgresContentRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.instance_attachment_repository import (
    InstanceAttachmentMigrationRunner,
    PostgresInstanceAttachmentRepository,
)
from agent_platform_api.persistence.role_repository import (
    PostgresBusinessRoleRepository,
    PostgresPlatformRoleRepository,
)
from agent_platform_api.persistence.runtime_diagnostics import PostgresRuntimeDiagnostics
from agent_platform_api.role.service import BusinessRoleService, PlatformRoleService
from agent_platform_api.runtime.queries import RuntimeQueries
from agent_platform_api.runtime.task_dispatch import TaskDispatcher
from agent_platform_api.runtime.tasks import HumanTask, TaskActionRequest, TaskObservation

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]

TITLE, AMOUNT, CONTRACT, SECRET, VERDICT = (str(uuid4()) for _ in range(5))


def configure(data: dict[str, Any], role: UUID) -> None:
    """review (the submit step) → approve → boss. The amount is filled on the start form but only
    the boss may edit it; the contract and a restricted file are edited at the submit step."""
    base = data["fields"][0]
    platform = base["source"]

    def field(identifier: str, name: str, kind: str) -> dict[str, Any]:
        return {**base, "id": identifier, "name": name, "field_type": kind, "source": platform}

    data["fields"] = [
        field(TITLE, "事项", "text"),
        field(AMOUNT, "金额", "integer"),
        field(CONTRACT, "合同", "file"),
        field(SECRET, "密件", "file"),
        field(VERDICT, "审批意见字段", "text"),
    ]

    def ui(
        identifier: str, label: str, order: int, nodes: list[str], **extra: Any
    ) -> dict[str, Any]:
        return {"field_id": identifier, "label": label, "order": order, "node_ids": nodes, **extra}

    data["ui_fields"] = [
        ui(TITLE, "事项", 0, ["review"]),
        ui(AMOUNT, "金额", 1, ["boss"]),
        ui(CONTRACT, "合同", 2, ["review"]),
        ui(SECRET, "密件", 3, ["review"], restricted=True),
        ui(VERDICT, "审批意见字段", 4, ["approve"]),
    ]
    data["summary_field_ids"] = [TITLE]
    workflow = data["workflow"]
    workflow["bpmn_xml"] = (
        workflow["bpmn_xml"]
        .replace(
            '<userTask id="review"/>',
            '<userTask id="review"/><userTask id="approve"/><userTask id="boss"/>',
        )
        .replace(
            '<sequenceFlow id="f2" sourceRef="review" targetRef="end"/>',
            '<sequenceFlow id="f2" sourceRef="review" targetRef="approve"/>'
            '<sequenceFlow id="f3" sourceRef="approve" targetRef="boss"/>'
            '<sequenceFlow id="f4" sourceRef="boss" targetRef="end"/>',
        )
    )
    review = data["runtime_definition"]["human_tasks"][0]
    review["editable_field_ids"] = [CONTRACT, SECRET]
    node = workflow["nodes"][-1]
    for identifier, name, editable in (
        ("approve", "方案部审批", [VERDICT]),
        ("boss", "总经理", [AMOUNT]),
    ):
        workflow["nodes"].append({**node, "id": identifier, "name": name})
        data["runtime_definition"]["human_tasks"].append(
            {
                **review,
                "node_id": identifier,
                "editable_field_ids": editable,
                "assignment": {"mode": "pool", "user_ids": [], "scope": {"role_ids": [str(role)]}},
                "actions": [
                    {"action": "claim", "actor": "candidate"},
                    {"action": "complete", "actor": "assignee", "outcome": "accepted"},
                ],
            }
        )


@dataclass
class Flow:
    scenario: AggregationScenario
    dsn: str
    engine: TaskEngine
    start_task: HumanTask
    query: RuntimeQueries

    def person(self, index: int) -> Subject:
        return Subject(self.scenario.humans[index], SubjectKind.HUMAN)

    @property
    def applicant(self) -> Subject:
        return Subject(self.scenario.applicant, SubjectKind.HUMAN)

    def act(
        self, task: HumanTask, actor: Subject, action: TaskActionName, comment: str = ""
    ) -> None:
        current = self.scenario.actions.human.tasks.task(task.id)
        receipt = self.scenario.actions.submit(
            task.id,
            TaskActionRequest(
                action=action,
                expected_revision=current.revision,
                idempotency_key=str(uuid4()),
                confirmed=True,
                comment=comment,
            ),
            subject=actor,
            trace_id=uuid4(),
        )
        state = TaskDispatcher(self.scenario.actions, self.engine).dispatch(receipt.id).state
        assert state == "succeeded"

    def complete(self, task: HumanTask, actor: Subject, comment: str = "") -> None:
        self.engine.record = Record(id=task.engine_task_id, node_id=task.node_id)
        if task.state == "unclaimed":
            self.act(task, actor, "claim")
        self.act(task, actor, "complete", comment)

    def observation(self, engine_task_id: str, node: str) -> TaskObservation:
        return TaskObservation(
            engine_task_id=engine_task_id,
            process_instance_id="process",
            definition_id="definition",
            node_id=node,
        )

    def next_task_as(self, engine_task_id: str, node: str) -> HumanTask:
        return self.scenario.actions.human.observe(
            self.start_task.instance_id,
            self.observation(engine_task_id, node),
            trace_id=uuid4(),
        )

    def next_task(self, node: str) -> HumanTask:
        return self.next_task_as(f"task-{node}", node)


def _grant(
    scenario: AggregationScenario,
    domain: PermissionDomain,
    role: UUID,
    rules: list[tuple[str, str]],
) -> None:
    access = scenario.authorization.repository
    version = scenario.version
    business = domain is PermissionDomain.BUSINESS
    kept = tuple(
        replace(p, id=uuid4()) for p in access.policy_snapshot().policies if p.role_id == role
    )
    access.replace_role_policies(
        domain,
        role,
        (
            *kept,
            *(
                PermissionPolicy(
                    uuid4(),
                    role,
                    domain,
                    action,
                    resource,
                    DecisionEffect.ALLOW,
                    environment="TEST",
                    business_id=version.business_id if business else None,
                    business_version_id=version.id if business else None,
                )
                for resource, action in rules
            ),
        ),
        expected_version=access.policy_state()[0],
        actor_id=scenario.applicant,
    )


@pytest.fixture
def flow(runtime_database: str) -> Iterator[Flow]:
    content_migration = ContentMigrationRunner(runtime_database)
    content_migration.up()
    migration = InstanceAttachmentMigrationRunner(runtime_database)
    migration.up()
    try:
        scenario = aggregation_scenario(runtime_database, "designated", configure_extra=configure)
        definitions = scenario.version.blueprint.runtime_definition
        assert definitions is not None
        reviewer = next(
            p.role_id
            for p in scenario.authorization.repository.policy_snapshot().policies
            if p.resource_type == "human_task"
        )
        _grant(
            scenario,
            PermissionDomain.BUSINESS,
            reviewer,
            [
                ("human_task", "read"),
                ("business_resource", "read"),
                ("business_attachment", "read"),
                ("business_attachment", "attach"),
            ],
        )
        yield Flow(
            scenario,
            runtime_database,
            TaskEngine(),
            observe_synthetic_engine(scenario, fields={TITLE: "采购笔记本", AMOUNT: 1_000_000}),
            RuntimeQueries(scenario.actions, PostgresRuntimeDiagnostics(runtime_database)),
        )
    finally:
        migration.down()
        content_migration.down()


def shown(view: Any) -> set[str]:
    return {str(f.id) for f in view.fields}


def actions_of(flow: Flow, instance: UUID, reader: Subject) -> dict[str | None, str | None]:
    """node -> comment of the executed task actions this reader's timeline shows."""
    return {
        e.node_id: e.comment
        for e in flow.query.timeline(instance, reader).events
        if e.event_type == "task.action_executed"
    }


def test_each_step_sees_the_application_and_the_later_step_sees_the_comment(flow: Flow) -> None:
    submitter, approver, boss_user = flow.person(0), flow.person(1), flow.person(2)
    flow.complete(flow.start_task, submitter)
    approve = flow.next_task("approve")
    view = flow.query.interaction(approve.id, approver)
    # the start values (the amount is editable only at the not yet reached boss node) and the files
    assert shown(view) == {TITLE, AMOUNT, CONTRACT, VERDICT}
    assert {i.label: i.value for i in view.summary.summary_items or ()} == {"事项": "采购笔记本"}
    detail = flow.query.instance_detail(approve.instance_id, approver)
    assert shown(detail) == {TITLE, AMOUNT, CONTRACT, VERDICT}
    assert set(actions_of(flow, approve.instance_id, approver)) == {"review"}
    flow.complete(approve, approver, "同意，请总经理审批")
    boss = flow.next_task("boss")
    assert actions_of(flow, boss.instance_id, boss_user)["approve"] == "同意，请总经理审批"
    assert shown(flow.query.instance_detail(boss.instance_id, boss_user)) == {
        TITLE, AMOUNT, CONTRACT, VERDICT,
    }  # fmt: skip
    flow.complete(boss, boss_user, "批准")
    # the submitter handled the submit step only: neither the later events nor their comments
    assert set(actions_of(flow, boss.instance_id, submitter)) == {"review"}
    assert shown(flow.query.instance_detail(boss.instance_id, submitter)) == {
        TITLE, CONTRACT, SECRET,
    }  # fmt: skip
    # the finished approve view no longer shows the amount the boss node may have rewritten
    assert shown(flow.query.interaction(approve.id, approver)) == {TITLE, CONTRACT, VERDICT}
    with pytest.raises(AccessDeniedError):
        flow.query.instance_detail(boss.instance_id, Subject(uuid4(), SubjectKind.HUMAN))


def received(view: Any) -> dict[str, Any]:
    """What a session query hands the model: the person's own view, through the session filter."""
    data: Any = filter_result(view.model_dump(mode="json"))
    return {f["id"]: f["value"] for f in data["fields"]}


def test_the_agent_gets_the_persons_own_view_and_nothing_more(
    flow: Flow,
) -> None:
    submitter, approver = flow.person(0), flow.person(1)
    flow.complete(flow.start_task, submitter)
    approve = flow.next_task("approve")
    got = received(flow.query.interaction(approve.id, approver))
    # every value the approver's own view holds goes to the model (CR-MODEL-FIELD-UNMASK) ...
    assert (got[TITLE], got[AMOUNT]) == ("采购笔记本", 1_000_000)
    # ... while "仅限指定节点查看" still keeps the field from the approver
    assert SECRET not in got
    flow.complete(approve, approver)
    boss = flow.next_task("boss")
    flow.complete(boss, flow.person(2))
    # own_nodes: the submitter's agent gets the submit step's fields only
    assert set(received(flow.query.instance_detail(boss.instance_id, submitter))) == {
        TITLE, CONTRACT, SECRET,
    }  # fmt: skip
    stranger = Subject(uuid4(), SubjectKind.HUMAN)
    for read in (
        lambda: flow.query.instance_detail(boss.instance_id, stranger),
        lambda: flow.query.interaction(approve.id, stranger),
    ):
        with pytest.raises(AccessDeniedError):
            read()


def test_an_approver_downloads_the_upstream_file_but_not_a_restricted_one(flow: Flow) -> None:
    submitter, approver = flow.person(0), flow.person(1)
    access = AccessApplication(
        flow.scenario.authorization.repository,
        PostgresPrincipalDirectory(flow.dsn),
        cast(Any, None),
        AuthorizationService(CasbinAuthorizationEngine()),
    )
    content = ContentService(PostgresContentRepository(flow.dsn), access)
    service = InstanceAttachmentService(
        PostgresInstanceAttachmentRepository(flow.dsn), content, flow.scenario.runtime
    )
    outsider = Subject(
        IdentityService(PostgresIdentityRepository(flow.dsn)).create_platform_user().id,
        SubjectKind.HUMAN,
    )
    files = PlatformRoleService(PostgresPlatformRoleRepository(flow.dsn))
    role = files.create_role(code="flow-files", name="Flow files")
    for user in (*flow.scenario.humans, outsider.id):
        files.assign_user(role.id, user)
    _grant(
        flow.scenario, PermissionDomain.PLATFORM, role.id, [("file", "read"), ("file", "create")]
    )
    instance = flow.start_task.instance_id
    attached: dict[str, UUID] = {}
    for purpose in ("合同", "密件"):
        file = content.upload(
            Upload(
                name=purpose + ".txt",
                media_type="text/plain",
                environment="TEST",
                content_base64=base64.b64encode(purpose.encode()).decode(),
                idempotency_key=uuid4(),
            ),
            submitter,
            uuid4(),
        )
        attached[purpose] = service.attach(
            instance,
            AttachFile(
                file_id=file.resource_id,
                purpose=purpose,
                expected_instance_revision=flow.scenario.actions.human.runtime.instance(
                    instance
                ).revision,
                idempotency_key=uuid4(),
            ),
            submitter,
            uuid4(),
        ).attachment_id
    flow.complete(flow.start_task, submitter)
    flow.next_task("approve")
    # the outsider holds every policy the approver holds but has no task on this instance
    reviewer = next(
        p.role_id
        for p in flow.scenario.authorization.repository.policy_snapshot().policies
        if p.resource_type == "human_task"
    )
    BusinessRoleService(PostgresBusinessRoleRepository(flow.dsn)).assign_user(reviewer, outsider.id)
    assert service.download(instance, attached["合同"], approver, uuid4()) == "合同".encode()
    with pytest.raises(AccessDeniedError):
        service.download(instance, attached["密件"], approver, uuid4())
    with pytest.raises(AccessDeniedError):
        service.download(instance, attached["合同"], outsider, uuid4())

    # the agent's read_attachment has the same authority and nothing else
    bridge = AgentAttachments.__new__(AgentAttachments)
    bridge.dsn, bridge.instances = flow.dsn, service
    assert bridge._instance_file(approver, uuid4(), attached["合同"])[1] == "合同".encode()
    for reader, identity in ((approver, attached["密件"]), (outsider, attached["合同"])):
        with pytest.raises(AccessDeniedError):
            bridge._instance_file(reader, uuid4(), identity)
