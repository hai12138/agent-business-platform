from dataclasses import replace
from typing import Any
from uuid import UUID, uuid4

import pytest
from runtime_aggregation_fixtures import AggregationScenario, aggregation_scenario
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_runtime_aggregation import observe_synthetic_engine
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def grant_query_read(scenario: AggregationScenario, resource: str = "human_task") -> UUID:
    access = scenario.authorization.repository
    policy = next(p for p in access.policy_snapshot().policies if p.resource_type == resource)
    policies = tuple(
        replace(p, id=uuid4())
        for p in access.policy_snapshot().policies
        if p.role_id == policy.role_id
    )
    access.replace_role_policies(
        PermissionDomain.BUSINESS,
        policy.role_id,
        (
            *policies,
            PermissionPolicy(
                uuid4(),
                policy.role_id,
                PermissionDomain.BUSINESS,
                "read",
                resource,
                DecisionEffect.ALLOW,
                environment="TEST",
                business_id=scenario.version.business_id,
                business_version_id=scenario.version.id,
            ),
        ),
        expected_version=access.policy_state()[0],
        actor_id=scenario.applicant,
    )
    return policy.role_id


def test_my_work_business_filter_preserves_task_identity_and_current_authority(
    runtime_database: str,
) -> None:
    from agent_platform_api.runtime.queries import RuntimeQueries

    scenario = aggregation_scenario(runtime_database, "designated")
    task = observe_synthetic_engine(scenario)
    query = RuntimeQueries(scenario.actions)
    subject = Subject(scenario.humans[0], SubjectKind.HUMAN)
    assert query.my_work(subject).items == ()  # Completion authority does not imply read.
    grant_query_read(scenario)
    global_work = query.my_work(subject)
    scoped = query.my_work(subject, business_id=scenario.version.business_id)
    assert global_work == scoped and global_work.items == (task,)
    assert query.my_work(subject, business_id=uuid4()).items == ()
    assert query.my_work(Subject(scenario.humans[1], SubjectKind.HUMAN)).items == ()
    assert query.my_work(subject, after_id=UUID(int=(1 << 128) - 1)).items == ()
    access = scenario.authorization.repository
    role = next(
        p.role_id for p in access.policy_snapshot().policies if p.resource_type == "human_task"
    )
    access.replace_role_policies(
        PermissionDomain.BUSINESS,
        role,
        (),
        expected_version=access.policy_state()[0],
        actor_id=scenario.applicant,
    )
    assert query.my_work(subject).items == ()
    identities = IdentityService(PostgresIdentityRepository(runtime_database))
    identities.set_platform_user_status(subject.id, LifecycleStatus.DISABLED)
    with pytest.raises(AccessDeniedError):
        query.my_work(subject)
    with pytest.raises(AccessDeniedError):
        query.my_work(Subject(subject.id, SubjectKind.SERVICE))


def test_interaction_uses_frozen_fields_and_live_actions_then_blocks_pending_revision(
    runtime_database: str,
) -> None:
    from agent_platform_api.runtime.queries import RuntimeQueries

    scenario = aggregation_scenario(runtime_database, "designated")
    grant_query_read(scenario)
    field_id = scenario.version.blueprint.fields[0].id
    task = observe_synthetic_engine(scenario, fields={str(field_id): "Verified business fact"})
    query = RuntimeQueries(scenario.actions)
    subject = Subject(scenario.humans[0], SubjectKind.HUMAN)
    before = scenario.actions.human.runtime.events(task.instance_id)
    view = query.interaction(task.id, subject)
    assert view.task == task and view.summary.version_id == scenario.version.id
    assert (
        view.summary.workflow_state == "running" and view.summary.integration_status == "succeeded"
    )
    assert view.fields[0].id == field_id and view.fields[0].value == "Verified business fact"
    assert {a.action for a in view.actions if a.enabled} == {"complete", "reject"}
    assert next(a for a in view.actions if a.action == "reject").requires_reason
    assert all(a.confirmation for a in view.actions)
    assert scenario.actions.human.runtime.events(task.instance_id) == before
    with pytest.raises(AccessDeniedError):
        query.interaction(task.id, Subject(scenario.humans[1], SubjectKind.HUMAN))
    command = scenario.submit(task.id, subject.id)
    pending = query.interaction(task.id, subject)
    assert (
        pending.task.pending_command_id == command.id and pending.task.revision == task.revision + 1
    )
    assert not any(a.enabled for a in pending.actions)
    assert all(a.failure is not None and a.failure.category == "conflict" for a in pending.actions)


