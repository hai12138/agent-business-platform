from typing import Any
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from runtime_aggregation_fixtures import aggregation_scenario
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_runtime_aggregation import observe_synthetic_engine
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.runtime.domain import BusinessStart, FieldValue, RuntimeValidationError
from agent_platform_api.runtime.tasks import TaskActionRequest


@pytest.mark.parametrize(
    "invalid", ["nul", "surrogate", "nan", "oversized_number", "comment", "key"]
)
def test_unrepresentable_runtime_input_is_a_controlled_rejection_without_new_facts(
    runtime_database: str, invalid: str
) -> None:
    def configure(data: dict[str, Any], role: UUID) -> None:
        if invalid == "oversized_number":
            data["fields"][0]["field_type"] = "integer"

    scenario = aggregation_scenario(runtime_database, "designated", configure_extra=configure)
    task = observe_synthetic_engine(scenario)
    repo = scenario.actions.human.runtime
    instance = repo.instance(task.instance_id)
    before = repo.events(instance.id)
    field_id = str(scenario.version.blueprint.fields[0].id)
    values: dict[str, FieldValue] = {
        "nul": "a\x00b",
        "surrogate": "\ud800",
        "nan": float("nan"),
        "oversized_number": 10**400,
        "comment": "valid",
        "key": "valid",
    }
    fields = {field_id: values[invalid]}
    with pytest.raises((RuntimeValidationError, ValidationError)):
        request = TaskActionRequest(
            action="complete",
            expected_revision=task.revision,
            idempotency_key="\ud800" if invalid == "key" else "invalid-input",
            confirmed=True,
            fields=fields,
            comment="\x00" if invalid == "comment" else "",
        )
        scenario.actions.submit(
            task.id,
            request,
            subject=Subject(scenario.humans[0], SubjectKind.HUMAN),
            trace_id=uuid4(),
        )
    if invalid != "comment":
        with pytest.raises((RuntimeValidationError, ValidationError)):
            start = BusinessStart(
                deployment_id=instance.deployment_id,
                source="api",
                idempotency_key="\ud800" if invalid == "key" else "invalid-start",
                fields=fields,
            )
            scenario.runtime.start(start, actor_id=scenario.applicant, trace_id=uuid4())
    assert repo.events(instance.id) == before
    assert repo.instance(instance.id) == instance
    assert scenario.actions.human.tasks.task(task.id) == task
