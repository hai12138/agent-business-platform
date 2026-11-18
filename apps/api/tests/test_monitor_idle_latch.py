from uuid import uuid4

import pytest
from runtime_aggregation_fixtures import aggregation_scenario
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_runtime_aggregation import observe_synthetic_engine
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.persistence import connection as connection_module
from agent_platform_api.persistence.runtime_diagnostics import PostgresRuntimeDiagnostics
from agent_platform_api.persistence.runtime_observations import PostgresRuntimeObservations
from agent_platform_api.runtime.failures import classify_failure

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def modes(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    seen: list[str] = []
    original = connection_module._security_latch

    def spy(connection, exclusive):  # type: ignore[no-untyped-def]
        result = original(connection, exclusive)
        seen.append(result[1])
        return result

    monkeypatch.setattr(connection_module, "_security_latch", spy)
    return seen


def _instance(runtime_database: str):  # type: ignore[no-untyped-def]
    scenario = aggregation_scenario(runtime_database, "designated")
    task = observe_synthetic_engine(scenario)
    return scenario.actions.human.runtime.instance(task.instance_id)


def test_idle_diagnostic_record_takes_only_the_shared_latch_and_a_change_still_writes(
    runtime_database: str, modes: list[str]
) -> None:
    instance = _instance(runtime_database)
    diagnostics = PostgresRuntimeDiagnostics(runtime_database)
    modes.clear()
    assert diagnostics.record(instance.id, "workflow_observation", None, trace_id=uuid4()) is None
    assert modes and set(modes) == {"share"}
    modes.clear()
    failure = classify_failure("engine_timeout")
    written = diagnostics.record(instance.id, "workflow_observation", failure, trace_id=uuid4())
    assert written is not None and written.revision == 1 and "exclusive" in modes
    modes.clear()
    again = diagnostics.record(instance.id, "workflow_observation", failure, trace_id=uuid4())
    assert again == written
    assert set(modes) == {"share"}
    modes.clear()
    resolved = diagnostics.record(instance.id, "workflow_observation", None, trace_id=uuid4())
    assert resolved is not None and resolved.revision == 2 and "exclusive" in modes


def test_idle_observation_takes_no_exclusive_latch_but_completion_still_can(
    runtime_database: str, modes: list[str]
) -> None:
    instance = _instance(runtime_database)
    observations = PostgresRuntimeObservations(runtime_database)
    modes.clear()
    assert observations.observe(instance, (), completed=False, trace_id=uuid4()) is False
    assert modes and set(modes) == {"share"}
    modes.clear()
    observations.observe(instance, (), completed=True, trace_id=uuid4())
    assert "exclusive" in modes
