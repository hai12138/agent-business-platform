# ruff: noqa: E501
from __future__ import annotations

from uuid import UUID, uuid4

import psycopg
import pytest
from runtime_aggregation_fixtures import AggregationScenario, aggregation_scenario
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_runtime_aggregation import observe_synthetic_engine
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.enterprise_action_migrations import (
    EnterpriseActionMigrationRunner,
)
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.runtime_diagnostics import PostgresRuntimeDiagnostics
from agent_platform_api.runtime.queries import RuntimeQueries
from agent_platform_api.runtime.summary import effective_summary_ids as summary_ids

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def person(user: UUID) -> dict[str, object]:
    return {"kind": "person", "user_ids": [str(user)]}


def rule(subject: dict[str, object], effect: str, resource: str, **extra: object) -> dict[str, object]:
    return {
        "subject": subject,
        "action": "read",
        "resource_type": resource,
        "effect": effect,
        "data_scope": "all",
        "environment": "TEST",
        **extra,
    }


def install(scenario: AggregationScenario, dsn: str, rows: list[dict[str, object]]) -> None:
    with psycopg.connect(dsn, autocommit=True) as connection:
        connection.execute("CREATE SCHEMA IF NOT EXISTS platform_business_policy")
        present = connection.execute("SELECT to_regclass('platform_access.business_subject_policies')").fetchone()
    if present is None or present[0] is None:
        EnterpriseActionMigrationRunner(dsn).up_subject_policies()
    access = PostgresAccessRepository(dsn)
    access.replace_subject_policies(
        scenario.version.business_id,
        tuple({**row, "business_version_id": scenario.version.id} for row in rows),
        expected_version=access.policy_state()[0],
        actor_id=scenario.applicant,
    )
    scenario.authorization.repository.policy_snapshot()


def test_participant_scope_field_scope_and_deny_precedence_end_to_end(runtime_database: str) -> None:
    try:
        _run(runtime_database)
    finally:
        with psycopg.connect(runtime_database, autocommit=True) as connection:
            connection.execute("DROP TABLE IF EXISTS platform_access.business_subject_policies, platform_business_policy.subject_dependencies")
            connection.execute("DROP FUNCTION IF EXISTS platform_access.protect_subject_policy_history()")


def _run(runtime_database: str) -> None:
    scenario = aggregation_scenario(runtime_database, "designated")
    task = observe_synthetic_engine(scenario)
    handler, outsider, blocked = scenario.humans[0], scenario.humans[1], scenario.humans[2]
    stranger = IdentityService(PostgresIdentityRepository(runtime_database)).create_platform_user().id
    query = RuntimeQueries(scenario.actions, PostgresRuntimeDiagnostics(runtime_database))
    install(
        scenario,
        runtime_database,
        [
            # actual handlers (instance participants) may read the instance; strangers may not
            rule(person(handler), "allow", "business_resource", data_scope="instance_participant", field_scope="all_nodes"),
            rule(person(stranger), "allow", "business_resource", data_scope="instance_participant"),
            # the handler sees every node; the second reader is limited to own nodes
            rule(person(outsider), "allow", "business_resource", field_scope="own_nodes"),
            # deny precedence over an otherwise matching allow
            rule(person(blocked), "allow", "business_resource"),
            rule({"kind": "person", "user_ids": [str(blocked), str(uuid4())]}, "deny", "business_resource"),
        ],
    )
    as_user = lambda user: Subject(user, SubjectKind.HUMAN)  # noqa: E731
    full = query.instance_detail(task.instance_id, as_user(handler))
    assert len(full.fields) > 0
    with pytest.raises(AccessDeniedError):
        query.instance_detail(task.instance_id, as_user(stranger))
    limited = query.instance_detail(task.instance_id, as_user(outsider))
    assert limited.fields == ()
    with pytest.raises(AccessDeniedError):
        query.instance_detail(task.instance_id, as_user(blocked))