def test_interaction_target_choices_require_current_eligible_humans(runtime_database: str) -> None:
    from agent_platform_api.runtime.queries import RuntimeQueries

    scenario = aggregation_scenario(runtime_database, "designated", "parallel")
    grant_query_read(scenario)
    task = observe_synthetic_engine(scenario)
    query = RuntimeQueries(scenario.actions)
    subject = Subject(scenario.humans[0], SubjectKind.HUMAN)
    option = next(
        a for a in query.interaction(task.id, subject).actions if a.action == "add_participant"
    )
    assert option.enabled and set(option.eligible_target_ids) == set(scenario.humans[1:])
    identities = IdentityService(PostgresIdentityRepository(runtime_database))
    identities.set_platform_user_status(scenario.humans[1], LifecycleStatus.DISABLED)
    current = next(
        a for a in query.interaction(task.id, subject).actions if a.action == "add_participant"
    )
    assert current.enabled and current.eligible_target_ids == (scenario.humans[2],)
    identities.set_platform_user_status(scenario.humans[2], LifecycleStatus.DISABLED)
    unavailable = next(
        a for a in query.interaction(task.id, subject).actions if a.action == "add_participant"
    )
    assert not unavailable.enabled and unavailable.eligible_target_ids == ()
    assert scenario.actions.human.tasks.task(task.id) == task


def test_instance_and_timeline_queries_require_separate_read_and_preserve_event_causes(
    runtime_database: str,
) -> None:
    from agent_platform_api.persistence.runtime_diagnostics import PostgresRuntimeDiagnostics
    from agent_platform_api.persistence.runtime_people import PostgresRuntimePeople
    from agent_platform_api.runtime.failures import classify_failure
    from agent_platform_api.runtime.queries import RuntimeQueries

    scenario = aggregation_scenario(runtime_database, "designated")
    task = observe_synthetic_engine(scenario)
    diagnostics = PostgresRuntimeDiagnostics(runtime_database)
    diagnostics.record(
        task.instance_id,
        "workflow_observation",
        classify_failure("engine_timeout"),
        trace_id=uuid4(),
    )
    query = RuntimeQueries(scenario.actions, diagnostics)
    applicant = Subject(scenario.applicant, SubjectKind.HUMAN)
    assert query.instances(applicant).items == ()
    with pytest.raises(AccessDeniedError):
        query.timeline(task.instance_id, applicant)
    grant_query_read(scenario, "business_resource")
    (summary,) = query.instances(applicant).items
    assert summary.id == task.instance_id and summary.version_id == scenario.version.id
    view = query.instance_detail(task.instance_id, applicant)
    assert view.summary == summary and view.tasks == ()  # Instance read is not task read.
    timeline = query.timeline(task.instance_id, applicant)
    # The applicant handled no node: own_nodes (the default) keeps instance-level events only.
    assert "instance.started" in {e.event_type for e in timeline.events}
    assert all(e.node_id is None for e in timeline.events)
    all_nodes = PostgresRuntimePeople.field_scope
    PostgresRuntimePeople.field_scope = lambda self, business, user, version=None: "all_nodes"  # type: ignore[method-assign]
    try:
        wide = query.timeline(task.instance_id, applicant)
    finally:
        PostgresRuntimePeople.field_scope = all_nodes  # type: ignore[method-assign]
    assert {e.event_type for e in wide.events} >= {
        "instance.started",
        "task.created",
        "task.assigned",
    }
    timeline = wide
    assert not any(e.event_type.startswith("runtime.diagnostic") for e in timeline.events)
    assert len(timeline.diagnostics) == 1 and timeline.diagnostics[0].failure is not None
    assert timeline.diagnostics[0].failure.code == "engine_timeout"
    positions = {event.id: i for i, event in enumerate(timeline.events)}
    for event in timeline.events:
        if event.cause_event_id in positions:
            assert positions[event.cause_event_id] < positions[event.id]
    assert query.instances(applicant, business_id=uuid4()).items == ()
    assert {e.id for e in timeline.events} <= {
        e.id for e in scenario.actions.human.runtime.outbox()
    }


