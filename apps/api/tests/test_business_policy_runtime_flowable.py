"""One disposable real PG/Flowable closure; no supplied DSN or synthetic execution evidence."""

import json
from dataclasses import asdict, dataclass, replace
from uuid import UUID, uuid4

import psycopg
import pytest
from business_policy_fixtures import secured_policy  # noqa: F401
from business_policy_runtime_fixtures import (  # noqa: F401
    runtime_policy,
    workflow_grants,
    workflow_policy,
)
from tools.business_policy_owned_workflow import owned_workflow

from agent_platform_api.agent.action_intents import StartActionInput, TaskActionInput
from agent_platform_api.agent.capability_queries import BusinessCapabilityQueries, QueryInput
from agent_platform_api.agent.errors import PublicationError
from agent_platform_api.agent.publication import CapabilityMapping
from agent_platform_api.authorization.domain import PermissionDomain, ResourceFacts
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.runtime.dispatch import RuntimeDispatcher
from agent_platform_api.runtime.task_observer import TaskObserver

pytestmark = pytest.mark.integration


def prepare(f):
    f.candidates = {}
    for operation, cap in f.caps.items():
        mapping = CapabilityMapping(
            business_id=f.business,
            business_version_id=f.version.id,
            capability_id=UUID(cap["id"]),
            operation={"approve": "task_action", "query": "instance"}.get(operation, operation),
            **(dict(node_id="review", task_action="approve") if operation == "approve" else {}),
        )
        f.candidates[operation] = f.services.publications.prepare(
            mapping, subject=f.applicant, trace_id=uuid4()
        )