def _observe(scenario: AggregationScenario, source: str, key: str):  # type: ignore[no-untyped-def]
    from agent_platform_api.runtime.domain import BusinessStart
    from agent_platform_api.runtime.tasks import TaskObservation

    runtime = scenario.actions.human.runtime
    version = scenario.version
    deploy = scenario.runtime.deploy(
        version.business_id, version.id, actor_id=scenario.applicant, key="deploy-" + key, trace_id=uuid4()
    )
    runtime.advance(
        runtime.advance(deploy, "dispatching"),
        "succeeded",
        deployment_id="deployment-" + key,
        definition_id="definition-" + key,
    )
    start = scenario.runtime.start(
        BusinessStart(deployment_id=deploy.target_id, source=source, idempotency_key="start-" + key, fields={}),
        actor_id=scenario.applicant,
        trace_id=uuid4(),
    )
    runtime.advance(runtime.advance(start, "dispatching"), "succeeded", process_instance_id="process-" + key)
    return scenario.actions.human.observe(
        start.target_id,
        TaskObservation(
            engine_task_id="task-" + key,
            process_instance_id="process-" + key,
            definition_id="definition-" + key,
            node_id="review",
        ),
        trace_id=uuid4(),
    )


def test_test_instance_operator_acts_on_admin_test_instances_only_and_is_audited(
    runtime_database: str,
) -> None:
    import psycopg

    from agent_platform_api.persistence.role_repository import PostgresPlatformRoleRepository
    from agent_platform_api.role.service import PlatformRoleService

    scenario = aggregation_scenario(runtime_database, "designated")
    admin = IdentityService(PostgresIdentityRepository(runtime_database)).create_platform_user().id
    roles = PlatformRoleService(PostgresPlatformRoleRepository(runtime_database))
    role = roles.create_role(code="installation_super_admin", name="Installation admin")
    roles.assign_user(role.id, admin)
    test_task = _observe(scenario, "admin_test", "t")
    regular = _observe(scenario, "api", "r")
    operator = Subject(admin, SubjectKind.HUMAN)
    receipt = scenario.actions.submit(
        test_task.id,
        _request(scenario, test_task.id, "complete"),
        subject=operator,
        trace_id=uuid4(),
    )
    assert receipt.actor_id == admin
    with pytest.raises(AccessDeniedError):
        scenario.actions.submit(
            regular.id, _request(scenario, regular.id, "complete"), subject=operator, trace_id=uuid4()
        )
    with psycopg.connect(runtime_database) as connection:
        rows = connection.execute(
            "SELECT count(*) FROM platform_access.decision_audit WHERE subject_id = %s AND decision_code = 'test_instance_operator' AND resource_id = %s",
            (admin, test_task.id),
        ).fetchone()
        none = connection.execute(
            "SELECT count(*) FROM platform_access.decision_audit WHERE decision_code = 'test_instance_operator' AND resource_id = %s",
            (regular.id,),
        ).fetchone()
    assert rows == (1,) and none == (0,)


def _request(scenario: AggregationScenario, task_id: UUID, action: str):  # type: ignore[no-untyped-def]
    from agent_platform_api.runtime.tasks import TaskActionRequest

    task = scenario.actions.human.tasks.task(task_id)
    return TaskActionRequest(
        action=action,  # type: ignore[arg-type]
        expected_revision=task.revision,
        idempotency_key=str(uuid4()),
        confirmed=True,
        comment="",
        fields={},
    )


def test_default_own_nodes_widest_rule_wins_and_timeline_is_filtered(runtime_database: str) -> None:
    try:
        _run_defaults(runtime_database)
    finally:
        with psycopg.connect(runtime_database, autocommit=True) as connection:
            connection.execute("DROP TABLE IF EXISTS platform_access.business_subject_policies, platform_business_policy.subject_dependencies")
            connection.execute("DROP FUNCTION IF EXISTS platform_access.protect_subject_policy_history()")


