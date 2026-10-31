"""Pinned DSH + synthetic SSE + actual isolated PG and fresh-process readback.

Only tools/analyst_core_offline.py supplies this test's explicit artifact/runtime
configuration. The database is newly created; private evidence survives owned cleanup.
The model output is synthetic: this proves the execution/persistence contract, not
the quality or availability of a real supplier. No real credential is used.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from inspect import unwrap
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest
import test_model_configuration_postgres as setup
from pydantic import SecretStr
from test_access_http import access_request, bearer
from test_access_postgres import validated_test_dsn
from test_dsh_host_integration import HostFactory, SocketPlan
from test_dsh_host_integration import host_factory as host_factory
from test_manual_probe_postgres import command
from tools.analyst_core_offline import retained_snapshot

from agent_platform_api.analyst.domain import ProviderAnalystTurn
from agent_platform_api.business.proposals import Interview
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.model_governance.domain import ModelCallSettings, ModelConfiguration

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("S1_TEST_DATABASE_URL") is None,
        reason="explicit isolated PG driver required",
    ),
]


@pytest.fixture(autouse=True)
def require_core_driver(request: pytest.FixtureRequest) -> None:
    if not hasattr(request.config, "analyst_core_options"):
        pytest.skip("run through the explicit core supervisor and pinned DSH artifact")


def equipment_interview() -> Interview:
    fields = [
        {
            "id": str(uuid4()),
            "name": name,
            "code": code,
            "field_type": kind,
            "required": True,
            "classification": "Public",
            "source": {"kind": "PlatformOwned"},
        }
        for name, code, kind in (
            ("设备编号", "equipment_code", "text"),
            ("借用说明", "borrow_reason", "text"),
            ("借用天数", "borrow_days", "integer"),
        )
    ]
    return Interview.model_validate(
        {
            "statement": "建立虚构设备借用草稿；建议演示时由申请人登记，最终登记角色仍待确认。",
            "operations": [
                {
                    "kind": "set_metadata",
                    "value": {"name": "演示设备借用", "purpose": "登记演示设备借用"},
                },
                {
                    "kind": "set_data_schema",
                    "fields": fields,
                    "ui_fields": [
                        {
                            "field_id": item["id"],
                            "label": item["name"],
                            "order": index,
                            "visible": True,
                            "editable": True,
                            "node_ids": ["register"],
                        }
                        for index, item in enumerate(fields)
                    ],
                },
                {
                    "kind": "set_workflow",
                    "value": {
                        "id": str(uuid4()),
                        "revision": 1,
                        "bpmn_xml": '<definitions xmlns="http://www.omg.org/spec/BPMN/20100524/MODEL">'
                        '<process id="borrowing"><startEvent id="submit" name="提交借用说明"/>'
                        '<userTask id="register" name="人工登记"/><endEvent id="end" name="结束"/>'
                        '<sequenceFlow id="s1" sourceRef="submit" targetRef="register"/>'
                        '<sequenceFlow id="s2" sourceRef="register" targetRef="end"/>'
                        "</process></definitions>",
                        "nodes": [
                            {"id": "submit", "name": "提交借用说明", "kind": "start"},
                            {"id": "register", "name": "人工登记", "kind": "human_task"},
                            {"id": "end", "name": "结束", "kind": "end"},
                        ],
                    },
                },
                {
                    "kind": "set_runtime_definition",
                    "value": {
                        "human_tasks": [
                            {
                                "node_id": "register",
                                "assignment": {
                                    "mode": "designated",
                                    "applicant": True,
                                    "user_ids": [],
                                },
                                "actions": [
                                    {
                                        "action": "complete",
                                        "actor": "assignee",
                                        "outcome": "registered",
                                    }
                                ],
                                "forbid_self_approval": False,
                                "editable_field_ids": [item["id"] for item in fields],
                            }
                        ],
                        "status_mappings": [],
                    },
                },
                {
                    "kind": "detect_need",
                    "value": {"kind": "business_role", "description": "设备借用登记人（待确认）"},
                },
            ],
        }
    )


def test_configured_multiturn_proposal_confirm_and_database_restart(
    request: pytest.FixtureRequest,
    host_factory: HostFactory,
) -> None:
    options = getattr(request.config, "analyst_core_options", None)
    assert isinstance(options, dict), "explicit isolated core driver required"
    evidence = Path(options["evidence"])
    dsn = options.get("owned_dsn") or validated_test_dsn(os.environ["S1_TEST_DATABASE_URL"])
    with psycopg.connect(dsn) as connection:
        assert connection.execute(
            "SELECT count(*) FROM information_schema.schemata WHERE schema_name LIKE 'platform_%'"
        ).fetchone() == (0,), "a fresh disposable database is mandatory"
    for runner in (
        setup.MigrationRunner,
        setup.OrganizationMigrationRunner,
        setup.RoleMigrationRunner,
        setup.AccessMigrationRunner,
        setup.BusinessMigrationRunner,
        setup.RuntimeMigrationRunner,
        setup.PublicationMigrationRunner,
        setup.AgentMigrationRunner,
        setup.ModelGovernanceMigrationRunner,
        setup.ModelCredentialMigrationRunner,
        setup.EgressMigrationRunner,
        setup.AnalystMigrationRunner,
        setup.AnalystLifecycleMigrationRunner,
        setup.ProviderExecutionMigrationRunner,
        setup.AnalystProviderMigrationRunner,
        setup.ConnectionProviderMigrationRunner,
    ):
        runner(dsn).up()
    with psycopg.connect(dsn) as connection:
        connection.execute(
            (setup.MIGRATION_ROOT / "0071_model_configuration_binding.up.sql").read_text()
        )
    secured = unwrap(setup.secured_fixture)(dsn)
    role = secured.roles.create_role(code="core-model-menu", name="Synthetic model access")
    secured.roles.assign_user(role.id, secured.reader_id)
    secured.store.replace_role_policies(
        setup.PermissionDomain.PLATFORM,
        role.id,
        (
            setup.PermissionPolicy(
                uuid4(),
                role.id,
                setup.PermissionDomain.PLATFORM,
                "access",
                "menu_models",
                setup.DecisionEffect.ALLOW,
                environment="TEST",
            ),
        ),
        expected_version=secured.store.policy_snapshot().version,
        actor_id=secured.admin_id,
    )
    setup.grant_modeling(secured)
    modeling_role = next(
        item for item in secured.roles.list_roles() if item.code == "analyst-modeler"
    )
    rules = tuple(
        item
        for item in secured.store.policy_snapshot().policies
        if item.role_id == modeling_role.id
    )
    secured.store.replace_role_policies(
        setup.PermissionDomain.PLATFORM,
        modeling_role.id,
        tuple(replace(item, id=uuid4()) for item in rules)
        + tuple(replace(item, id=uuid4(), environment="TEST") for item in rules),
        expected_version=secured.store.policy_snapshot().version,
        actor_id=secured.admin_id,
    )
    actor = setup.Subject(secured.reader_id, setup.SubjectKind.HUMAN)
    metadata = setup.ModelGovernanceService(
        setup.PostgresModelGovernanceRepository(dsn), secured.access
    )
    credentials = setup.ModelCredentialService(
        setup.PostgresCredentialRepository(dsn),
        setup.PlatformCredentialAuthority(secured.access),
        setup.MemoryCredentialStore(),
    )
    model = setup.ModelConfigurationService(metadata, credentials).save(
        None,
        setup.SaveConfiguration(
            configuration=setup.ModelConfiguration(
                name="Offline Analyst fixture",
                provider="DeepSeek",
                model_id="deepseek-flash",
                endpoint="https://api.deepseek.com/chat/completions",
                type="Chat",
                location="cloud",
                environment="TEST",
                call_settings=ModelCallSettings(timeout_seconds=7, max_output_tokens=256),
            ),
            secret=SecretStr("synthetic-key-only"),
        ),
        actor,
        uuid4(),
    )
    assert isinstance(model.configuration, ModelConfiguration)
    tariff = setup.configured().deepseek
    assert tariff is not None
    policy = setup.ModelExecutionPolicy(
        id=uuid4(),
        purpose="configured_model_execution",
        registry_id=model.id,
        execution_approval_reference="Synthetic offline fixture only",
        allow_analyst=True,
        endpoint=model.configuration.endpoint,
        provider=setup.ResourceReference(resource_id=uuid4(), version="1"),
        destination=setup.ResourceReference(resource_id=uuid4(), version="1"),
        budget=setup.ResourceReference(resource_id=uuid4(), version="1"),
        currency="USD",
        max_cost_minor_units=10,
        total_minor_units=10,
        attempt_limit=1,
        deepseek=tariff,
        allowed_addresses=("1.1.1.1",),
        expires_at=datetime.now(UTC) + timedelta(minutes=30),
        approved_by="synthetic fixture",
        approval_reference="No external invocation permission",
    )
    egress = setup.PostgresEgressRepository(dsn)
    egress.save(
        setup.EgressPolicy(
            id=uuid4(),
            revision=1,
            scope="platform",
            environment="TEST",
            destinations=(policy.destination.resource_id,),
            classifications=("Public",),
        ),
        expected=None,
        actor_id=actor.id,
        trace_id=uuid4(),
    )
    probe = SocketPlan("Synthetic connection OK")
    transport = host_factory(probe)
    runtime = setup.ConfiguredModelRuntime(
        dsn, credentials, secured.access, lambda: policy, transport
    )
    accepted = runtime.confirm(
        model.id, command(runtime.offer(model.id, actor, uuid4())), actor, uuid4()
    )
    assert runtime.thread is not None
    runtime.thread.join(20)
    assert not runtime.thread.is_alive()
    qualification = runtime.qualification(model.id, actor, uuid4())
    assert qualification.test is not None
    assert qualification.test.id == accepted.id and qualification.test.status == "passed", (
        transport.diagnostic(probe)
    )
    assert (
        qualification.runtime_eligible
        and qualification.analyst_execution_profile == "business-analyst-max/1"
    )
    assert probe.requests == transport.sent == 1
    assert probe.wire["thinking"] == {"type": "disabled"}
    # A consumed connection-test attempt must not impose an Analyst quota.
    with pytest.raises(setup.CredentialError, match="connection_test_capacity_exceeded"):
        runtime.offer(model.id, actor, uuid4())
    modeling = setup.ModelingService(setup.PostgresBusinessRepository(dsn))
    analyst = setup.AnalystApplication(
        setup.ModelingApplication(secured.access, modeling), setup.PostgresAnalystRepository(dsn)
    )
    provider = setup.ProviderAnalystService(analyst.service, runtime.repository)
    secured.app.state.analyst_application = analyst
    secured.app.state.modeling_service = modeling

    def http(
        method: str, path: str, payload: dict[str, Any] | None = None, expected: int = 200,
    ) -> Any:
        status, body = access_request(secured.app, method, path, payload, bearer("reader-token"))
        assert status == expected, (method, path, status, body)
        return body

    conversation = http(
        "POST",
        "/v1/analyst-conversations",
        {
            "name": "虚构设备借用",
            "goal": "登记演示设备借用",
            "channel": "web",
            "idempotency_key": "core-start",
        },
        201,
    )
    cid, bid = UUID(conversation["id"]), UUID(conversation["business_id"])
    egress.save(
        setup.EgressPolicy(
            id=uuid4(),
            revision=1,
            scope="business",
            business_id=bid,
            environment="TEST",
            destinations=(policy.destination.resource_id,),
            classifications=("Public",),
        ),
        expected=None,
        actor_id=actor.id,
        trace_id=uuid4(),
    )
    base = modeling.get(bid)
    roles_before = secured.roles.list_roles()
    base_path = f"/v1/analyst-conversations/{cid}"

    def send(text: str, key: str) -> UUID:
        payload = {
            "expected_conversation_revision": 1,
            "expected_business_revision": 1,
            "text": text,
            "idempotency_key": key,
        }
        value = http("POST", base_path + "/messages", payload, 202)
        assert http("POST", base_path + "/messages", payload, 202) == value
        return UUID(value["id"])

    def generate(tid: UUID, response: dict[str, Any]) -> tuple[ProviderAnalystTurn, SocketPlan]:
        plan = SocketPlan(
            json.dumps(response, ensure_ascii=False), read_size=97, retain_http_tail=True
        )
        current = host_factory(plan)
        runtime.transport = current
        runtime.run_analyst(model.id, cid, tid, actor, uuid4(), provider)
        result = analyst.repository.turn(cid, tid)
        assert isinstance(result, ProviderAnalystTurn)
        admission = runtime.repository.admission(result.job.provider_admission_id)
        assert admission is not None and admission.configuration.deepseek is not None
        assert admission.configuration.execution_profile == "business-analyst-max/1"
        assert admission.configuration.timeout_seconds == 600
        assert admission.configuration.deepseek.max_tokens == 65536
        assert (plan.requests, current.sent, plan.tail_reads) == (1, 1, 0)
        assert plan.wire["thinking"] == {"type": "enabled"}
        assert plan.wire["reasoning_effort"] == "max"
        return result, plan

    first = send(
        "这是虚构测试业务。提交借用说明→人工登记→结束。先生成提案供确认，角色列为待确认需求，不发布。",
        "core-first",
    )
    questions = ["请确认业务名称与用途。", "是否需要设备编号、借用说明与借用天数表单？"]
    question_set = {
        "schema_version": "analyst-question-set/1",
        "items": [
            {"id": "名称𠮷", "question": questions[0], "options": [
                {"id": "equipment", "label": "设备借用（虚构）",
                 "description": "登记演示设备借用𠮷（虚构）"},
                {"id": "supplies", "label": "物资借用（虚构）"},
            ]},
            {"id": "fields", "question": questions[1], "options": []},
        ],
    }
    first_result, first_plan = generate(first, {
        "kind": "questions", "questions": questions, "question_set": question_set,
    })
    assert first_result.status == "questions" and modeling.get(bid) == base
    assert first_result.provider_result is not None
    assert first_result.provider_result.response.model_dump(mode="json") == {
        "kind": "questions", "questions": questions, "question_set": question_set,
    }
    assert first_result.questions == tuple(questions)
    first_messages = http("GET", base_path + "/messages")
    assert len(first_messages) == 2 and first_messages[-1]["text"] == "\n".join(questions)
    second = send("业务名称和用途确认；需要上述字段和表单，角色暂不创建。", "core-second")
    context = provider.context(analyst.repository.get(cid), second)
    assert any(message.text == "\n".join(questions) for message in context.conversation_history)
    interview = equipment_interview()
    result, second_plan = generate(
        second, {"kind": "interview", "interview": interview.model_dump(mode="json")}
    )
    assert result.status == "proposal" and modeling.get(bid) == base
    proposal = http("GET", base_path + f"/turns/{second}/proposal")
    assert proposal["status"] == "pending"
    assert {item["section"] for item in proposal["diff"]} >= {
        "metadata",
        "fields",
        "ui_fields",
        "workflow",
        "requirements",
    }
    confirm = {
        "proposal_id": proposal["id"],
        "expected_conversation_revision": 1,
        "expected_business_revision": 1,
        "idempotency_key": "core-confirm",
    }
    http(
        "POST",
        base_path + f"/turns/{second}/confirm",
        confirm | {"expected_business_revision": 2, "idempotency_key": "core-stale"},
        409,
    )
    assert modeling.get(bid) == base
    confirmation = http("POST", base_path + f"/turns/{second}/confirm", confirm)
    assert http("POST", base_path + f"/turns/{second}/confirm", confirm) == confirmation
    saved = http("GET", f"/v1/businesses/{bid}/draft")
    assert saved["revision"] == 2
    assert [node["kind"] for node in saved["blueprint"]["workflow"]["nodes"]] == [
        "start",
        "human_task",
        "end",
    ]
    assert len(saved["blueprint"]["fields"]) == len(saved["blueprint"]["ui_fields"]) == 3
    human_tasks = saved["blueprint"]["runtime_definition"]["human_tasks"]
    assert len(human_tasks) == 1 and human_tasks[0]["node_id"] == "register"
    assert set(human_tasks[0]["editable_field_ids"]) == {
        item["id"] for item in saved["blueprint"]["fields"]
    }
    assert saved["blueprint"]["bindings"] == []
    requirements = saved["blueprint"]["requirements"]
    assert len(requirements) == 2
    assert {
        (item["kind"], item["description"], item["source_node_id"]) for item in requirements
    } == {
        ("business_role", "设备借用登记人（待确认）", None),
        ("business_role", "申请人（发起本业务的人）", "register"),
    }
    assert all(item["confirmed"] for item in requirements)
    assert secured.roles.list_roles() == roles_before and modeling.versions(bid) == ()
    assert [row.number for row in modeling.history(bid)] == [1, 2]
    assert probe.requests + first_plan.requests + second_plan.requests == 3
    assert runtime.qualification(model.id, actor, uuid4()).runtime_eligible
    with psycopg.connect(dsn) as connection:
        assert connection.execute(
            "SELECT count(*) FROM platform_model_governance.policy"
        ).fetchone() == (0,)
        started = connection.execute(
            "SELECT pg_postmaster_start_time()::text"
        ).fetchone()
        assert started is not None
        database_started_at = started[0]
        counts = {}
        for name in ("admission", "claim", "completion"):
            count = connection.execute(
                f"SELECT count(*) FROM platform_provider_execution.{name}"
            ).fetchone()
            assert count is not None
            counts[name] = count[0]
        assert counts == {"admission": 3, "claim": 3, "completion": 3}
    turn_ids = [str(first), str(second)]
    retained = retained_snapshot(dsn, str(cid), turn_ids)
    assert retained["turns"] == {
        str(first): first_result.model_dump(mode="json"),
        str(second): result.model_dump(mode="json"),
    }
    messages = http("GET", base_path + "/messages")
    assert messages[:2] == first_messages and len(messages) == 4
    expected = {
        "business_id": str(bid),
        "conversation_id": str(cid),
        "turn_id": str(second),
        "draft_hash": snapshot_hash(saved),
        "confirmation": confirmation,
        "ledger_counts": counts,
        "parent_pid": os.getpid(),
        "database_started_at": database_started_at,
        "turn_ids": turn_ids,
        "retained": retained,
        "messages": messages,
        "conversation": http("GET", base_path),
        "proposal": http("GET", base_path + f"/turns/{second}/proposal"),
    }
    expectation = evidence / "restart-ready.json"
    temporary = expectation.with_suffix(".tmp")
    temporary.write_text(json.dumps(expected, ensure_ascii=False))
    temporary.rename(expectation)
    deadline = time.monotonic() + 180
    while not (evidence / "restart-ack.json").exists():
        assert time.monotonic() < deadline, "disposable database restart was not acknowledged"
        time.sleep(0.2)
    process = subprocess.run(
        [
            sys.executable,
            "-B",
            str(Path(options["root"]) / "tools/analyst_core_offline.py"),
            "--readback",
            str(expectation),
        ],
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert process.returncode == 0, process.stdout + process.stderr
    receipt = json.loads(process.stdout)
    assert receipt["process_id"] != os.getpid() and receipt["readback"] == "PASS"
    assert receipt["retained_turns"] == 2 and receipt["complete_history_and_accounting_equal"]
    assert receipt["retained_hash"] == snapshot_hash(retained)
    (evidence / "acceptance.json").write_text(
        json.dumps(
            {
                "connection": "PASS",
                "probe_quota_not_applied_to_analyst": "PASS",
                "multi_turn_questions_to_full_proposal": "PASS",
                "unconfirmed_draft_unchanged": "PASS",
                "stale_confirmation_rejected": "PASS",
                "idempotent_confirmation_one_revision": "PASS",
                "three_nodes_three_form_fields": "PASS",
                "no_global_roles_or_publication": "PASS",
                "fresh_process_after_database_restart": receipt,
                "ledger_counts": counts,
                "synthetic_dispatches": 3,
                "real_supplier_requests": 0,
            },
            indent=2,
        )
    )
