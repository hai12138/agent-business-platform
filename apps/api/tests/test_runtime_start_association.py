from dataclasses import replace
from uuid import uuid4

import pytest
from runtime_aggregation_fixtures import aggregation_scenario
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_runtime_dispatch import ExternalEngine, ExternalResult
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.runtime.dispatch import RuntimeDispatcher
from agent_platform_api.runtime.domain import BusinessStart


@pytest.mark.parametrize("association", ["foreign_key", "missing_key", "empty_id"])
def test_start_response_cannot_bind_an_unverified_platform_instance(
    runtime_database: str, association: str
) -> None:
    scenario = aggregation_scenario(runtime_database, "designated")
    repo = scenario.actions.human.runtime
    deployed = scenario.runtime.deploy(
        scenario.version.business_id,
        scenario.version.id,
        actor_id=scenario.applicant,
        key="deploy",
        trace_id=uuid4(),
    )

    class UnverifiedStart(ExternalEngine):
        def start(self, definition_id: str, business_key: str, trace_id: str) -> ExternalResult:
            response = super().start(definition_id, business_key, trace_id)
            record = replace(response.records[0], business_key=business_key)
            if association == "foreign_key":
                record = replace(record, business_key=str(uuid4()))
            elif association == "missing_key":
                record = replace(record, business_key=None)
            else:
                record = replace(record, id="")
            return ExternalResult(records=(record,))

    engine = UnverifiedStart(repo.deployment(deployed.target_id).process_key)
    dispatcher = RuntimeDispatcher(repo, engine, scenario.authorization)
    assert dispatcher.dispatch(deployed.id).state == "succeeded"
    command = scenario.runtime.start(
        BusinessStart(deployment_id=deployed.target_id, source="api", idempotency_key="start"),
        actor_id=scenario.applicant,
        trace_id=uuid4(),
    )
    result = dispatcher.dispatch(command.id)
    assert result.state == "outcome_unknown" and result.error_code == "instance_mismatch"
    assert repo.instance(command.target_id).process_instance_id is None
    assert dispatcher.dispatch(command.id) == result
    assert len(engine.instances) == 1