def _run_defaults(runtime_database: str) -> None:
    from agent_platform_api.persistence.runtime_people import PostgresRuntimePeople

    scenario = aggregation_scenario(runtime_database, "designated")
    task = observe_synthetic_engine(scenario)
    handler, outsider = scenario.humans[0], scenario.humans[1]
    people = PostgresRuntimePeople(runtime_database)
    business = scenario.version.business_id
    # no configured rules: every non-admin defaults to own_nodes
    install(scenario, runtime_database, [])
    assert people.field_scope(business, handler) == "own_nodes"
    install(
        scenario,
        runtime_database,
        [
            rule(person(handler), "allow", "business_resource", data_scope="instance_participant", field_scope="own_nodes"),
            rule({"kind": "person", "user_ids": [str(handler), str(uuid4())]}, "allow", "business_resource", data_scope="instance_participant", field_scope="all_nodes"),
            rule(person(outsider), "allow", "business_resource", field_scope="own_nodes"),
        ],
    )
    assert people.field_scope(business, handler) == "all_nodes"  # widest wins
    assert people.field_scope(business, outsider) == "own_nodes"
    query = RuntimeQueries(scenario.actions, PostgresRuntimeDiagnostics(runtime_database))
    as_user = lambda user: Subject(user, SubjectKind.HUMAN)  # noqa: E731
    wide = query.timeline(task.instance_id, as_user(handler))
    narrow = query.timeline(task.instance_id, as_user(outsider))
    assert any(event.node_id is not None for event in wide.events)
    assert all(event.node_id is None or event.node_id in people.handled_nodes(task.instance_id, outsider) for event in narrow.events)
    assert narrow.diagnostics == ()
    summary = query.instance_detail(task.instance_id, as_user(handler)).summary
    assert summary.current_node_name is not None


@pytest.mark.parametrize("shape", ["pool", "delegate"])
def test_claim_and_delegate_make_participants_and_candidates_stay_outside(runtime_database: str, shape: str) -> None:
    from test_runtime_task_effects import TaskEngine

    from agent_platform_api.persistence.runtime_repository import PostgresRuntimeRepository
    from agent_platform_api.runtime.task_dispatch import TaskDispatcher

    def configure(data: dict[str, object], role: UUID, shape: str = shape) -> None:
        node = data["runtime_definition"]["human_tasks"][0]  # type: ignore[index]
        scope = {"role_ids": [str(role)]}
        if shape == "pool":
            node["assignment"] = {"mode": "pool", "user_ids": [], "scope": scope}
            node["actions"].append({"action": "claim", "actor": "candidate"})
        else:
            node["actions"].append({"action": "delegate", "actor": "assignee", "target_scope": scope})
            for action in node["actions"]:
                if action["action"] in ("complete", "reject"):
                    action["additional_actors"].append("delegate")

    scenario = aggregation_scenario(runtime_database, "designated", configure_extra=configure)
    task = observe_synthetic_engine(scenario)
    first, second, third = scenario.humans
    repository = PostgresRuntimeRepository(runtime_database)
    assert not {first, second, third} & set(repository.instance_participants(task.instance_id)) or shape == "delegate"
    worker = TaskDispatcher(scenario.actions, TaskEngine())
    receipt = scenario.submit(task.id, first, "claim") if shape == "pool" else scenario.submit(task.id, first, "delegate", second)
    assert worker.dispatch(receipt.id).state == "succeeded"
    after = set(repository.instance_participants(task.instance_id))
    target = first if shape == "pool" else second
    assert target in after, shape
    assert third not in after, shape
    if shape == "pool":
        assert second not in after  # a candidate who did not claim is no participant
    install(scenario, runtime_database, [rule(person(target), "allow", "business_resource", data_scope="instance_participant", field_scope="own_nodes")])
    try:
        query = RuntimeQueries(scenario.actions, PostgresRuntimeDiagnostics(runtime_database))
        assert query.instance_detail(task.instance_id, Subject(target, SubjectKind.HUMAN)).summary.id == task.instance_id
        with pytest.raises(AccessDeniedError):
            query.instance_detail(task.instance_id, Subject(third, SubjectKind.HUMAN))
    finally:
        with psycopg.connect(runtime_database, autocommit=True) as connection:
            connection.execute("DROP TABLE IF EXISTS platform_access.business_subject_policies, platform_business_policy.subject_dependencies")
            connection.execute("DROP FUNCTION IF EXISTS platform_access.protect_subject_policy_history()")


