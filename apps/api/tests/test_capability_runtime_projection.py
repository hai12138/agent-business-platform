from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from test_phase_required_services import PhaseScenario

from agent_platform_api.capability.errors import CapabilityConflict
from agent_platform_api.capability.runtime_projection import WorkflowIntegrationStatus
from agent_platform_api.runtime.queries import RuntimeQueries


def fixture(states):
    instance = PhaseScenario().instance.model_copy(update={"integration_status": "succeeded"})
    links, values = [], {}
    for state, continuation in states:
        identifier = uuid4()
        command = SimpleNamespace(
            instance_id=instance.id,
            business_id=instance.business_id,
            business_version_id=instance.version_id,
            deployment_id=instance.deployment_id,
            node_id="external",
        )
        values[identifier] = SimpleNamespace(state=state, command=command)
        links.append(
            SimpleNamespace(
                instance_id=instance.id,
                invocation_id=identifier,
                node_id="external",
                state=continuation,
            )
        )
    occurrences, invocations = Mock(), Mock()
    occurrences.list.return_value = tuple(links)
    invocations.get.side_effect = values.__getitem__
    return instance, WorkflowIntegrationStatus(occurrences, invocations), values


@pytest.mark.parametrize(
    "states,expected",
    [
        ([], "succeeded"),
        ([("verified", "resumed")], "succeeded"),
        ([("verified", "resumed"), ("result_unknown", "waiting")], "outcome_unknown"),
        ([("failed", "waiting"), ("result_unknown", "waiting")], "outcome_unknown"),
        ([("verified", "resumed"), ("rejected", "waiting")], "failed"),
        ([("queued", "waiting")], "pending"),
        ([("dispatching", "waiting")], "pending"),
        ([("awaiting_event", "waiting")], "pending"),
        ([("verified", "waiting")], "pending"),
        ([("verified", "resuming")], "pending"),
        ([("verified", "unknown")], "outcome_unknown"),
    ],
)
def test_prior_success_does_not_hide_unknown_failed_or_pending_external_exchange(states, expected):
    instance, projection, _ = fixture(states)
    assert projection(instance) == expected
    assert instance.integration_status == "succeeded"  # No historical fact is rewritten.
    assert all(call[0] == "get" for call in projection.invocations.method_calls)
    projection.occurrences.list.assert_called_once_with(instance.id)


@pytest.mark.parametrize(
    "field",
    [
        "instance_id",
        "business_id",
        "business_version_id",
        "deployment_id",
        "node_id",
    ],
)
def test_summary_rejects_foreign_invocation_association(field):
    instance, projection, values = fixture([("verified", "resumed")])
    setattr(next(iter(values.values())).command, field, uuid4())
    with pytest.raises(CapabilityConflict, match="workflow_invocation_association"):
        projection(instance)


def test_projection_failure_is_not_reported_as_success():
    instance, projection, _ = fixture([("verified", "resumed")])
    projection.invocations.get.side_effect = RuntimeError("read unavailable")
    with pytest.raises(RuntimeError, match="read unavailable"):
        projection(instance)


def test_runtime_summary_uses_projection_only_for_versions_with_capability_nodes():
    scenario = PhaseScenario()
    projection = Mock(return_value="outcome_unknown")
    queries = RuntimeQueries(scenario.actions, integration_status=projection)
    blueprint = scenario.version.blueprint
    assert (
        queries.summary(scenario.instance, blueprint).integration_status
        == scenario.instance.integration_status
    )
    projection.assert_not_called()
    # Only the presence flag is needed by summary; compilation remains separately validated.
    view = SimpleNamespace(
        metadata=blueprint.metadata,
        statuses=blueprint.statuses,
        runtime_definition=SimpleNamespace(capability_nodes=(object(),)),
    )
    result = queries.summary(scenario.instance, view)
    assert result.integration_status == "outcome_unknown"
    assert result.business_status_id == scenario.instance.business_status_id
    assert result.workflow_state == scenario.instance.workflow_state
    projection.assert_called_once_with(scenario.instance)
