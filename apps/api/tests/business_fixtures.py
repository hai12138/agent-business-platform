from uuid import uuid4

from agent_platform_api.business.domain import (
    Blueprint,
    BusinessStatus,
    DataField,
    Metadata,
    SourceAuthority,
    UiField,
    Workflow,
    WorkflowNode,
)


def structurally_ready_blueprint(name: str = "Independent business") -> Blueprint:
    """Small generic definition, not a Business template or external integration fixture."""
    field_id = uuid4()
    return Blueprint(
        metadata=Metadata(name=name, purpose="Validate immutable modeling artifacts"),
        fields=(
            DataField(
                id=field_id,
                name="Reference",
                field_type="text",
                source=SourceAuthority(kind="PlatformOwned"),
            ),
        ),
        ui_fields=(UiField(field_id=field_id, label="Reference"),),
        workflow=Workflow(
            id=uuid4(),
            revision=1,
            bpmn_xml='<definitions xmlns="http://www.omg.org/spec/BPMN/20100524/MODEL">'
            '<process id="flow"><startEvent id="start"/><endEvent id="end"/>'
            '<sequenceFlow id="f1" sourceRef="start" targetRef="end"/>'
            "</process></definitions>",
            nodes=(
                WorkflowNode(id="start", name="Start", kind="start"),
                WorkflowNode(id="end", name="End", kind="end"),
            ),
        ),
        statuses=(BusinessStatus(id=uuid4(), code="new", label="New", initial=True),),
    )
