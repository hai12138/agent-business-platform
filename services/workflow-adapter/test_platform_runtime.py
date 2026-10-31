# Pytest requires these fixture imports to remain explicit module re-exports.
# ruff: noqa: PLC0414
"""Explicit real REST gate; not collected by the ordinary API test suite."""

import os
import subprocess
import sys
from dataclasses import replace
from itertools import pairwise
from pathlib import Path
from uuid import uuid4

import pytest
from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.business.domain import Blueprint
from agent_platform_api.business.service import ModelingService
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.business_repository import (
    PostgresBusinessRepository,
)
from agent_platform_api.persistence.identity_repository import (
    PostgresIdentityRepository,
)
from agent_platform_api.persistence.role_repository import (
    PostgresBusinessRoleRepository,
    PostgresPlatformRoleRepository,
)
from agent_platform_api.persistence.runtime_repository import PostgresRuntimeRepository
from agent_platform_api.role.service import BusinessRoleService, PlatformRoleService
from agent_platform_api.runtime.authorization import RuntimeAuthorization
from agent_platform_api.runtime.dispatch import RuntimeDispatcher
from agent_platform_api.runtime.domain import BusinessStart
from agent_platform_api.runtime.service import RuntimeService
from business_fixtures import structurally_ready_blueprint
from gate_support import workflow_gate_endpoint
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_runtime_postgres import runtime_database as runtime_database
from workflow_adapter import EngineError, EngineResult, WorkflowEngineAdapter


