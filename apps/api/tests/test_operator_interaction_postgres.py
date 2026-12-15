"""On a publication-test instance the business owner sees and runs the handler's actions."""

from uuid import uuid4

import pytest
from runtime_aggregation_fixtures import AggregationScenario, aggregation_scenario
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_runtime_postgres import runtime_database as runtime_database
from test_runtime_queries import grant_query_read

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.persistence.role_repository import PostgresBusinessRoleRepository
from agent_platform_api.role.service import BusinessRoleService
from agent_platform_api.runtime.domain import BusinessStart
from agent_platform_api.runtime.queries import RuntimeQueries
from agent_platform_api.runtime.tasks import HumanTask, TaskObservation

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def observe(scenario: AggregationScenario, source: str) -> HumanTask:
    runtime = scenario.actions.human.runtime
    version = scenario.version
    deploy = scenario.runtime.deploy(
        version.business_id, version.id, actor_id=scenario.applicant, key="deploy", trace_id=uuid4()
    )
    runtime.advance(
        runtime.advance(deploy, "dispatching"),
        "succeeded",
        deployment_id="deployment",
        definition_id="definition",
    )
    start = scenario.runtime.start(
        BusinessStart(deployment_id=deploy.target_id, source=source, idempotency_key="start"),  # type: ignore[arg-type]
        actor_id=scenario.applicant,
        trace_id=uuid4(),
    )
    runtime.advance(
        runtime.advance(start, "dispatching"), "succeeded", process_instance_id="process"
    )
    return scenario.actions.human.observe(
        start.target_id,
        TaskObservation(
            engine_task_id="task",
            process_instance_id="process",
            definition_id="definition",
            node_id="review",
        ),
        trace_id=uuid4(),
    )


def enabled(view: object) -> set[str]:
    return {a.action for a in view.actions if a.enabled}  # type: ignore[attr-defined]


def test_the_owner_of_a_test_instance_acts_as_the_designated_handler(runtime_database: str) -> None:
    scenario = aggregation_scenario(runtime_database, "designated")
    role = grant_query_read(scenario)
    # the owner may read tasks of the business (a handler-role read grant); not the node's handler
    BusinessRoleService(PostgresBusinessRoleRepository(runtime_database)).assign_user(
        role, scenario.applicant
    )
    task = observe(scenario, "admin_test")
    owner = Subject(scenario.applicant, SubjectKind.HUMAN)
    assert scenario.applicant not in (scenario.humans[0],)
    view = RuntimeQueries(scenario.actions).interaction(task.id, owner)
    assert enabled(view) == {"complete", "reject"}  # shown for the handler's node, not disabled
    receipt = scenario.submit(task.id, scenario.applicant)
    assert receipt.actor_id == scenario.applicant  # the command and its audit stay the operator's
    saved = scenario.actions.resolve_command(receipt)
    assert saved.after.participants[0].user_id == scenario.humans[0]
    assert saved.after.participants[0].state == "completed"


def test_a_real_instance_keeps_denying_the_owner(runtime_database: str) -> None:
    scenario = aggregation_scenario(runtime_database, "designated")
    grant_query_read(scenario)
    task = observe(scenario, "api")
    owner = Subject(scenario.applicant, SubjectKind.HUMAN)
    try:
        view = RuntimeQueries(scenario.actions).interaction(task.id, owner)
    except AccessDeniedError:
        return
    assert enabled(view) == set()
    with pytest.raises(AccessDeniedError):
        scenario.submit(task.id, scenario.applicant)


def test_a_stranger_on_a_test_instance_is_unchanged(runtime_database: str) -> None:
    scenario = aggregation_scenario(runtime_database, "designated")
    grant_query_read(scenario)
    task = observe(scenario, "admin_test")
    stranger = Subject(scenario.humans[2], SubjectKind.HUMAN)
    with pytest.raises(AccessDeniedError):
        RuntimeQueries(scenario.actions).interaction(task.id, stranger)
    with pytest.raises(AccessDeniedError):
        scenario.submit(task.id, scenario.humans[2])