def test_version_pinned_rows_and_carry_forward_apply_to_each_version(runtime_database: str) -> None:
    from types import SimpleNamespace

    from agent_platform_api.authorization.application import AccessApplication
    from agent_platform_api.authorization.data_access import expand
    from agent_platform_api.persistence.runtime_people import PostgresRuntimePeople

    scenario = aggregation_scenario(runtime_database, "designated")
    observe_synthetic_engine(scenario)
    user, v1, v2 = scenario.humans[0], scenario.version.id, uuid4()
    business = scenario.version.business_id
    people = PostgresRuntimePeople(runtime_database)
    try:
        access = PostgresAccessRepository(runtime_database)
        install(scenario, runtime_database, [])
        with psycopg.connect(runtime_database, autocommit=True) as connection:  # the 0109 per-version key
            connection.execute("ALTER TABLE platform_access.business_subject_policies DROP CONSTRAINT IF EXISTS business_subject_policies_business_id_subject_action_resour_key")
            connection.execute("CREATE UNIQUE INDEX IF NOT EXISTS business_subject_policies_rule_key ON platform_access.business_subject_policies (business_id, COALESCE(business_version_id, '00000000-0000-0000-0000-000000000000'::uuid), subject, action, resource_type, environment, valid_from_version)")
        rules = ({"subject": person(user), "scope": "all", "fields": "all_nodes"},)
        rows = expand(rules, (v1, uuid4()))
        access.replace_subject_policies(business, rows, expected_version=access.policy_state()[0], actor_id=scenario.applicant)
        assert people.field_scope(business, user, v1) == "all_nodes"
        assert people.field_scope(business, user, v2) == "own_nodes"  # no row for this version yet
        carrier = SimpleNamespace(repository=access, reload=lambda: None)
        AccessApplication.carry_data_access(carrier, business, v2, scenario.applicant)  # type: ignore[arg-type]
        assert people.field_scope(business, user, v2) == "all_nodes"
        assert len(access.subject_policies(business)) == 3
        AccessApplication.carry_data_access(SimpleNamespace(repository=access, reload=lambda: None), uuid4(), uuid4(), scenario.applicant)  # type: ignore[arg-type]
    finally:
        with psycopg.connect(runtime_database, autocommit=True) as connection:
            connection.execute("DROP TABLE IF EXISTS platform_access.business_subject_policies, platform_business_policy.subject_dependencies")
            connection.execute("DROP FUNCTION IF EXISTS platform_access.protect_subject_policy_history()")


def test_current_candidates_of_an_open_task_read_the_instance_until_it_is_finished(runtime_database: str) -> None:
    """The 'unclaimed task' case: candidates read (not write) while the task is open, then lose access."""
    from test_runtime_task_effects import TaskEngine

    from agent_platform_api.persistence.runtime_repository import PostgresRuntimeRepository
    from agent_platform_api.runtime.task_dispatch import TaskDispatcher

    def configure(data: dict[str, object], role: UUID) -> None:
        node = data["runtime_definition"]["human_tasks"][0]  # type: ignore[index]
        node["assignment"] = {"mode": "pool", "user_ids": [], "scope": {"role_ids": [str(role)]}}
        node["actions"].append({"action": "claim", "actor": "candidate"})

    scenario = aggregation_scenario(runtime_database, "designated", configure_extra=configure)
    task = observe_synthetic_engine(scenario)
    first, second, third = scenario.humans
    repository = PostgresRuntimeRepository(runtime_database)
    candidates = set(task.candidate_ids)
    assert candidates and not candidates & set(repository.instance_participants(task.instance_id))
    assert set(repository.instance_open_candidates(task.instance_id)) == candidates
    candidate = sorted(candidates)[0]
    outsider = next(user for user in (first, second, third, uuid4()) if user not in candidates)
    # the instance-participant data scope is what the participant list feeds
    install(scenario, runtime_database, [rule(person(user), "allow", "business_resource", data_scope="instance_participant", field_scope="own_nodes") for user in (candidate, outsider)])
    try:
        query = RuntimeQueries(scenario.actions, PostgresRuntimeDiagnostics(runtime_database))
        as_user = lambda user: Subject(user, SubjectKind.HUMAN)  # noqa: E731
        assert query.instance_detail(task.instance_id, as_user(candidate)).summary.id == task.instance_id
        assert query.timeline(task.instance_id, as_user(candidate)).events is not None
        with pytest.raises(AccessDeniedError):
            query.instance_detail(task.instance_id, as_user(outsider))
        with pytest.raises(AccessDeniedError):
            query.timeline(task.instance_id, as_user(outsider))
        # someone else claims and completes the task: the former candidate is no participant any more
        claimer = next((user for user in sorted(candidates) if user != candidate), None)
        if claimer is None:
            pytest.skip("the fixture pool has a single candidate")
        install(scenario, runtime_database, [rule(person(user), "allow", "business_resource", data_scope="instance_participant", field_scope="own_nodes") for user in (candidate, claimer)])
        worker = TaskDispatcher(scenario.actions, TaskEngine())
        assert worker.dispatch(scenario.submit(task.id, claimer, "claim").id).state == "succeeded"
        assert worker.dispatch(scenario.submit(task.id, claimer, "complete").id).state == "succeeded"
        assert repository.instance_open_candidates(task.instance_id) == ()
        with pytest.raises(AccessDeniedError):
            query.instance_detail(task.instance_id, as_user(candidate))
        assert query.instance_detail(task.instance_id, as_user(claimer)).summary.id == task.instance_id
    finally:
        with psycopg.connect(runtime_database, autocommit=True) as connection:
            connection.execute("DROP TABLE IF EXISTS platform_access.business_subject_policies, platform_business_policy.subject_dependencies")
            connection.execute("DROP FUNCTION IF EXISTS platform_access.protect_subject_policy_history()")