@pytest.mark.parametrize(
    "name,field_name,kind,value,steps,statuses,mode",
    [
        (
            "采购",
            "采购数量",
            "integer",
            7,
            ("采购审核", "到货核对"),
            ("采购申请", "待核对", "采购结案"),
            "designated",
        ),
        (
            "工单",
            "问题描述",
            "text",
            "设备检查",
            ("工单受理", "问题处理", "处理确认"),
            ("待受理", "处理中", "工单关闭"),
            "pool",
        ),
        (
            "样本借阅",
            "样本批次",
            "text",
            "SAMPLE-X",
            ("资料核验", "归还确认"),
            ("登记", "借阅核验", "归档"),
            "multi_person",
        ),
    ],
)
def test_three_dynamic_businesses_execute_without_core_or_template_changes(
    runtime_database: str,
    name: str,
    field_name: str,
    kind: str,
    value: str | int,
    steps: tuple[str, ...],
    statuses: tuple[str, str, str],
    mode: str,
) -> None:
    from typing import Any
    from uuid import UUID
    from xml.etree.ElementTree import Element, SubElement, tostring

    from agent_platform_api.authorization.domain import Subject, SubjectKind
    from agent_platform_api.authorization.errors import AccessDeniedError
    from agent_platform_api.persistence.runtime_diagnostics import (
        PostgresRuntimeDiagnostics,
    )
    from agent_platform_api.persistence.runtime_observations import (
        PostgresRuntimeObservations,
    )
    from agent_platform_api.runtime.domain import RuntimeConflict
    from agent_platform_api.runtime.observation import RuntimeObserver
    from agent_platform_api.runtime.queries import RuntimeQueries
    from agent_platform_api.runtime.task_dispatch import TaskDispatcher
    from agent_platform_api.runtime.task_observer import TaskObserver
    from runtime_aggregation_fixtures import aggregation_scenario
    from test_runtime_queries import grant_query_read

    # Runtime-generated node/field IDs demonstrate data consumption, not a built-in workflow key.
    node_ids = tuple("node_" + uuid4().hex for _ in steps)
    field_id, active_id, final_id = uuid4(), uuid4(), uuid4()
    business_name = name + "-" + uuid4().hex[:8]

    def configure(data: dict[str, Any], role: UUID) -> None:
        assignee = data["runtime_definition"]["human_tasks"][0]["assignment"]
        if mode == "pool":
            assignee = {"mode": "pool", "user_ids": [], "scope": {"role_ids": [str(role)]}}
        data["metadata"] = {
            "name": business_name,
            "purpose": "Synthetic dynamic Runtime acceptance",
        }
        data["fields"] = [
            {
                "id": str(field_id),
                "name": field_name,
                "field_type": kind,
                "required": True,
                "source": {"kind": "PlatformOwned"},
            }
        ]
        data["ui_fields"] = [{"field_id": str(field_id), "label": field_name, "editable": True}]
        root = Element("definitions", {"xmlns": "http://www.omg.org/spec/BPMN/20100524/MODEL"})
        process = SubElement(root, "process", {"id": "generated"})
        SubElement(process, "startEvent", {"id": "start"})
        nodes: list[dict[str, Any]] = [{"id": "start", "name": "开始", "kind": "start"}]
        for node_id, label in zip(node_ids, steps, strict=True):
            SubElement(process, "userTask", {"id": node_id})
            nodes.append(
                {
                    "id": node_id,
                    "name": label,
                    "kind": "human_task",
                    "role_need": "Existing reviewer",
                }
            )
        SubElement(process, "endEvent", {"id": "end"})
        nodes.append({"id": "end", "name": "结束", "kind": "end"})
        path = ("start", *node_ids, "end")
        for index, (source, target) in enumerate(pairwise(path)):
            SubElement(
                process,
                "sequenceFlow",
                {"id": f"flow{index}", "sourceRef": source, "targetRef": target},
            )
        data["workflow"].update(bpmn_xml=tostring(root, encoding="unicode"), nodes=nodes)
        initial_id = data["statuses"][0]["id"]
        data["statuses"] = [
            {
                "id": initial_id,
                "code": "initial",
                "label": statuses[0],
                "initial": True,
            },
            {"id": str(active_id), "code": "active", "label": statuses[1]},
            {
                "id": str(final_id),
                "code": "terminal",
                "label": statuses[2],
                "terminal": True,
            },
        ]
        data["runtime_definition"] = {
            "human_tasks": [
                {
                    "node_id": node_id,
                    "assignment": assignee,
                    "actions": [
                        {
                            "action": "complete",
                            "actor": "participant" if mode == "multi_person" else "assignee",
                            "outcome": "verified",
                        }
                    ],
                    "editable_field_ids": [str(field_id)],
                    "forbid_self_approval": True,
                }
                for node_id in node_ids
            ],
            "status_mappings": [
                {
                    "event": "task.completed",
                    "workflow_node_id": node_ids[0],
                    "outcome": "verified",
                    "from_id": initial_id,
                    "to_id": str(active_id),
                },
                {
                    "event": "instance.completed",
                    "from_id": str(active_id),
                    "to_id": str(final_id),
                },
            ],
        }
        if mode == "pool":
            for task in data["runtime_definition"]["human_tasks"]:
                task["actions"].append({"action": "claim", "actor": "candidate"})

    scenario = aggregation_scenario(runtime_database, mode, configure_extra=configure)
    grant_query_read(scenario)
    grant_query_read(scenario, "business_resource")
    queries = RuntimeQueries(scenario.actions, PostgresRuntimeDiagnostics(runtime_database))
    engine = WorkflowEngineAdapter(
        os.environ["S3_FLOWABLE_URL"],
        os.environ["S3_FLOWABLE_USER"],
        os.environ["S3_FLOWABLE_PASSWORD"],
    )
    repo = scenario.actions.human.runtime
    dispatcher = RuntimeDispatcher(repo, engine, scenario.authorization)
    deployment = scenario.runtime.deploy(
        scenario.version.business_id,
        scenario.version.id,
        actor_id=scenario.applicant,
        key="dynamic-deploy",
        trace_id=uuid4(),
    )
    assert dispatcher.dispatch(deployment.id).state == "succeeded"
    request = BusinessStart(
        deployment_id=deployment.target_id,
        source="admin_test",
        idempotency_key="dynamic-start",
        fields={str(field_id): value},
    )
    start = scenario.runtime.start(request, actor_id=scenario.applicant, trace_id=uuid4())
    assert scenario.runtime.start(request, actor_id=scenario.applicant, trace_id=uuid4()) == start
    assert dispatcher.dispatch(start.id).state == "succeeded"
    # Publish no release: a separately authored Frozen TEST version must not retarget old work.
    from agent_platform_api.persistence.business_resources import (
        PostgresModelingResourceCatalog,
    )

    modeling = ModelingService(
        PostgresBusinessRepository(runtime_database),
        catalog=PostgresModelingResourceCatalog(runtime_database),
    )
    draft = modeling.get(scenario.version.business_id)
    revised = draft.blueprint.model_dump(mode="json")
    revised["workflow"]["revision"] += 1
    revised["ui_fields"][0]["label"] = "新版本字段"
    saved = modeling.save(
        draft.id,
        draft.revision,
        Blueprint.model_validate(revised),
        actor_id=scenario.applicant,
        trace_id=uuid4(),
    )
    newer = modeling.freeze(saved.id, saved.revision, actor_id=scenario.applicant, trace_id=uuid4())
    new_deployment = scenario.runtime.deploy(
        newer.business_id,
        newer.id,
        actor_id=scenario.applicant,
        key="new-version",
        trace_id=uuid4(),
    )
    assert dispatcher.dispatch(new_deployment.id).state == "succeeded"
    assert newer.id != scenario.version.id
    original_instance = repo.instance(start.target_id)
    assert original_instance.version_id == scenario.version.id
    assert (
        original_instance.definition_id != repo.deployment(new_deployment.target_id).definition_id
    )
    assert modeling.version(scenario.version.business_id, scenario.version.id) == scenario.version
    if mode == "designated":
        import re
        import time

        project = os.environ["S3_GATE_PROJECT"]
        env_file = Path(os.environ["S3_GATE_ENVFILE"]).resolve()
        root = Path(__file__).resolve().parents[2]
        assert re.fullmatch(r"wf-gate-[a-f0-9]{12}", project)
        assert env_file == root / ".local" / "workflow-gate" / project / "compose.env"
        assert os.environ["S3_FLOWABLE_URL"] == workflow_gate_endpoint()
        assert original_instance.process_instance_id
        original_tasks = engine.tasks(original_instance.process_instance_id, str(uuid4()))
        assert original_tasks.error is None and len(original_tasks.records) == 1
        subprocess.run(
            [
                "docker",
                "compose",
                "--env-file",
                str(env_file),
                "-p",
                project,
                "-f",
                str(root / "infra" / "compose.yaml"),
                "restart",
                "flowable",
            ],
            check=True,
            capture_output=True,
            timeout=45,
        )
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            if engine.health(str(uuid4())).error is None:
                break
            time.sleep(0.25)
        else:
            pytest.fail("Owned TEST Flowable did not recover within the bounded restart gate")
        assert (
            PostgresRuntimeRepository(runtime_database).instance(start.target_id)
            == original_instance
        )
        restored_tasks = engine.tasks(original_instance.process_instance_id, str(uuid4()))
        assert restored_tasks.error is None and restored_tasks.records == original_tasks.records
    observer, worker = (
        TaskObserver(scenario.actions.human, engine),
        TaskDispatcher(scenario.actions, engine),
    )
    human = Subject(scenario.humans[0], SubjectKind.HUMAN)
    task_ids = []
    for node_id in node_ids:
        (task,) = observer.synchronize(start.target_id)
        task_ids.append(task.id)
        assert task.node_id == node_id
        if mode == "pool":
            assert task.state == "unclaimed" and human.id in task.candidate_ids
            claimed = scenario.submit(task.id, human.id, "claim")
            assert worker.dispatch(claimed.id).state == "succeeded"
            task = scenario.actions.human.tasks.task(task.id)
        assert task.participants[0].user_id in scenario.humans[:2]
        view = queries.interaction(task.id, human)
        assert (
            view.summary.business_name == business_name
            and view.summary.version_id == scenario.version.id
        )
        assert view.fields[0].label == field_name and view.fields[0].value == value
        assert {action.action for action in view.actions if action.enabled} == {"complete"}
        assert queries.my_work(human) == queries.my_work(
            human, business_id=scenario.version.business_id
        )
        with pytest.raises(AccessDeniedError):
            scenario.submit(task.id, scenario.humans[2])
        if mode == "multi_person":
            additional = scenario.submit(task.id, scenario.humans[1])
            assert worker.dispatch(additional.id).state == "succeeded"
            task = scenario.actions.human.tasks.task(task.id)
            assert task.state != "completed"
        action = scenario.submit(task.id, human.id)
        with pytest.raises(RuntimeConflict):
            scenario.submit(task.id, human.id, revision=task.revision)
        assert worker.dispatch(action.id).state == "succeeded"
        assert worker.dispatch(action.id).state == "succeeded"
        assert repo.instance(start.target_id).business_status_id == active_id
        assert scenario.actions.human.tasks.task(task.id).state == "completed"
    lifecycle = RuntimeObserver(
        repo,
        scenario.actions.human.versions,
        PostgresRuntimeObservations(runtime_database),
        engine,
    )
    assert lifecycle.synchronize(start.target_id).error_code is None
    applicant = Subject(scenario.applicant, SubjectKind.HUMAN)
    detail = queries.instance_detail(start.target_id, applicant)
    assert detail.summary.workflow_state == "completed"
    assert detail.summary.business_status_label == statuses[2]
    assert detail.summary.version_id == scenario.version.id
    assert detail.fields[0].value == value
    history = queries.timeline(start.target_id, applicant)
    assert sum(event.event_type == "task.completed" for event in history.events) == len(steps)
    assert sum(event.event_type == "business.status_changed" for event in history.events) == 2
    assert sum(event.event_type == "instance.completed" for event in history.events) == 1
    assert {event.id for event in history.events} <= {event.id for event in repo.outbox()}
    assert {task.id for task in queries.my_work(human).items} == set(task_ids)