def test_real_start_approve_query_publication_exact_snapshot(runtime_policy, request, monkeypatch):  # noqa: F811
    f = workflow_policy(runtime_policy)
    cap = f.version.blueprint.capabilities[0]
    # Definitions, management grants and role membership still give zero execution rights.
    with pytest.raises(AccessDeniedError):
        f.services.testing.authorization.require(
            f.applicant,
            cap,
            ResourceFacts(
                "business_capability",
                PermissionDomain.BUSINESS,
                cap.id,
                environment="TEST",
                business_id=f.business,
                business_version_id=f.version.id,
                owner=f.applicant,
            ),
            uuid4(),
        )
    workflow_grants(f)
    prepare(f)
    with pytest.raises(PublicationError, match="passing_execution_evidence_required"):
        f.services.publications.publish(
            f.candidates["start"].id, subject=f.applicant, trace_id=uuid4()
        )
    with owned_workflow() as target:
        request.node.user_properties.append(("owned_workflow", json.dumps(asdict(target))))
        engine = target.adapter()
        from agent_platform_api import main
        from agent_platform_api.runtime.local_runtime import WorkflowRuntimeConfiguration

        dsn = f.pg.dsn
        config = WorkflowRuntimeConfiguration(dsn, engine, engine, engine, engine, engine)
        with monkeypatch.context() as environment:
            environment.setenv("PLATFORM_DATABASE_URL", dsn)
            environment.setattr(main, "read_bootstrap_configuration_from_environment", lambda: None)
            f.app = main.create_app(
                access_application=f.access,
                business_policy_management_enabled=True,
                business_policy_runtime_enabled=True,
                workflow_runtime=config,
            )
        f.services = f.app.state.publication_services
        f.runtime_service = f.app.state.runtime_service
        f.runtime = f.runtime_service.repository
        worker = f.app.state.workflow_runtime.dispatcher
        deployment = f.runtime_service.deploy(
            f.business, f.version.id, actor_id=f.applicant.id, key="owned-deploy", trace_id=uuid4()
        )
        assert worker.dispatch(deployment.id).state == "succeeded"
        fields = {str(f.version.blueprint.fields[0].id): "（虚构）申请"}
        start_request = StartActionInput(
            deployment_id=deployment.target_id,
            idempotency_key="one-start",
            confirmed=True,
            fields=fields,
        )
        for stranger in (f.outsider, f.reviewer):
            with pytest.raises(AccessDeniedError):
                f.services.actions.enqueue_test(
                    f.candidates["start"].id, start_request, subject=stranger, trace_id=uuid4()
                )
        start = f.services.actions.enqueue_test(
            f.candidates["start"].id, start_request, subject=f.applicant, trace_id=uuid4()
        )
        assert (
            f.services.actions.enqueue_test(
                f.candidates["start"].id, start_request, subject=f.applicant, trace_id=uuid4()
            )
            == start
        )
        succeeded = worker.dispatch(start.command_id)
        assert succeeded.state == "succeeded", succeeded
        assert worker.dispatch(start.command_id) == succeeded
        instance = f.runtime.instance(succeeded.target_id)
        actual = engine.find_instances(instance.definition_id, str(instance.id), str(uuid4()))
        assert actual.error is None and len(actual.records) == 1
        (task,) = TaskObserver(f.services.actions.tasks.human, engine).synchronize(instance.id)
        assert len(task.participants) == 1 and task.participants[0].user_id == f.reviewer.id
        approval = TaskActionInput(
            task_id=task.id,
            action="approve",
            expected_revision=task.revision,
            idempotency_key="one-approval",
            confirmed=True,
            fields={},
        )
        with pytest.raises(AccessDeniedError):
            f.services.actions.enqueue_test(
                f.candidates["approve"].id, approval, subject=f.applicant, trace_id=uuid4()
            )
        ambiguous_task_owners(f, engine, task, approval, instance)
        approved = f.services.actions.enqueue_test(
            f.candidates["approve"].id, approval, subject=f.reviewer, trace_id=uuid4()
        )
        task_worker = f.app.state.workflow_runtime.tasks
        result = task_worker.dispatch(approved.command_id)
        assert result.state == "succeeded", result
        assert task_worker.dispatch(approved.command_id) == result
        assert f.services.actions.tasks.human.tasks.task(task.id).state == "completed"
        query = QueryInput(target_id=instance.id)
        f.services.testing.query(
            f.candidates["query"].id, query, subject=f.applicant, trace_id=uuid4()
        )
        for intent, actor in ((start, f.applicant), (approved, f.reviewer)):
            evidence = f.services.action_testing.record(intent.id, subject=actor, trace_id=uuid4())
            assert evidence.state == "passed"
        f.published = {
            op: f.services.publications.publish(candidate.id, subject=f.applicant, trace_id=uuid4())
            for op, candidate in f.candidates.items()
        }
        queries = BusinessCapabilityQueries(
            f.services.publications, f.services.testing.queries, f.services.testing.authorization
        )
        observed = queries.query(
            f.published["query"].id, query, subject=f.applicant, trace_id=uuid4()
        )
        assert observed.summary.id == instance.id
        with pytest.raises(AccessDeniedError):
            queries.query(f.published["query"].id, query, subject=f.reviewer, trace_id=uuid4())
        agent_consumption(f, instance)
        unknown_and_lock_orders(f, engine, deployment, fields, target, (succeeded, result))
        f.pg.restart()
        assert f.model.version(f.business, f.version.id) == f.version
        assert f.runtime.receipt(start.command_id) == succeeded
        assert f.runtime.receipt(approved.command_id) == result
        with psycopg.connect(f.pg.dsn) as c:
            rows = c.execute(
                "SELECT command_id,phase FROM platform_business_policy.runtime_audit "
                "WHERE decision='allow' AND phase IN ('pending','dispatching')"
            ).fetchall()
            assert {(r[0], r[1]) for r in rows} >= {
                (identifier, phase)
                for identifier in (start.command_id, approved.command_id)
                for phase in ("pending", "dispatching")
            }


