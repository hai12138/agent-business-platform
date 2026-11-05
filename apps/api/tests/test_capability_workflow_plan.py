from datetime import UTC, datetime
from uuid import uuid4

import pytest
from test_capability_workflow_definition import capability_blueprint_payload

from agent_platform_api.business.domain import Blueprint
from agent_platform_api.capability.errors import CapabilityConflict
from agent_platform_api.capability.workflow_plan import WorkflowCapabilityPlan
from agent_platform_api.runtime.domain import BusinessInstance


@pytest.mark.parametrize("schema_version", ["3", "4", "5"])
def test_plan_uses_pinned_declarations_and_occurrence_identity_not_caller_authority(
    schema_version: str,
) -> None:
    data = capability_blueprint_payload()
    data["schema_version"] = schema_version
    if schema_version == "5":
        data["plugin_runtime"] = {"bindings": []}
    field = str(uuid4())
    data["fields"] = [
        {
            "id": field,
            "name": "Result",
            "field_type": "text",
            "classification": "Sensitive",
            "source": {"kind": "PlatformOwned"},
        }
    ]
    node = data["runtime_definition"]["capability_nodes"][0]
    node["input_mapping"] = {"fields": [{"source": ["fields", field], "target": "request"}]}
    node["result_mapping"] = {"fields": [{"source": ["value"], "target": field}]}
    now = datetime.now(UTC)
    instance = BusinessInstance(
        id=uuid4(),
        business_id=uuid4(),
        version_id=uuid4(),
        deployment_id=uuid4(),
        definition_id="definition",
        process_instance_id="process",
        applicant_id=uuid4(),
        source="api",
        fields={field: "Known input"},
        business_status_id=uuid4(),
        workflow_state="running",
        integration_status="succeeded",
        revision=2,
        created_at=now,
        updated_at=now,
    )
    blueprint = Blueprint.model_validate(data)
    assert blueprint.runtime_definition is not None
    assert blueprint.runtime_definition.capability_nodes is not None
    plan = WorkflowCapabilityPlan()
    first = plan.command(
        blueprint, instance, node_id="effect", occurrence_id="first", trace_id=uuid4()
    )
    second = plan.command(
        blueprint, instance, node_id="effect", occurrence_id="second", trace_id=uuid4()
    )
    assert first.instance_id == instance.id and first.business_version_id == instance.version_id
    assert (
        first.service_identity_id
        == blueprint.runtime_definition.capability_nodes[0].service_identity_id
    )
    assert first.initiated_by == instance.applicant_id and first.input == {"request": "Known input"}
    assert "Sensitive" in first.classifications
    assert first.idempotency_key != second.idempotency_key
    assert (
        first.fingerprint()
        == plan.command(
            blueprint, instance, node_id="effect", occurrence_id="first", trace_id=uuid4()
        ).fingerprint()
    )
    assert plan.results(blueprint, "effect", {"value": "Verified"}) == {field: "Verified"}
    with pytest.raises(CapabilityConflict, match="workflow_result_invalid"):
        plan.results(blueprint, "effect", {"value": True})
    data["fields"][0]["source"] = {
        "kind": "ExternalReference",
        "source": {"resource_id": str(uuid4()), "version": "1"},
        "external_key": "foreign",
    }
    with pytest.raises(CapabilityConflict, match="workflow_result_source"):
        plan.results(Blueprint.model_validate(data), "effect", {"value": "Verified"})
    with pytest.raises(CapabilityConflict):
        plan.command(
            blueprint, instance, node_id="unknown", occurrence_id="first", trace_id=uuid4()
        )