class LostResponseEngine:
    """Fault injection drops successful responses, not real engine execution."""

    def __init__(self, engine: WorkflowEngineAdapter) -> None:
        self.engine = engine

    def deploy(self, xml: str, trace_id: str) -> EngineResult:
        result = self.engine.deploy(xml, trace_id)
        return (
            result
            if result.error
            else EngineResult(trace_id, error=EngineError("engine_timeout", True))
        )

    def definitions(self, deployment_id: str, trace_id: str) -> EngineResult:
        return self.engine.definitions(deployment_id, trace_id)

    def start(self, definition_id: str, business_key: str, trace_id: str) -> EngineResult:
        result = self.engine.start(definition_id, business_key, trace_id)
        return (
            result
            if result.error
            else EngineResult(trace_id, error=EngineError("engine_timeout", True))
        )

    def find_definitions(self, process_key: str, trace_id: str) -> EngineResult:
        return self.engine.find_definitions(process_key, trace_id)

    def find_instances(self, definition_id: str, business_key: str, trace_id: str) -> EngineResult:
        return self.engine.find_instances(definition_id, business_key, trace_id)


@pytest.mark.parametrize("explicit_status_mapping", [False, True])
def test_real_return_supplement_loop_then_engine_timer(
    runtime_database: str,
    explicit_status_mapping: bool,
) -> None:
    import time
    from typing import Any
    from uuid import UUID

    from agent_platform_api.authorization.domain import Subject, SubjectKind
    from agent_platform_api.authorization.errors import AccessDeniedError
    from agent_platform_api.persistence.runtime_diagnostics import (
        PostgresRuntimeDiagnostics,
    )
    from agent_platform_api.runtime.queries import RuntimeQueries
    from agent_platform_api.runtime.task_dispatch import TaskDispatcher
    from agent_platform_api.runtime.task_observer import TaskObserver
    from runtime_aggregation_fixtures import aggregation_scenario
    from runtime_graph_fixtures import return_timer_blueprint
    from test_runtime_queries import grant_query_read

    elapsed_id, final_id = uuid4(), uuid4()

    def configure(data: dict[str, Any], role: UUID) -> None:
        graph = return_timer_blueprint()
        reviewer = data["runtime_definition"]["human_tasks"][0]["assignment"]
        editable = data["runtime_definition"]["human_tasks"][0]["editable_field_ids"]
        data["workflow"] = graph["workflow"]
        data["runtime_definition"] = graph["runtime_definition"]
        data["runtime_definition"]["human_tasks"][0]["assignment"] = reviewer
        for task in data["runtime_definition"]["human_tasks"]:
            task["editable_field_ids"] = editable
        for node in data["workflow"]["nodes"]:
            if node["kind"] == "human_task":
                node["role_need"] = "Existing reviewer"
            if node["kind"] == "timer":
                node["timer_duration_seconds"] = 10
        data["workflow"]["bpmn_xml"] = data["workflow"]["bpmn_xml"].replace("PT2S", "PT10S")
        if explicit_status_mapping:
            data["statuses"].extend(
                [
                    {"id": str(elapsed_id), "code": "elapsed", "label": "Elapsed"},
                    {
                        "id": str(final_id),
                        "code": "verified",
                        "label": "Verified",
                        "terminal": True,
                    },
                ]
            )
            data["runtime_definition"]["status_mappings"] = [
                {
                    "event": "timer.fired",
                    "from_id": data["statuses"][0]["id"],
                    "to_id": str(elapsed_id),
                    "workflow_node_id": "wait",
                },
                {
                    "event": "instance.completed",
                    "from_id": str(elapsed_id),
                    "to_id": str(final_id),
                },
            ]

    scenario = aggregation_scenario(runtime_database, "designated", configure_extra=configure)
    grant_query_read(scenario)
    grant_query_read(scenario, "business_resource")
    queries = RuntimeQueries(scenario.actions, PostgresRuntimeDiagnostics(runtime_database))
    engine = WorkflowEngineAdapter(
        os.environ["S3_FLOWABLE_URL"],
        os.environ["S3_FLOWABLE_USER"],
        os.environ["S3_FLOWABLE_PASSWORD"],
    )
    repo = scenario.actions.human.runtime
    dispatcher = RuntimeDispatcher(repo, engine, scenario.authorization)
    deployment = scenario.runtime.deploy(
        scenario.version.business_id,
        scenario.version.id,
        actor_id=scenario.applicant,
        key="deploy-loop",
        trace_id=uuid4(),
    )
    assert dispatcher.dispatch(deployment.id).state == "succeeded"
    start_form = queries.start_interaction(
        deployment.target_id, Subject(scenario.applicant, SubjectKind.HUMAN)
    )
    assert start_form.deployment.version_id == scenario.version.id and start_form.deployment.ready
    start = scenario.runtime.start(
        BusinessStart(deployment_id=deployment.target_id, source="api", idempotency_key="loop"),
        actor_id=scenario.applicant,
        trace_id=uuid4(),
    )
    assert dispatcher.dispatch(start.id).state == "succeeded"
    observer = TaskObserver(scenario.actions.human, engine)
    worker = TaskDispatcher(scenario.actions, engine)
    (review,) = observer.synchronize(start.target_id)
    assert review.node_id == "review" and review.state == "assigned"
    reviewer = Subject(scenario.humans[0], SubjectKind.HUMAN)
    global_work = queries.my_work(reviewer)
    assert global_work == queries.my_work(reviewer, business_id=scenario.version.business_id)
    assert global_work.items == (review,)
    interaction = queries.interaction(review.id, reviewer)
    assert {action.action for action in interaction.actions if action.enabled} == {
        "approve",
        "return",
    }
    returned = scenario.submit(review.id, scenario.humans[0], "return")
    assert worker.dispatch(returned.id).state == "succeeded"
    (supplement,) = observer.synchronize(start.target_id)
    assert supplement.node_id == "supplement" and supplement.state == "assigned"
    assert supplement.participants[0].user_id == scenario.applicant
    assert supplement.instance_id == review.instance_id
    with pytest.raises(AccessDeniedError):
        scenario.submit(supplement.id, scenario.humans[0], "submit")
    field_id = str(scenario.version.blueprint.fields[0].id)
    submitted = scenario.submit(
        supplement.id,
        scenario.applicant,
        "submit",
        fields={field_id: "Supplement verified"},
    )
    assert worker.dispatch(submitted.id).state == "succeeded"
    assert repo.instance(start.target_id).fields[field_id] == "Supplement verified"
    (again,) = observer.synchronize(start.target_id)
    assert again.node_id == "review" and again.id != review.id
    assert again.instance_id == review.instance_id
    assert scenario.actions.human.tasks.task(review.id).state == "completed"
    accepted = scenario.submit(again.id, scenario.humans[0], "approve")
    assert worker.dispatch(accepted.id).state == "succeeded"
    instance = repo.instance(start.target_id)
    assert instance.version_id == scenario.version.id and instance.process_instance_id
    timers = engine.timers(instance.process_instance_id, str(uuid4()))
    assert timers.error is None and len(timers.records) == 1
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        history = engine.instance(instance.process_instance_id, str(uuid4()), history=True)
        assert history.error is None
        if history.records[0].ended:
            break
        time.sleep(0.2)  # Test observation only; the real engine owns Timer scheduling.
    assert history.records[0].ended
    assert (
        repo.instance(instance.id).business_status_id == scenario.version.blueprint.statuses[0].id
    )
    from agent_platform_api.persistence.runtime_observations import (
        PostgresRuntimeObservations,
    )
    from agent_platform_api.runtime.observation import RuntimeObserver

    lifecycle = RuntimeObserver(
        repo,
        scenario.actions.human.versions,
        PostgresRuntimeObservations(runtime_database),
        engine,
    )
    observed = lifecycle.synchronize(instance.id)
    assert observed.error_code is None, observed
    assert repo.instance(instance.id).workflow_state == "completed"
    assert repo.instance(instance.id).business_status_id == (
        final_id if explicit_status_mapping else scenario.version.blueprint.statuses[0].id
    )
    events = repo.events(instance.id)
    fired = [event for event in events if event.event_type == "timer.fired"]
    assert len(fired) == 1 and fired[0].node_id == "wait"
    assert len([event for event in events if event.event_type == "instance.completed"]) == 1
    transitions = [event for event in events if event.event_type == "business.status_changed"]
    assert len(transitions) == (2 if explicit_status_mapping else 0)
    assert {event.id for event in events} <= {event.id for event in repo.outbox()}
    lifecycle.synchronize(instance.id)
    assert repo.events(instance.id) == events
    timeline = queries.timeline(instance.id, Subject(scenario.applicant, SubjectKind.HUMAN))
    assert {event.id for event in timeline.events} == {event.id for event in events}
    assert (
        queries.instance_detail(
            instance.id, Subject(scenario.applicant, SubjectKind.HUMAN)
        ).summary.workflow_state
        == "completed"
    )
    assert {task.id for task in queries.my_work(reviewer).items} >= {
        review.id,
        again.id,
    }