def agent_consumption(f, instance):
    """Existing TEST entry/router consumes the published Query, without model or Gateway IO."""
    from dataclasses import replace

    from business_policy_fixtures import replace_grants

    from agent_platform_api.agent.conversation_domain import ConversationRequest
    from agent_platform_api.agent.domain import AgentConfiguration
    from agent_platform_api.agent.entry_domain import AgentEntryPolicy, HumanEntrySelector
    from agent_platform_api.agent.router import AgentRouter
    from agent_platform_api.authorization.domain import DataScope
    from agent_platform_api.business.domain import ResourceReference

    source = f.runtime_platform_grants[0]
    # create has no existing target; later actions get the exact generated IDs.
    create = replace(
        source,
        id=uuid4(),
        resource_type="agent_definition",
        action="create",
        scope=DataScope.ALL,
        resource_ids=(),
    )
    replace_grants(f, (*f.runtime_platform_grants, create))
    assembly = f.app.state.agent_assembly
    agent = assembly.create(
        AgentConfiguration(
            name="（虚构）已发布查询消费",
            publication_ids=(f.published["query"].id,),
            model_policy=ResourceReference(resource_id=uuid4(), version="synthetic-no-call/1"),
        ),
        subject=f.applicant,
        trace_id=uuid4(),
    )
    freezing = replace(
        source,
        id=uuid4(),
        resource_type="agent_definition",
        action="freeze",
        resource_ids=(agent.id,),
    )
    replace_grants(f, (*f.runtime_platform_grants, freezing))
    version = assembly.freeze(agent.id, agent.revision, subject=f.applicant, trace_id=uuid4())
    assert version.capabilities[0].business_hash == f.version.integrity_hash
    runtime_grants = tuple(
        replace(
            source,
            id=uuid4(),
            resource_type="agent_test_runtime",
            action=action,
            resource_ids=(version.id,),
        )
        for action in ("deploy", "test")
    )
    replace_grants(f, (*f.runtime_platform_grants, *runtime_grants))
    configuration = f.app.state.agent_runtime_administration.configure(
        agent.id,
        version.id,
        0,
        AgentEntryPolicy(
            access=HumanEntrySelector(user_ids=(f.applicant.id,)),
            test_audience_user_ids=(f.applicant.id,),
            channels=("web",),
        ),
        subject=f.applicant,
        trace_id=uuid4(),
    )
    conversations = f.app.state.conversation_service
    conversation = conversations.create_test(
        ConversationRequest(
            configuration_id=configuration.id,
            channel="web",
            idempotency_key="published-policy-consumer",
            title="（虚构）查询自己的申请",
        ),
        subject=f.applicant,
        trace_id=uuid4(),
    )

    class NoModel:
        def classify(self, context):
            raise AssertionError("No model calls authorized by this closure")

    queries = BusinessCapabilityQueries(
        f.services.publications, f.services.testing.queries, f.services.testing.authorization
    )
    router = AgentRouter(conversations, queries, NoModel())
    context = router.prepare(conversation.id, "查询我的申请", subject=f.applicant, trace_id=uuid4())
    assert [item.reference.publication_id for item in context.layers[2].items] == [
        f.published["query"].id
    ]
    assert any(item.projection.summary.id == instance.id for item in context.layers[3].items)
    with pytest.raises(AccessDeniedError):
        router.prepare(conversation.id, "读取他人申请", subject=f.outsider, trace_id=uuid4())


