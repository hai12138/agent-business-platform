"""Decision-batch memoization and batched audit for runtime list projections.

In-memory stores only; the fake transaction helper reproduces the owner/borrow
platform_connection latch semantics the batch is bound to.
"""

from contextlib import contextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest
from test_human_task_environment import task_graph

from agent_platform_api.authorization.domain import (
    AuthorizationDecision,
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.repository import PolicySnapshot
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.runtime.decision_batch import runtime_decision_batch
from agent_platform_api.runtime.domain import (
    BusinessInstance,
    RuntimeConflict,
    WorkflowDeployment,
)
from agent_platform_api.runtime.queries import RuntimeQueries
from agent_platform_api.runtime.task_action_service import TaskActionService
from agent_platform_api.runtime.task_service import HumanTaskService
from agent_platform_api.runtime.tasks import HumanTask, TaskParticipant


def batch_scenario() -> Any:
    """50 tasks over 5 instances / 3 deployments; 3 instances allowed, 2 denied."""
    g = task_graph()
    store, tasks, access = g.store, g.tasks, g.access
    subject = g.subject
    now = datetime.now(UTC)
    frozen = store.frozen
    status_id = g.instance.business_status_id

    v1 = frozen.model_copy(update={"id": uuid4(), "revision": 2})
    v1 = v1.model_copy(update={"integrity_hash": snapshot_hash(v1.model_dump(mode="json"))})
    v2 = frozen.model_copy(update={"id": uuid4(), "business_id": uuid4(), "revision": 1})
    v2 = v2.model_copy(update={"integrity_hash": snapshot_hash(v2.model_dump(mode="json"))})
    versions = {
        (frozen.business_id, frozen.id): frozen,
        (v1.business_id, v1.id): v1,
        (v2.business_id, v2.id): v2,
    }
    store.version = lambda business, version: versions[(business, version)]

    role = g.policies[1].role_id
    g.policies += tuple(
        PermissionPolicy(
            uuid4(),
            role,
            PermissionDomain.BUSINESS,
            action,
            resource,
            DecisionEffect.ALLOW,
            environment="TEST",
            business_id=v1.business_id,
            business_version_id=v1.id,
        )
        for resource, action in [
            ("human_task", "complete"),
            ("human_task", "read"),
            ("business_resource", "read"),
            ("business_resource", "execute"),
        ]
    )
    access.policy_snapshot = lambda: PolicySnapshot(2, g.policies, True)

    def deployment(business_id: Any, version: Any, definition_id: str) -> WorkflowDeployment:
        return WorkflowDeployment(
            id=uuid4(),
            business_id=business_id,
            version_id=version.id,
            environment="TEST",
            snapshot_hash=version.integrity_hash,
            artifact_hash="a" * 64,
            process_key="pk-" + uuid4().hex[:8],
            artifact="{}",
            definition_id=definition_id,
            created_at=now,
        )

    d0 = store.deployment(g.instance.deployment_id)
    d1 = deployment(v1.business_id, v1, "def-v1")
    d2 = deployment(v2.business_id, v2, "def-v2")
    store.deployments[d1.id] = d1
    store.deployments[d2.id] = d2

    def instance(deployment: WorkflowDeployment, applicant: Any) -> BusinessInstance:
        assert deployment.definition_id is not None
        return BusinessInstance(
            id=uuid4(),
            business_id=deployment.business_id,
            version_id=deployment.version_id,
            deployment_id=deployment.id,
            definition_id=deployment.definition_id,
            process_instance_id="pi-" + uuid4().hex[:12],
            applicant_id=applicant,
            source="api",
            fields={},
            business_status_id=status_id,
            workflow_state="running",
            integration_status="succeeded",
            revision=1,
            created_at=now,
            updated_at=now,
        )

    made = [
        instance(d0, subject.id),
        instance(d0, uuid4()),
        instance(d1, subject.id),
        instance(d2, uuid4()),
        instance(d2, subject.id),
    ]
    tasks.tasks.clear()
    store.instances.clear()
    for item in made:
        store.instances[item.id] = item
        for _ in range(10):
            task = HumanTask(
                id=uuid4(),
                instance_id=item.id,
                engine_task_id="engine-" + uuid4().hex[:16],
                node_id="review",
                state="assigned",
                participants=(TaskParticipant(id=uuid4(), user_id=subject.id),),
                revision=1,
                created_at=now,
                updated_at=now,
            )
            tasks.tasks[task.id] = task

    version_calls: list[Any] = []
    real_version = store.version

    def counted_versions_version(business: Any, version: Any) -> Any:
        version_calls.append((business, version))
        return real_version(business, version)

    versions_ns = SimpleNamespace(version=counted_versions_version)
    human = HumanTaskService(
        tasks, store, versions_ns, g.human.people, g.authority, environment="TEST"
    )
    actions = TaskActionService(human, tasks)
    queries = RuntimeQueries(actions)

    counters = SimpleNamespace(
        policy_snapshot=0,
        principal=0,
        instance=0,
        deployment=0,
        runtime_version=0,
        append_audit=0,
        append_audits=[],
    )
    snapshot = access.policy_snapshot

    def counted_snapshot() -> Any:
        counters.policy_snapshot += 1
        return snapshot()

    access.policy_snapshot = counted_snapshot
    principal = g.authority.directory.principal

    def counted_principal(subject: Any) -> Any:
        counters.principal += 1
        return principal(subject)

    g.authority.directory.principal = counted_principal
    store_instance = store.instance

    def counted_instance(identifier: Any) -> Any:
        counters.instance += 1
        return store_instance(identifier)

    store.instance = counted_instance
    store_deployment = store.deployment

    def counted_deployment(identifier: Any) -> Any:
        counters.deployment += 1
        return store_deployment(identifier)

    store.deployment = counted_deployment
    store_version = store.version

    def counted_runtime_version(business: Any, version: Any) -> Any:
        counters.runtime_version += 1
        return store_version(business, version)

    store.version = counted_runtime_version
    single = access.append_audit

    def counted_single(decision: Any) -> None:
        counters.append_audit += 1
        single(decision)

    access.append_audit = counted_single
    batched = access.append_audits

    def counted_batch(decisions: Any) -> None:
        counters.append_audits.append(list(decisions))
        batched(decisions)

    access.append_audits = counted_batch
    g.audits.clear()  # drop authorization audits recorded while building the graph
    return SimpleNamespace(
        g=g,
        queries=queries,
        actions=actions,
        human=human,
        store=store,
        tasks=tasks,
        access=access,
        counters=counters,
        version_calls=version_calls,
        instances=made,
        deployments=(d0, d1, d2),
        frozen=frozen,
        v1=v1,
        v2=v2,
    )


def stable(decision: AuthorizationDecision) -> Any:
    return (
        decision.subject_id,
        decision.subject_type,
        decision.action,
        decision.resource_type,
        decision.resource_id,
        decision.decision,
        decision.decision_code,
        decision.policy_version,
    )


def test_my_work_batch_matches_unbatched_and_deduplicates_reads() -> None:
    s = batch_scenario()
    subject = s.g.subject
    reference: list[Any] = []
    for task in s.tasks.tasks.values():
        try:
            reference.append(s.actions.read(task.id, subject=subject, trace_id=uuid4()))
        except AccessDeniedError:
            pass
    expected_audits = list(s.g.audits)
    s.counters.policy_snapshot = s.counters.principal = 0
    s.counters.instance = s.counters.deployment = s.counters.runtime_version = 0
    s.counters.append_audit = 0
    s.counters.append_audits = []
    s.g.audits.clear()

    page = s.queries.my_work(subject)

    assert [task.id for task in page.items] == [task.id for task in reference]
    assert len(page.items) == 30
    assert s.counters.policy_snapshot == 1
    assert s.counters.principal == 2  # require_human plus one memoized decision principal
    assert s.counters.instance == 5
    assert s.counters.deployment <= 5
    assert s.counters.runtime_version <= 5
    assert s.counters.append_audit == 0
    assert len(s.counters.append_audits) == 1
    batched = s.counters.append_audits[0]
    assert len(batched) == 50
    assert [stable(d) for d in batched] == [stable(d) for d in expected_audits]
    assert [stable(d) for d in s.g.audits] == [stable(d) for d in expected_audits]


def test_my_work_reuses_listed_tasks_without_task_reads() -> None:
    s = batch_scenario()
    subject = s.g.subject
    reference: list[Any] = []
    for task in s.tasks.tasks.values():
        try:
            reference.append(s.actions.read(task.id, subject=subject, trace_id=uuid4()))
        except AccessDeniedError:
            pass
    expected_audits = list(s.g.audits)
    s.g.audits.clear()
    s.counters.append_audit = 0
    s.counters.append_audits = []
    task_reads = 0
    original_task = s.tasks.task

    def counted_task(identifier: Any) -> Any:
        nonlocal task_reads
        task_reads += 1
        return original_task(identifier)

    s.tasks.task = counted_task
    page = s.queries.my_work(subject)
    assert task_reads == 0
    assert [task.id for task in page.items] == [task.id for task in reference]
    assert len(s.counters.append_audits) == 1
    assert [stable(d) for d in s.counters.append_audits[0]] == [
        stable(d) for d in expected_audits
    ]
    assert [stable(d) for d in s.g.audits] == [stable(d) for d in expected_audits]


def test_read_outside_batch_still_reads_task() -> None:
    s = batch_scenario()
    task_reads = 0
    original_task = s.tasks.task

    def counted_task(identifier: Any) -> Any:
        nonlocal task_reads
        task_reads += 1
        return original_task(identifier)

    s.tasks.task = counted_task
    picked = next(t for t in s.tasks.tasks.values() if t.instance_id == s.instances[0].id)
    result = s.actions.read(picked.id, subject=s.g.subject, trace_id=uuid4())
    assert result.id == picked.id
    assert task_reads == 1


def test_batch_requires_owner_transaction() -> None:
    s = batch_scenario()
    with pytest.raises(RuntimeError, match="runtime_decision_batch_requires_transaction"):
        with runtime_decision_batch(s.access):
            pass


def test_batch_exception_drops_audit_buffer() -> None:
    s = batch_scenario()
    victim = s.instances[1].id
    original = s.store.instance

    def flaky(identifier: Any) -> Any:
        if identifier == victim:
            raise RuntimeConflict("injected_failure")
        return original(identifier)

    s.store.instance = flaky
    with pytest.raises(RuntimeConflict, match="injected_failure"):
        s.queries.my_work(s.g.subject)
    assert s.counters.append_audits == []
    assert s.g.audits == []


def test_instance_detail_nested_batch_flushes_once() -> None:
    s = batch_scenario()
    detail = s.queries.instance_detail(s.instances[0].id, s.g.subject)
    assert len(detail.tasks) == 30  # the in-memory list_tasks ignores the instance filter
    assert len(s.counters.append_audits) == 1
    assert len(s.counters.append_audits[0]) == 50
    assert s.counters.append_audit == 1  # instance_detail's own unbatched read check


def test_instances_batch_memorizes_versions() -> None:
    s = batch_scenario()
    page = s.queries.instances(s.g.subject)
    assert {item.id for item in page.items} == {
        s.instances[0].id,
        s.instances[1].id,
        s.instances[2].id,
    }
    assert len(s.version_calls) == 2
    assert set(s.version_calls) == {
        (s.frozen.business_id, s.frozen.id),
        (s.v1.business_id, s.v1.id),
    }


def test_deployments_batch_single_policy_snapshot() -> None:
    s = batch_scenario()
    page = s.queries.deployments(s.g.subject)
    assert len(page.items) == 3
    assert s.counters.policy_snapshot == 1


def test_append_audits_single_multi_row_insert(monkeypatch: pytest.MonkeyPatch) -> None:
    from agent_platform_api.persistence import access_repository as module

    decisions = tuple(
        AuthorizationDecision(
            subject_id=uuid4(),
            subject_type=SubjectKind.HUMAN,
            action="read",
            resource_type="human_task",
            resource_id=uuid4(),
            decision=DecisionEffect.ALLOW,
            decision_code="allowed",
            reason="policy",
            policy_version=7,
            trace_id="trace-" + str(index),
            timestamp=datetime(2026, 1, 1, tzinfo=UTC),
        )
        for index in range(3)
    )
    captured: dict[str, Any] = {}

    class FakeConnection:
        def execute(self, sql: str, params: Any) -> None:
            captured["sql"] = sql
            captured["params"] = params

    @contextmanager
    def fake_platform_connection(dsn: str, **kwargs: Any) -> Any:
        yield FakeConnection()

    monkeypatch.setattr(module, "platform_connection", fake_platform_connection)
    repository = PostgresAccessRepository("memory")
    repository.append_audits(decisions)
    sql = captured["sql"]
    assert sql.startswith("INSERT INTO platform_access.decision_audit")
    assert sql.count("%s") == 30
    assert sql.count("), (") == 2
    expected = [
        value
        for decision in decisions
        for value in (
            decision.subject_id,
            decision.subject_type.value,
            decision.action,
            decision.resource_type,
            decision.resource_id,
            decision.decision.value,
            decision.decision_code,
            decision.policy_version,
            decision.trace_id,
            decision.timestamp,
        )
    ]
    assert captured["params"] == expected


def test_append_audits_empty_is_noop(monkeypatch: pytest.MonkeyPatch) -> None:
    from agent_platform_api.persistence import access_repository as module

    called = []

    class FakeConnection:
        def execute(self, *args: Any) -> None:
            called.append(args)

    @contextmanager
    def fake_platform_connection(dsn: str, **kwargs: Any) -> Any:
        yield FakeConnection()

    monkeypatch.setattr(module, "platform_connection", fake_platform_connection)
    PostgresAccessRepository("memory").append_audits(())
    assert called == []


class _FakeCursor:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    def fetchall(self) -> list[dict[str, Any]]:
        return self._rows

    def fetchone(self) -> dict[str, Any] | None:
        return self._rows[0] if self._rows else None


class _FakeTaskConnection:
    def __init__(self, route: Any) -> None:
        self._route = route
        self.executes: list[tuple[str, Any]] = []

    def execute(self, sql: str, params: Any) -> _FakeCursor:
        self.executes.append((sql, params))
        return _FakeCursor(self._route(sql, params))


def _batched_list_fixture() -> Any:
    """Two task rows and participants in the batched ORDER BY task_id, "order", id."""
    now = datetime.now(UTC)
    instance_id = uuid4()
    first, second = uuid4(), uuid4()

    def task_row(task_id: UUID) -> dict[str, Any]:
        return {
            "id": task_id,
            "instance_id": instance_id,
            "engine_task_id": "engine-" + task_id.hex[:8],
            "node_id": "review",
            "state": "assigned",
            "candidate_ids": [],
            "pending_command_id": None,
            "revision": 1,
            "error_code": None,
            "created_at": now,
            "updated_at": now,
        }

    rows = {first: task_row(first), second: task_row(second)}
    participants = [
        {
            "task_id": task_id,
            "id": uuid4(),
            "user_id": uuid4(),
            "placement": "original",
            "state": "active",
            "delegate_id": None,
            "delegated_outcome": None,
            "outcome": None,
            "order": order,
        }
        for task_id, order in ((first, 0), (first, 1), (second, 0))
    ]
    participants.sort(key=lambda p: (str(p["task_id"]), p["order"], str(p["id"])))
    return rows, participants, [second, first]


def test_list_tasks_batches_row_queries_and_matches_task(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from agent_platform_api.persistence import task_repository as module

    rows, participants, selection = _batched_list_fixture()

    def route(sql: str, params: Any) -> list[dict[str, Any]]:
        if "JOIN platform_runtime.instances" in sql:
            return [{"id": task_id} for task_id in selection]
        if "task_participants" in sql:
            if "ANY" in sql:
                return [dict(p) for p in participants]
            return [
                {key: value for key, value in p.items() if key != "task_id"}
                for p in participants
                if p["task_id"] == params[0]
            ]
        if "ANY" in sql:
            return [rows[task_id] for task_id in reversed(params[0])]
        return [rows[params[0]]] if params[0] in rows else []

    connection = _FakeTaskConnection(route)

    @contextmanager
    def fake_platform_connection(dsn: str, **kwargs: Any) -> Any:
        yield connection

    monkeypatch.setattr(module, "platform_connection", fake_platform_connection)
    repository = module.PostgresTaskRepository("memory")
    listed = repository.list_tasks()

    executes = connection.executes
    assert len(executes) == 3
    selection_sql, _ = executes[0]
    assert "ORDER BY t.id" in selection_sql and "LIMIT" in selection_sql
    tasks_sql, tasks_params = executes[1]
    assert "id = ANY" in tasks_sql
    participants_sql, participants_params = executes[2]
    assert "task_id = ANY" in participants_sql
    assert 'ORDER BY task_id, "order", id' in participants_sql
    assert tasks_params == participants_params == (selection,)
    assert [task.id for task in listed] == selection
    assert listed == (repository.task(selection[0]), repository.task(selection[1]))


def test_list_tasks_empty_result_runs_only_id_selection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from agent_platform_api.persistence import task_repository as module

    connection = _FakeTaskConnection(lambda sql, params: [])

    @contextmanager
    def fake_platform_connection(dsn: str, **kwargs: Any) -> Any:
        yield connection

    monkeypatch.setattr(module, "platform_connection", fake_platform_connection)
    assert module.PostgresTaskRepository("memory").list_tasks() == ()
    assert len(connection.executes) == 1
    assert "ORDER BY t.id" in connection.executes[0][0]