@pytest.mark.parametrize("mode", ["designated", "multi_person", "any_one"])
@pytest.mark.parametrize("placement", [None, "before", "after", "parallel"])
def test_real_required_work_aggregation(
    runtime_database: str,
    mode: str,
    placement: str | None,
) -> None:
    from agent_platform_api.authorization.errors import AccessDeniedError
    from agent_platform_api.runtime.domain import RuntimeConflict
    from agent_platform_api.runtime.task_dispatch import TaskDispatcher
    from agent_platform_api.runtime.task_observer import TaskObserver
    from runtime_aggregation_fixtures import aggregation_scenario

    scenario = aggregation_scenario(runtime_database, mode, placement)
    repo = scenario.actions.human.runtime
    engine = WorkflowEngineAdapter(
        os.environ["S3_FLOWABLE_URL"],
        os.environ["S3_FLOWABLE_USER"],
        os.environ["S3_FLOWABLE_PASSWORD"],
    )
    dispatcher = RuntimeDispatcher(repo, engine, scenario.authorization)
    deployment = scenario.runtime.deploy(
        scenario.version.business_id,
        scenario.version.id,
        actor_id=scenario.applicant,
        key="deploy",
        trace_id=uuid4(),
    )
    assert dispatcher.dispatch(deployment.id).state == "succeeded"
    start = scenario.runtime.start(
        BusinessStart(deployment_id=deployment.target_id, source="api", idempotency_key="start"),
        actor_id=scenario.applicant,
        trace_id=uuid4(),
    )
    assert dispatcher.dispatch(start.id).state == "succeeded"
    (task,) = TaskObserver(scenario.actions.human, engine).synchronize(start.target_id)
    assert task.state == "assigned"
    instance = repo.instance(start.target_id)
    assert instance.process_instance_id is not None
    first, second, added = scenario.humans
    worker = TaskDispatcher(scenario.actions, engine)

    def act(actor, action="complete", target=None):
        receipt = scenario.submit(task.id, actor, action, target)
        assert worker.dispatch(receipt.id).state == "succeeded"
        current = scenario.actions.human.tasks.task(task.id)
        observed = engine.read_task(task.engine_task_id, str(uuid4()), history=True)
        assert observed.error is None and len(observed.records) == 1
        assert observed.records[0].ended == (current.state == "completed")
        return current

    if placement:
        assert act(first, "add_participant", added).state == "in_progress"
        if placement in ("before", "after"):
            with pytest.raises(RuntimeConflict):
                scenario.submit(task.id, first if placement == "before" else added)
        if placement == "before":
            act(added)
    current = act(first)
    completed_first = next(p for p in current.participants if p.user_id == first)
    if mode == "multi_person":
        assert current.state == "in_progress"
        current = act(second)
    elif mode == "any_one":
        assert next(p for p in current.participants if p.user_id == second).state == "closed"
        with pytest.raises((RuntimeConflict, AccessDeniedError)):
            scenario.submit(task.id, second)
    if placement in ("after", "parallel"):
        assert current.state == "in_progress"
        current = act(added)
    assert current.state == "completed"
    assert next(p for p in current.participants if p.user_id == first) == completed_first
    history = engine.instance(instance.process_instance_id, str(uuid4()), history=True)
    assert history.error is None and history.records[0].ended
    assert history.records[0].definition_id == instance.definition_id
    assert (
        repo.instance(instance.id).business_status_id == scenario.version.blueprint.statuses[0].id
    )


