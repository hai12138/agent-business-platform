"""Phase-aware required fields: start stays open for later tasks; completion enforces them."""

from uuid import uuid4

import pytest

from agent_platform_api.business.domain import (
    Blueprint,
    DataField,
    HumanTaskDefinition,
    Metadata,
    RuntimeDefinition,
    SourceAuthority,
    TaskActionDefinition,
    TaskAssignment,
    Workflow,
    WorkflowNode,
)
from agent_platform_api.runtime.domain import RuntimeValidationError
from agent_platform_api.runtime.fields import (
    phase_required_ids,
    start_required_ids,
    validate_fields,
)


def _field(name: str, *, required: bool) -> DataField:
    return DataField(
        id=uuid4(),
        name=name,
        field_type="text",
        required=required,
        source=SourceAuthority(kind="PlatformOwned"),
    )


def _blueprint(starter: DataField, later: DataField) -> Blueprint:
    reviewer = uuid4()
    return Blueprint(
        schema_version="2",
        metadata=Metadata(name="Phase fields", purpose="Validate required fields by human task"),
        fields=(starter, later),
        workflow=Workflow(
            id=uuid4(),
            revision=1,
            bpmn_xml='<definitions xmlns="http://www.omg.org/spec/BPMN/20100524/MODEL">'
            '<process id="flow"><userTask id="review"/></process></definitions>',
            nodes=(WorkflowNode(id="review", name="Review", kind="human_task"),),
        ),
        runtime_definition=RuntimeDefinition(
            human_tasks=(
                HumanTaskDefinition(
                    node_id="review",
                    assignment=TaskAssignment(mode="designated", user_ids=(reviewer,)),
                    actions=(
                        TaskActionDefinition(
                            action="approve", actor="assignee", outcome="approved"
                        ),
                        TaskActionDefinition(
                            action="reject", actor="assignee", outcome="rejected"
                        ),
                        TaskActionDefinition(action="claim", actor="candidate", outcome=None),
                    ),
                    forbid_self_approval=False,
                    editable_field_ids=(later.id,),
                ),
            ),
        ),
    )


def test_start_omits_a_required_field_that_a_later_task_edits() -> None:
    starter, later = _field("Reason", required=True), _field("Decision", required=True)
    blueprint = _blueprint(starter, later)
    required = start_required_ids(blueprint)
    assert required == {str(starter.id)}
    validate_fields(blueprint.fields, {str(starter.id): "borrow"}, required_ids=required)
    with pytest.raises(RuntimeValidationError, match="required_business_field"):
        validate_fields(blueprint.fields, {}, required_ids=required)


def test_positive_completion_requires_only_the_node_required_fields() -> None:
    starter, later = _field("Reason", required=True), _field("Decision", required=True)
    blueprint = _blueprint(starter, later)
    editable = blueprint.runtime_definition.human_tasks[0].editable_field_ids  # type: ignore[union-attr]
    required = phase_required_ids(blueprint, editable, "approve")
    assert required is not None
    assert required == {str(later.id)}
    validate_fields(
        blueprint.fields,
        {str(later.id): "yes"},
        required_ids=required,
    )
    with pytest.raises(RuntimeValidationError, match="required_business_field"):
        validate_fields(blueprint.fields, {str(later.id): "   "}, required_ids=required)
    for action in ("submit", "complete"):
        assert phase_required_ids(blueprint, editable, action) == required


def test_reject_return_and_claim_do_not_require_the_node_field() -> None:
    starter, later = _field("Reason", required=True), _field("Decision", required=True)
    blueprint = _blueprint(starter, later)
    editable = blueprint.runtime_definition.human_tasks[0].editable_field_ids  # type: ignore[union-attr]
    reject_ids = phase_required_ids(blueprint, editable, "reject")
    assert reject_ids is not None
    assert reject_ids == {str(starter.id)}
    validate_fields(
        blueprint.fields,
        {str(starter.id): "borrow"},
        required_ids=reject_ids,
    )
    assert phase_required_ids(blueprint, editable, "return") == reject_ids
    claim_ids = phase_required_ids(blueprint, editable, "claim")
    assert claim_ids == frozenset()
    validate_fields(blueprint.fields, {}, required_ids=claim_ids)


@pytest.mark.parametrize(
    "action", ["transfer", "delegate", "add_participant", "withdraw", "cancel", "release"]
)
def test_lifecycle_actions_require_no_business_fields(action: str) -> None:
    starter, later = _field("Reason", required=True), _field("Decision", required=True)
    blueprint = _blueprint(starter, later)
    editable = blueprint.runtime_definition.human_tasks[0].editable_field_ids  # type: ignore[union-attr]
    assert phase_required_ids(blueprint, editable, action) == frozenset()
    validate_fields(blueprint.fields, {}, required_ids=frozenset())


@pytest.mark.parametrize("action", ["reject", "return"])
def test_early_release_does_not_require_a_later_nodes_uneditable_field(action: str) -> None:
    starter, decision, future = (
        _field("Reason", required=True),
        _field("Decision", required=True),
        _field("Fulfillment", required=True),
    )
    original = _blueprint(starter, decision)
    assert original.workflow is not None and original.runtime_definition is not None
    data = original.model_dump(mode="json")
    data["fields"].append(future.model_dump(mode="json"))
    data["workflow"]["bpmn_xml"] = data["workflow"]["bpmn_xml"].replace(
        "</process>", '<userTask id="fulfill"/></process>'
    )
    data["workflow"]["nodes"].append(
        {"id": "fulfill", "name": "Fulfill", "kind": "human_task"}
    )
    later_task = original.runtime_definition.human_tasks[0].model_copy(
        update={"node_id": "fulfill", "editable_field_ids": (future.id,)}
    )
    data["runtime_definition"]["human_tasks"].append(later_task.model_dump(mode="json"))
    blueprint = Blueprint.model_validate(data)
    values = {str(starter.id): "borrow"}
    validate_fields(blueprint.fields, values, required_ids=start_required_ids(blueprint))
    required = phase_required_ids(blueprint, (decision.id,), action)
    validate_fields(blueprint.fields, values, required_ids=required)
    with pytest.raises(RuntimeValidationError, match="required_business_field"):
        validate_fields(blueprint.fields, {}, required_ids=required)