def unknown_and_lock_orders(f, engine, deployment, fields, target, completed):
    from concurrent.futures import ThreadPoolExecutor, TimeoutError
    from threading import Event

    from business_policy_fixtures import replace_grants

    from agent_platform_api.business.policy_commands import SetPolicyState

    # Policy manager authorization is independent and explicit, not an execution grant.
    replace_grants(f, (*f.runtime_platform_grants, *f.grants))

    def state(enabled, etag):
        return f.service.command(
            "writer",
            f.business,
            "enable" if enabled else "disable",
            SetPolicyState(expected_etag=etag, idempotency_key=uuid4(), confirmed=True),
            f.policy_ids["start"],
        )

    def enqueue(key):
        return f.services.actions.enqueue_test(
            f.candidates["start"].id,
            StartActionInput(
                deployment_id=deployment.target_id,
                idempotency_key=key,
                confirmed=True,
                fields=fields,
            ),
            subject=f.applicant,
            trace_id=uuid4(),
        )

    entered, release = Event(), Event()
    dsn = f.pg.dsn

    @dataclass(frozen=True)
    class LostResponseError:
        code: str = "synthetic_lost_response"
        outcome_unknown: bool = True

    class ObservedEngine:
        starts = 0
        block = False
        lose = False

        def __getattr__(self, key):
            return getattr(engine, key)

        def start(self, *args):
            self.starts += 1
            if self.block:
                entered.set()
                assert release.wait(15)
            result = engine.start(*args)
            assert result.error is None  # Real write succeeded; lose only the transport response.
            return replace(result, error=LostResponseError(), records=()) if self.lose else result

    observed = ObservedEngine()

    def worker(admission=True):
        return RuntimeDispatcher(
            f.runtime,
            observed,
            f.services.actions.tasks.human.authorization,
            admission=f.services.actions if admission else None,
        )

    pending = enqueue("revoke-first")
    state(False, 2)
    denied = worker().dispatch(pending.command_id)
    assert denied.state == "failed" and observed.starts == 0
    state(True, 3)
    assert worker().dispatch(pending.command_id) == denied and observed.starts == 0
    missing = enqueue("incompatible-worker")
    assert worker(False).dispatch(missing.command_id).state == "failed" and observed.starts == 0
    in_flight = enqueue("execute-first")
    observed.block = True
    with ThreadPoolExecutor(max_workers=2) as pool:
        execution = pool.submit(worker().dispatch, in_flight.command_id)
        assert entered.wait(15)
        revocation = pool.submit(state, False, 4)
        try:
            from test_business_policy_runtime_concurrency import wait_for_waiter

            wait_for_waiter(dsn)
            with pytest.raises(TimeoutError):
                revocation.result(timeout=0.2)
        finally:
            release.set()
        assert execution.result(timeout=15).state == "succeeded"
        assert revocation.result(timeout=15).receipt.enabled is False
    assert observed.starts == 1
    observed.block = False
    state(True, 5)
    unknown = enqueue("lost-response")
    observed.lose = True
    receipt = worker().dispatch(unknown.command_id)
    assert receipt.state == "outcome_unknown" and observed.starts == 2
    state(False, 6)
    f.pg.restart()
    recover_in_new_process(f, target, receipt, completed)
    restored = f.runtime.receipt(unknown.command_id)
    assert restored.state == "succeeded" and observed.starts == 2
    state(True, 7)
    assert worker().dispatch(unknown.command_id) == restored and observed.starts == 2
    actual = f.runtime.instance(restored.target_id)
    result = engine.find_instances(actual.definition_id, str(actual.id), str(uuid4()))
    assert result.error is None and len(result.records) == 1


def ambiguous_task_owners(f, engine, task, approval, instance):
    """Real stored participant states, rolled back per case; no trigger bypass or fake auth."""
    from agent_platform_api.persistence.connection import platform_connection

    dsn = f.pg.dsn
    before = engine.tasks(instance.process_instance_id, str(uuid4()))
    assert before.error is None and len(before.records) == 1
    for count in (0, 2):
        key, trace = f"ambiguous-owner-{count}", uuid4()
        with platform_connection(dsn) as connection, connection.transaction(force_rollback=True):
            if count == 0:
                connection.execute(
                    "UPDATE platform_runtime.task_participants SET state='closed' WHERE task_id=%s",
                    (task.id,),
                )
            else:
                connection.execute(
                    "INSERT INTO platform_runtime.task_participants "
                    '(id,task_id,user_id,placement,state,"order") VALUES (%s,%s,%s,%s,%s,%s)',
                    (uuid4(), task.id, f.applicant.id, "original", "active", 1),
                )
            current = f.services.actions.tasks.human.tasks.task(task.id)
            assert (
                sum(p.placement == "original" and p.state == "active" for p in current.participants)
                == count
            )
            commands = connection.execute(
                "SELECT count(*) FROM platform_runtime.commands"
            ).fetchone()
            with pytest.raises(AccessDeniedError) as denied:
                f.services.actions.enqueue_test(
                    f.candidates["approve"].id,
                    approval.model_copy(update={"idempotency_key": key}),
                    subject=f.reviewer,
                    trace_id=trace,
                )
            assert denied.value.decision is not None
            assert f.services.actions.repository.find(f.reviewer.id, key) is None
            assert (
                connection.execute("SELECT count(*) FROM platform_runtime.commands").fetchone()
                == commands
            )
            assert connection.execute(
                "SELECT decision,policy_id,definition_version "
                "FROM platform_business_policy.runtime_audit "
                "WHERE trace_id=%s",
                (trace,),
            ).fetchall() == [("deny", f.policy_ids["approve"], 1)]
            assert f.services.actions.tasks.human.tasks.task(task.id) == current
        assert f.services.actions.tasks.human.tasks.task(task.id) == task
        after = engine.tasks(instance.process_instance_id, str(uuid4()))
        assert after.error is None and after.records == before.records