def test_frozen_version_deploys_and_starts_through_real_platform_dispatch(
    runtime_database: str,
) -> None:
    identities = IdentityService(PostgresIdentityRepository(runtime_database))
    administrator, actor = (
        identities.create_platform_user(),
        identities.create_platform_user(),
    )
    identities.register_identity_provider(name="Synthetic", issuer="https://runtime.example.test")
    identities.bind_identity(
        platform_user_id=administrator.id,
        issuer="https://runtime.example.test",
        subject="admin",
    )
    access = PostgresAccessRepository(runtime_database)
    access.bootstrap(administrator.id, trusted_issuer="https://runtime.example.test")
    platform_roles = PlatformRoleService(PostgresPlatformRoleRepository(runtime_database))
    role = platform_roles.create_role(code="deployer", name="TEST deployer")
    platform_roles.assign_user(role.id, actor.id)
    access.replace_role_policies(
        PermissionDomain.PLATFORM,
        role.id,
        (
            PermissionPolicy(
                uuid4(),
                role.id,
                PermissionDomain.PLATFORM,
                "deploy",
                "workflow_deployment",
                DecisionEffect.ALLOW,
                environment="TEST",
            ),
        ),
        expected_version=1,
        actor_id=administrator.id,
    )
    versions = PostgresBusinessRepository(runtime_database)
    modeling = ModelingService(versions)
    data = structurally_ready_blueprint().model_dump(mode="json")
    data.update(
        schema_version="2",
        runtime_definition={"human_tasks": [], "status_mappings": []},
    )
    business = modeling.create(Blueprint.model_validate(data), actor_id=actor.id, trace_id=uuid4())
    version = modeling.freeze(business.id, 1, actor_id=actor.id, trace_id=uuid4())
    roles = BusinessRoleService(PostgresBusinessRoleRepository(runtime_database))
    starter = roles.create_role(code="starter", name="Starter")
    roles.assign_user(starter.id, actor.id)
    access.replace_role_policies(
        PermissionDomain.BUSINESS,
        starter.id,
        (
            PermissionPolicy(
                uuid4(),
                starter.id,
                PermissionDomain.BUSINESS,
                "execute",
                "business_resource",
                DecisionEffect.ALLOW,
                environment="TEST",
                business_id=business.id,
                business_version_id=version.id,
            ),
        ),
        expected_version=2,
        actor_id=administrator.id,
    )
    repo = PostgresRuntimeRepository(runtime_database)
    runtime = RuntimeService(repo, versions)
    engine = WorkflowEngineAdapter(
        os.environ["S3_FLOWABLE_URL"],
        os.environ["S3_FLOWABLE_USER"],
        os.environ["S3_FLOWABLE_PASSWORD"],
    )
    authorizer = RuntimeAuthorization(
        access,
        PostgresPrincipalDirectory(runtime_database),
        AuthorizationService(CasbinAuthorizationEngine()),
    )
    dispatcher = RuntimeDispatcher(repo, engine, authorizer)
    command = runtime.deploy(
        business.id, version.id, actor_id=actor.id, key="deploy", trace_id=uuid4()
    )
    deployed = dispatcher.dispatch(command.id)
    assert deployed.state == "succeeded", deployed
    mapping = repo.deployment(command.target_id)
    assert mapping.definition_id and mapping.engine_deployment_id
    start = runtime.start(
        BusinessStart(deployment_id=mapping.id, source="api", idempotency_key="start"),
        actor_id=actor.id,
        trace_id=uuid4(),
    )
    started = dispatcher.dispatch(start.id)
    assert started.state == "succeeded", started
    assert dispatcher.dispatch(start.id) == started
    instance = PostgresRuntimeRepository(runtime_database).instance(start.target_id)
    assert instance.process_instance_id and instance.definition_id == mapping.definition_id
    observed = engine.instance(instance.process_instance_id, str(uuid4()), history=True)
    assert observed.error is None and len(observed.records) == 1
    assert observed.records[0].definition_id == mapping.definition_id and observed.records[0].ended
    assert instance.workflow_state == "completed"
    assert instance.business_status_id == version.blueprint.statuses[0].id
    assert versions.version(business.id, version.id) == version
    lossy = RuntimeDispatcher(repo, LostResponseEngine(engine), authorizer)
    uncertain = runtime.deploy(
        business.id, version.id, actor_id=actor.id, key="lost-deploy", trace_id=uuid4()
    )
    assert lossy.dispatch(uncertain.id).state == "outcome_unknown"
    recovered = lossy.reconcile(uncertain.id)
    assert recovered.state == "succeeded", recovered
    deployment = repo.deployment(uncertain.target_id)
    definitions = engine.find_definitions(deployment.process_key, str(uuid4()))
    assert definitions.error is None and len(definitions.records) == 1
    pending = runtime.start(
        BusinessStart(deployment_id=deployment.id, source="api", idempotency_key="lost-start"),
        actor_id=actor.id,
        trace_id=uuid4(),
    )
    assert lossy.dispatch(pending.id).state == "outcome_unknown"
    restored = lossy.reconcile(pending.id)
    assert restored.state == "succeeded", restored
    restored_instance = repo.instance(pending.target_id)
    assert restored_instance.process_instance_id and restored_instance.workflow_state == "completed"
    matches = engine.find_instances(
        restored_instance.definition_id, str(restored_instance.id), str(uuid4())
    )
    assert matches.error is None and len(matches.records) == 1
    queued = runtime.deploy(
        business.id, version.id, actor_id=actor.id, key="worker-cli", trace_id=uuid4()
    )
    environment = os.environ.copy()
    environment.update(
        PLATFORM_DATABASE_URL=runtime_database,
        FLOWABLE_REST_URL=os.environ["S3_FLOWABLE_URL"],
        FLOWABLE_ADMIN_USER=os.environ["S3_FLOWABLE_USER"],
        FLOWABLE_ADMIN_PASSWORD=os.environ["S3_FLOWABLE_PASSWORD"],
    )
    worker = subprocess.run(
        [sys.executable, str(Path(__file__).with_name("worker.py"))],
        env=environment,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert worker.returncode == 0, "bounded worker failed (provider output withheld)"
    assert repo.receipt(queued.id).state == "succeeded"
    assert str(queued.id) in worker.stdout
    from agent_platform_api.persistence.task_repository import PostgresTaskRepository
    from runtime_fixtures import freeze_human_workflow

    reviewer = identities.create_platform_user()
    human_version, reviewer_role_id = freeze_human_workflow(runtime_database, actor.id, reviewer.id)
    roles.assign_user(reviewer_role_id, reviewer.id)
    access.replace_role_policies(
        PermissionDomain.BUSINESS,
        reviewer_role_id,
        (
            PermissionPolicy(
                uuid4(),
                reviewer_role_id,
                PermissionDomain.BUSINESS,
                "complete",
                "human_task",
                DecisionEffect.ALLOW,
                environment="TEST",
                business_id=human_version.business_id,
                business_version_id=human_version.id,
            ),
        ),
        expected_version=access.policy_state()[0],
        actor_id=administrator.id,
    )
    prior = tuple(
        replace(policy, id=uuid4())
        for policy in access.policy_snapshot().policies
        if policy.role_id == starter.id
    )
    access.replace_role_policies(
        PermissionDomain.BUSINESS,
        starter.id,
        (
            *prior,
            PermissionPolicy(
                uuid4(),
                starter.id,
                PermissionDomain.BUSINESS,
                "execute",
                "business_resource",
                DecisionEffect.ALLOW,
                environment="TEST",
                business_id=human_version.business_id,
                business_version_id=human_version.id,
            ),
        ),
        expected_version=access.policy_state()[0],
        actor_id=administrator.id,
    )
    human_deploy = runtime.deploy(
        human_version.business_id,
        human_version.id,
        actor_id=actor.id,
        key="human-deploy",
        trace_id=uuid4(),
    )
    assert dispatcher.dispatch(human_deploy.id).state == "succeeded"
    human_start = runtime.start(
        BusinessStart(
            deployment_id=human_deploy.target_id,
            source="api",
            idempotency_key="human-start",
        ),
        actor_id=actor.id,
        trace_id=uuid4(),
    )
    assert dispatcher.dispatch(human_start.id).state == "succeeded"
    human_instance = repo.instance(human_start.target_id)
    assert human_instance.process_instance_id is not None
    engine_tasks = engine.tasks(human_instance.process_instance_id, str(uuid4()))
    assert engine_tasks.error is None and len(engine_tasks.records) == 1
    observed_worker = subprocess.run(
        [sys.executable, str(Path(__file__).with_name("worker.py"))],
        env=environment,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert observed_worker.returncode == 0, "task observer worker failed (provider output withheld)"
    task = PostgresTaskRepository(runtime_database).find_engine_task(engine_tasks.records[0].id)
    assert task is not None and task.state == "assigned" and task.instance_id == human_instance.id
    assert task.participants[0].user_id == reviewer.id
    assert any(event.event_type == "task.created" for event in repo.events(human_instance.id))
    from agent_platform_api.authorization.domain import Subject, SubjectKind
    from agent_platform_api.persistence.runtime_people import PostgresRuntimePeople
    from agent_platform_api.persistence.task_command_repository import (
        PostgresTaskCommandRepository,
    )
    from agent_platform_api.runtime.task_action_service import TaskActionService
    from agent_platform_api.runtime.task_dispatch import TaskDispatcher
    from agent_platform_api.runtime.task_service import HumanTaskService
    from agent_platform_api.runtime.tasks import TaskActionRequest

    task_actions = TaskActionService(
        HumanTaskService(
            PostgresTaskRepository(runtime_database),
            repo,
            versions,
            PostgresRuntimePeople(runtime_database),
            authorizer,
        ),
        PostgresTaskCommandRepository(runtime_database),
    )
    action = task_actions.submit(
        task.id,
        TaskActionRequest(
            action="complete",
            expected_revision=task.revision,
            idempotency_key="real-complete",
            confirmed=True,
        ),
        subject=Subject(reviewer.id, SubjectKind.HUMAN),
        trace_id=uuid4(),
    )

    class LostTaskResponse:
        def read_task(self, task_id: str, trace_id: str, *, history: bool = False) -> EngineResult:
            return engine.read_task(task_id, trace_id, history=history)

        def complete_task(
            self,
            task_id: str,
            outcome: str,
            marker: str,
            command_id: str,
            trace_id: str,
        ) -> EngineResult:
            actual = engine.complete_task(task_id, outcome, marker, command_id, trace_id)
            assert actual.error is None, actual
            return EngineResult(trace_id, error=EngineError("injected_response_loss", True))

        def completion_marker(self, instance_id: str, marker: str, trace_id: str) -> EngineResult:
            return engine.completion_marker(instance_id, marker, trace_id)

    uncertain_action = TaskDispatcher(task_actions, LostTaskResponse()).dispatch(action.id)
    assert uncertain_action.state == "outcome_unknown", uncertain_action
    assert PostgresTaskRepository(runtime_database).task(task.id).state == "assigned"
    reconcile_worker = subprocess.run(
        [sys.executable, str(Path(__file__).with_name("worker.py"))],
        env=environment,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert reconcile_worker.returncode == 0, (
        "task recovery worker failed (provider output withheld)"
    )
    assert repo.receipt(action.id).state == "succeeded"
    completed = PostgresTaskRepository(runtime_database).task(task.id)
    assert completed.state == "completed" and completed.participants[0].outcome == "accepted"
    assert completed.id == task.id and completed.instance_id == human_instance.id
    assert repo.instance(human_instance.id).business_status_id == human_instance.business_status_id
    assert any(event.event_type == "task.completed" for event in repo.events(human_instance.id))

    from typing import Any
    from uuid import UUID

    from agent_platform_api.business.domain import TaskActionName
    from agent_platform_api.runtime.task_observer import TaskObserver

    handlers = [
        reviewer,
        identities.create_platform_user(),
        identities.create_platform_user(),
    ]

    def pool_definition(data: dict[str, Any], role_id: UUID) -> None:
        node = data["runtime_definition"]["human_tasks"][0]
        scope = {"role_ids": [str(role_id)]}
        node["assignment"] = {"mode": "pool", "user_ids": [], "scope": scope}
        node["actions"] = [
            {"action": "claim", "actor": "candidate"},
            {"action": "release", "actor": "assignee"},
            {"action": "transfer", "actor": "assignee", "target_scope": scope},
            {"action": "delegate", "actor": "assignee", "target_scope": scope},
            {"action": "cancel", "actor": "assignee"},
            {"action": "withdraw", "actor": "applicant"},
            {
                "action": "complete",
                "actor": "assignee",
                "additional_actors": ["delegate"],
                "outcome": "accepted",
            },
        ]

    pool_version, pool_role = freeze_human_workflow(
        runtime_database, actor.id, reviewer.id, configure=pool_definition
    )
    for handler in handlers:
        roles.assign_user(pool_role, handler.id)
    access.replace_role_policies(
        PermissionDomain.BUSINESS,
        pool_role,
        tuple(
            PermissionPolicy(
                uuid4(),
                pool_role,
                PermissionDomain.BUSINESS,
                effect,
                "human_task",
                DecisionEffect.ALLOW,
                environment="TEST",
                business_id=pool_version.business_id,
                business_version_id=pool_version.id,
            )
            for effect in (
                "read",
                "claim",
                "release",
                "transfer",
                "delegate",
                "complete",
                "cancel",
            )
        ),
        expected_version=access.policy_state()[0],
        actor_id=administrator.id,
    )
    prior = tuple(
        replace(policy, id=uuid4())
        for policy in access.policy_snapshot().policies
        if policy.role_id == starter.id
    )
    access.replace_role_policies(
        PermissionDomain.BUSINESS,
        starter.id,
        (
            *prior,
            PermissionPolicy(
                uuid4(),
                starter.id,
                PermissionDomain.BUSINESS,
                "execute",
                "business_resource",
                DecisionEffect.ALLOW,
                environment="TEST",
                business_id=pool_version.business_id,
                business_version_id=pool_version.id,
            ),
        ),
        expected_version=access.policy_state()[0],
        actor_id=administrator.id,
    )
    pool_deploy = runtime.deploy(
        pool_version.business_id,
        pool_version.id,
        actor_id=actor.id,
        key="pool-deploy",
        trace_id=uuid4(),
    )
    assert dispatcher.dispatch(pool_deploy.id).state == "succeeded"
    pool_start = runtime.start(
        BusinessStart(
            deployment_id=pool_deploy.target_id,
            source="api",
            idempotency_key="pool-start",
        ),
        actor_id=actor.id,
        trace_id=uuid4(),
    )
    assert dispatcher.dispatch(pool_start.id).state == "succeeded"
    (pool_task,) = TaskObserver(task_actions.human, engine).synchronize(pool_start.target_id)
    assert pool_task.state == "unclaimed"
    real_tasks = TaskDispatcher(task_actions, engine)

    def apply_action(effect: TaskActionName, human: UUID, target: UUID | None = None) -> None:
        current = task_actions.human.tasks.task(pool_task.id)
        queued = task_actions.submit(
            pool_task.id,
            TaskActionRequest(
                action=effect,
                expected_revision=current.revision,
                idempotency_key=str(uuid4()),
                confirmed=True,
                target_user_id=target,
            ),
            subject=Subject(human, SubjectKind.HUMAN),
            trace_id=uuid4(),
        )
        result = real_tasks.dispatch(queued.id)
        assert result.state == "succeeded", result

    apply_action("claim", handlers[0].id)
    apply_action("release", handlers[0].id)
    apply_action("claim", handlers[0].id)
    apply_action("transfer", handlers[0].id, handlers[1].id)
    apply_action("delegate", handlers[1].id, handlers[2].id)
    delegated = engine.read_task(pool_task.engine_task_id, str(uuid4()))
    assert delegated.error is None and len(delegated.records) == 1
    assert delegated.records[0].owner == str(handlers[1].id)
    assert delegated.records[0].assignee == str(handlers[2].id)
    assert delegated.records[0].delegation_state == "pending"
    apply_action("complete", handlers[2].id)
    resolved = engine.read_task(pool_task.engine_task_id, str(uuid4()))
    assert resolved.error is None and resolved.records[0].delegation_state == "resolved"
    assert resolved.records[0].assignee == str(handlers[1].id)
    assert task_actions.human.tasks.task(pool_task.id).state == "in_progress"
    apply_action("complete", handlers[1].id)
    finished_task = engine.read_task(pool_task.engine_task_id, str(uuid4()), history=True)
    assert finished_task.error is None and finished_task.records[0].ended
    assert task_actions.human.tasks.task(pool_task.id).state == "completed"
    prior = tuple(
        replace(policy, id=uuid4())
        for policy in access.policy_snapshot().policies
        if policy.role_id == starter.id
    )
    access.replace_role_policies(
        PermissionDomain.BUSINESS,
        starter.id,
        (
            *prior,
            PermissionPolicy(
                uuid4(),
                starter.id,
                PermissionDomain.BUSINESS,
                "withdraw",
                "human_task",
                DecisionEffect.ALLOW,
                environment="TEST",
                business_id=pool_version.business_id,
                business_version_id=pool_version.id,
            ),
        ),
        expected_version=access.policy_state()[0],
        actor_id=administrator.id,
    )
    completed_pool = task_actions.human.tasks.task(pool_task.id)
    for terminal_action in ("cancel", "withdraw"):
        terminal_start = runtime.start(
            BusinessStart(
                deployment_id=pool_deploy.target_id,
                source="api",
                idempotency_key=terminal_action + "-start",
            ),
            actor_id=actor.id,
            trace_id=uuid4(),
        )
        assert dispatcher.dispatch(terminal_start.id).state == "succeeded"
        (terminal_task,) = TaskObserver(task_actions.human, engine).synchronize(
            terminal_start.target_id
        )
        terminating_actor = actor.id
        if terminal_action == "cancel":
            claim = task_actions.submit(
                terminal_task.id,
                TaskActionRequest(
                    action="claim",
                    expected_revision=terminal_task.revision,
                    idempotency_key="cancel-claim",
                    confirmed=True,
                ),
                subject=Subject(handlers[0].id, SubjectKind.HUMAN),
                trace_id=uuid4(),
            )
            assert real_tasks.dispatch(claim.id).state == "succeeded"
            terminating_actor = handlers[0].id
        current = task_actions.human.tasks.task(terminal_task.id)
        terminate = task_actions.submit(
            current.id,
            TaskActionRequest(
                action=terminal_action,
                expected_revision=current.revision,
                idempotency_key=terminal_action + "-command",
                confirmed=True,
            ),
            subject=Subject(terminating_actor, SubjectKind.HUMAN),
            trace_id=uuid4(),
        )
        assert real_tasks.dispatch(terminate.id).state == "succeeded"
        terminated = repo.instance(terminal_start.target_id)
        assert (
            terminated.workflow_state == "cancelled" and terminated.process_instance_id is not None
        )
        assert task_actions.human.tasks.task(current.id).state == "cancelled"
        history = engine.instance(terminated.process_instance_id, str(uuid4()), history=True)
        assert history.error is None and history.records[0].ended
        assert history.records[0].delete_reason == "platform-command:" + str(terminate.id)
        assert task_actions.human.tasks.task(completed_pool.id) == completed_pool
