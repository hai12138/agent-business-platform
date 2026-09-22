from uuid import uuid4

import pytest
from pydantic import ValidationError

from agent_platform_api.business.domain import Blueprint, DataField, Metadata, SourceAuthority


def test_typed_dynamic_fields_round_trip_and_external_source_requires_reference() -> None:
    field_id = uuid4()
    blueprint = Blueprint(
        metadata=Metadata(name="Independent definition", purpose="A schema without vertical code"),
        fields=(
            DataField(
                id=field_id,
                name="Requested value",
                field_type="decimal",
                classification="Sensitive",
                source=SourceAuthority(kind="PlatformOwned"),
            ),
        ),
    )
    restored = Blueprint.model_validate_json(blueprint.model_dump_json())
    assert restored.fields[0].id == field_id
    assert restored.fields[0].classification == "Sensitive"
    with pytest.raises(ValidationError, match="external source"):
        SourceAuthority(kind="ControlledSync")


def test_workflow_rules_status_and_ui_are_typed_and_cross_referenced() -> None:
    from agent_platform_api.business.domain import (
        BusinessStatus,
        Condition,
        Rule,
        StatusTransition,
        UiField,
        Workflow,
        WorkflowNode,
    )

    field_id, status_a, status_b = uuid4(), uuid4(), uuid4()
    blueprint = Blueprint(
        metadata=Metadata(name="Generic", purpose="Cross references"),
        fields=(
            DataField(
                id=field_id,
                name="Amount",
                field_type="decimal",
                source=SourceAuthority(kind="PlatformOwned"),
            ),
        ),
        ui_fields=(UiField(field_id=field_id, label="Amount"),),
        workflow=Workflow(
            id=uuid4(),
            revision=1,
            bpmn_xml='<definitions xmlns="http://www.omg.org/spec/BPMN/20100524/MODEL">'
            '<process id="flow"><userTask id="review"/></process></definitions>',
            nodes=(WorkflowNode(id="review", name="Review", kind="human_task"),),
        ),
        rules=(
            Rule(
                id=uuid4(),
                name="Review condition",
                group="review",
                conditions=(Condition(field_id=field_id, operator="gt", value=100),),
                decision="review_required",
            ),
        ),
        statuses=(
            BusinessStatus(id=status_a, code="new", label="New", initial=True),
            BusinessStatus(id=status_b, code="reviewed", label="Reviewed"),
        ),
        transitions=(
            StatusTransition(from_id=status_a, to_id=status_b, workflow_node_id="review"),
        ),
    )
    assert Blueprint.model_validate_json(blueprint.model_dump_json()) == blueprint
    with pytest.raises(ValidationError, match="unknown field"):
        Blueprint.model_validate(
            {**blueprint.model_dump(), "ui_fields": [{"field_id": uuid4(), "label": "Orphan"}]}
        )
    with pytest.raises(ValidationError, match="executable"):
        Workflow(id=uuid4(), revision=1, bpmn_xml="<scriptTask/>")
    with pytest.raises(ValidationError):
        Condition.model_validate({"field_id": field_id, "operator": "python", "value": "import os"})


def test_operating_configuration_and_capability_are_declarations_not_runtime_code() -> None:
    from agent_platform_api.business.domain import (
        CapabilityDeclaration,
        OperatingConfiguration,
        ResourceReference,
        Setting,
        Trigger,
    )

    capability = CapabilityDeclaration(
        id=uuid4(),
        version="1",
        name="Inspect record",
        kind="Query",
        semantics="Returns authorized state",
        side_effects="None",
        intent="sync",
        authorization=ResourceReference(resource_id=uuid4(), version="1"),
    )
    blueprint = Blueprint(
        metadata=Metadata(name="Configurable", purpose="Definition only"),
        configuration=OperatingConfiguration(triggers=(Trigger(kind="manual", name="Start"),)),
        capabilities=(capability,),
    )
    assert blueprint.capabilities[0].kind == "Query"
    assert blueprint.configuration.triggers[0].kind == "manual"
    with pytest.raises(ValidationError, match="credential"):
        Setting(name="refresh_token", value="must-not-store")


def test_readiness_rejects_disconnected_workflow_and_never_infers_production() -> None:
    from business_fixtures import structurally_ready_blueprint

    from agent_platform_api.business.readiness import evaluate
    from agent_platform_api.business.resources import ResourceResolver, UnavailableResourceCatalog

    blueprint = structurally_ready_blueprint()
    resolver = ResourceResolver(UnavailableResourceCatalog())
    assert evaluate(blueprint, resolver).test_ready
    payload = blueprint.model_dump()
    assert blueprint.workflow is not None
    payload["workflow"]["bpmn_xml"] = blueprint.workflow.bpmn_xml.replace(
        '<sequenceFlow id="f1" sourceRef="start" targetRef="end"/>', ""
    )
    result = evaluate(Blueprint.model_validate(payload), resolver)
    assert not result.design_ready
    assert not result.test_ready
    assert not result.production_ready