def test_start_interaction_uses_exact_deployment_and_separate_execute_authority(
    runtime_database: str,
) -> None:
    from agent_platform_api.runtime.queries import RuntimeQueries

    scenario = aggregation_scenario(runtime_database, "designated")
    task = observe_synthetic_engine(scenario)
    instance = scenario.actions.human.runtime.instance(task.instance_id)
    query = RuntimeQueries(scenario.actions)
    applicant = Subject(scenario.applicant, SubjectKind.HUMAN)
    deployments = query.deployments(applicant)
    assert len(deployments.items) == 1 and deployments.items[0].id == instance.deployment_id
    view = query.start_interaction(instance.deployment_id, applicant)
    assert view.deployment.version_id == instance.version_id and view.deployment.ready
    assert view.sources == ("api", "admin_test") and view.confirmation
    assert view.fields[0].id == scenario.version.blueprint.fields[0].id
    assert view.fields[0].value is None and not view.fields[0].readonly
    reviewer = Subject(scenario.humans[0], SubjectKind.HUMAN)
    assert query.deployments(reviewer).items == ()
    with pytest.raises(AccessDeniedError):
        query.start_interaction(instance.deployment_id, reviewer)


def test_interaction_editable_rule_is_rechecked_on_submit_and_hidden_fields_stay_hidden(
    runtime_database: str,
) -> None:
    from agent_platform_api.runtime.domain import RuntimeConflict
    from agent_platform_api.runtime.queries import RuntimeQueries

    hidden_id = uuid4()

    def configure(data: dict[str, Any], role: UUID) -> None:
        rule_id = str(uuid4())
        data["fields"].append(
            {
                "id": str(hidden_id),
                "name": "Not in this task view",
                "field_type": "text",
                "source": {"kind": "PlatformOwned"},
            }
        )
        data["ui_fields"].append({"field_id": str(hidden_id), "label": "Hidden", "visible": False})
        data["rules"] = [
            {
                "id": rule_id,
                "name": "Check supplied fact",
                "group": "validation",
                "conditions": [
                    {"field_id": data["fields"][0]["id"], "operator": "eq", "value": "verified"}
                ],
                "decision": "eligible",
            }
        ]
        data["runtime_definition"]["human_tasks"][0]["actions"][0]["rule_id"] = rule_id

    scenario = aggregation_scenario(runtime_database, "designated", configure_extra=configure)
    grant_query_read(scenario)
    field = str(scenario.version.blueprint.fields[0].id)
    task = observe_synthetic_engine(
        scenario, fields={field: "unverified", str(hidden_id): "private fact"}
    )
    query = RuntimeQueries(scenario.actions)
    subject = Subject(scenario.humans[0], SubjectKind.HUMAN)
    view = query.interaction(task.id, subject)
    assert len(view.fields) == 1 and view.fields[0].id != hidden_id and not view.fields[0].readonly
    complete = next(a for a in view.actions if a.action == "complete")
    assert complete.enabled and complete.requires_input
    with pytest.raises(RuntimeConflict, match="task_rule_not_satisfied"):
        scenario.submit(task.id, subject.id)
    assert scenario.submit(task.id, subject.id, fields={field: "verified"}).state == "pending"


def test_task_query_cursor_covers_all_shared_facts_without_duplicates(
    runtime_database: str,
) -> None:
    from agent_platform_api.runtime.queries import RuntimeQueries
    from agent_platform_api.runtime.tasks import TaskObservation

    scenario = aggregation_scenario(runtime_database, "designated")
    grant_query_read(scenario)
    first = observe_synthetic_engine(scenario)
    identifiers = {first.id}
    # Synthetic distinct engine occurrences test projection paging, not parallel BPMN execution.
    with scenario.actions.human.tasks.transaction():
        for index in range(100):
            task = scenario.actions.human.observe(
                first.instance_id,
                TaskObservation(
                    engine_task_id=f"query-occurrence-{index}",
                    process_instance_id="process",
                    definition_id="definition",
                    node_id="review",
                ),
                trace_id=uuid4(),
            )
            identifiers.add(task.id)
    query = RuntimeQueries(scenario.actions)
    subject = Subject(scenario.humans[0], SubjectKind.HUMAN)
    page = query.my_work(subject)
    assert len(page.items) == 100 and page.next_cursor is not None
    last = query.my_work(subject, after_id=page.next_cursor)
    assert len(last.items) == 1 and last.next_cursor is None
    assert {task.id for task in page.items}.isdisjoint(task.id for task in last.items)
    assert {task.id for task in (*page.items, *last.items)} == identifiers