def test_a_task_shows_what_came_before_read_only_and_only_a_restricted_field_stays_away(runtime_database: str) -> None:
    """CR-APPROVER-VISIBILITY: node_ids says who fills a field, not who may see it."""
    editable: set[str] = set()
    restricted: list[str] = []

    def configure(data: dict[str, object], role: UUID) -> None:
        node = data["runtime_definition"]["human_tasks"][0]  # type: ignore[index]
        editable.update(str(f) for f in node["editable_field_ids"])
        for ui in data["ui_fields"]:  # type: ignore[attr-defined]
            ui["node_ids"] = ["start"]  # listed for the start node only
        starts = [ui for ui in data["ui_fields"] if str(ui["field_id"]) not in editable]  # type: ignore[attr-defined]
        if starts:
            starts[0]["restricted"] = True
            restricted.append(str(starts[0]["field_id"]))

    scenario = aggregation_scenario(runtime_database, "designated", configure_extra=configure)
    from test_runtime_queries import grant_query_read

    grant_query_read(scenario)  # the handler role may read the tasks of the business
    task = observe_synthetic_engine(scenario)
    handler = scenario.humans[0]
    query = RuntimeQueries(scenario.actions, PostgresRuntimeDiagnostics(runtime_database))
    view = query.interaction(task.id, Subject(handler, SubjectKind.HUMAN))
    shown = {str(field.id) for field in view.fields}
    assert editable and editable <= shown  # edited at this node: shown although listed for 'start'
    assert not shown & set(restricted)
    ui_ids = {str(ui.field_id) for ui in scenario.version.blueprint.ui_fields}
    assert shown == ui_ids - set(restricted)  # everything else filled before it is shown
    readonly = {str(field.id) for field in view.fields if field.readonly}
    assert not editable & readonly or not any(a.enabled for a in view.actions)


def test_open_task_rows_carry_the_summary_only_when_asked_and_finished_tasks_never(runtime_database: str) -> None:
    from test_runtime_queries import grant_query_read
    from test_runtime_task_effects import TaskEngine

    from agent_platform_api.runtime.task_dispatch import TaskDispatcher

    scenario = aggregation_scenario(runtime_database, "designated")
    grant_query_read(scenario)
    task = observe_synthetic_engine(scenario)
    handler = scenario.humans[0]
    query = RuntimeQueries(scenario.actions, PostgresRuntimeDiagnostics(runtime_database))
    subject = Subject(handler, SubjectKind.HUMAN)
    assert [row.summary for row in query.my_work(subject).items] == [None]  # internal listings stay lean
    (row,) = query.my_work(subject, with_summary=True).items
    assert row.id == task.id and row.summary is not None
    blueprint = scenario.version.blueprint
    expected = {str(i) for i in summary_ids(blueprint)}
    assert {i.label for i in row.summary.items} <= {u.label for u in blueprint.ui_fields if str(u.field_id) in expected}
    worker = TaskDispatcher(scenario.actions, TaskEngine())
    assert worker.dispatch(scenario.submit(task.id, handler, "complete").id).state == "succeeded"
    finished = [r for r in query.my_work(subject, with_summary=True).items if r.id == task.id]
    assert finished and finished[0].state == "completed" and finished[0].summary is None