def recover_in_new_process(f, target, unknown, completed):
    import os
    import subprocess
    import sys
    from pathlib import Path

    from tools.analyst_owned_postgres import closed_environment

    root = Path(__file__).resolve().parents[3]
    environment = closed_environment()
    environment["PYTHONPATH"] = os.pathsep.join(
        str(root / path)
        for path in ("apps/api", "apps/api/tests", "services/workflow-adapter", ".")
    )
    # Owned metadata, not inherited target URLs; the child rechecks ownership before any DB IO.
    payload = dict(
        postgres=asdict(f.pg),
        workflow=asdict(target),
        version=f.version.model_dump(mode="json"),
        receipts=[value.model_dump(mode="json") for value in (*completed, unknown)],
        command_id=str(unknown.id),
        parent_pid=os.getpid(),
    )
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from test_business_policy_runtime_flowable import recovery_child; recovery_child()",
        ],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        env=environment,
        cwd=root,
        timeout=45,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    recovered = json.loads(result.stdout)
    assert recovered["pid"] != os.getpid()
    assert recovered["reads"] == 1 and recovered["writes"] == 0
    assert recovered["state"] == "succeeded"


def recovery_child():
    """Fresh interpreter/process: reload persisted state and the formal default-off graph."""
    import os
    import sys

    from business_policy_fixtures import Verifier
    from tools.analyst_owned_postgres import OwnedPg
    from tools.business_policy_owned_workflow import OwnedWorkflow

    from agent_platform_api import main
    from agent_platform_api.authorization.application import AccessApplication
    from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
    from agent_platform_api.authorization.service import AuthorizationService
    from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
    from agent_platform_api.persistence.access_repository import PostgresAccessRepository
    from agent_platform_api.runtime.local_runtime import WorkflowRuntimeConfiguration

    payload = json.load(sys.stdin)
    assert os.getpid() != payload["parent_pid"]
    pg = OwnedPg(**payload["postgres"])
    workflow = dict(payload["workflow"])
    workflow["database"] = OwnedPg(**workflow["database"])
    target = OwnedWorkflow(**workflow)
    dsn, engine = pg.dsn, target.adapter()

    class ReadOnlyEngine:
        reads = 0
        writes = 0

        def find_instances(self, *args):
            self.reads += 1
            return engine.find_instances(*args)

        def __getattr__(self, name):
            self.writes += 1
            raise AssertionError("Recovery attempted an operation other than observation: " + name)

    observer = ReadOnlyEngine()
    access = AccessApplication(
        PostgresAccessRepository(dsn),
        PostgresPrincipalDirectory(dsn),
        Verifier(),
        AuthorizationService(CasbinAuthorizationEngine()),
        "TEST",
    )
    os.environ["PLATFORM_DATABASE_URL"] = dsn
    app = main.create_app(
        access_application=access,
        business_policy_management_enabled=True,
        business_policy_runtime_enabled=True,
        workflow_runtime=WorkflowRuntimeConfiguration(
            dsn, observer, observer, observer, observer, observer
        ),
    )
    model, runtime = app.state.modeling_service, app.state.runtime_service.repository
    expected = payload["version"]
    version = model.version(UUID(expected["business_id"]), UUID(expected["id"]))
    assert version.model_dump(mode="json") == expected  # exact refs, transitive deps and hash
    for value in payload["receipts"]:
        assert runtime.receipt(UUID(value["id"])).model_dump(mode="json") == value
    worker = app.state.workflow_runtime.dispatcher
    command = UUID(payload["command_id"])
    assert worker.dispatch(command).state == "outcome_unknown" and observer.reads == 0
    restored = worker.reconcile(command)
    assert restored.state == "succeeded"
    assert worker.dispatch(command) == restored
    assert observer.reads == 1 and observer.writes == 0
    assert model.version(version.business_id, version.id) == version
    print(
        json.dumps(
            dict(
                pid=os.getpid(), reads=observer.reads, writes=observer.writes, state=restored.state
            )
        )
    )
