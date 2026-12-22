"""CR-S6-ANALYST-AUTONOMY-001: shared executable rules, normalization and failure feedback."""

import json
import re
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from dsh_integration_support import IntegrationCase, MemoryBusinessRepository, MemoryState
from pydantic import ValidationError

from agent_platform_api.analyst.domain import (
    AnalystContentRejection,
    AnalystMessage,
    ModelingGuidance,
    ProviderAnalystContext,
    StructuredInterview,
    parse_analyst_output,
)
from agent_platform_api.analyst.guidance import ANALYST_GUIDANCE_RULES, ANALYST_GUIDANCE_VERSION
from agent_platform_api.analyst.normalization import normalize_response_payload
from agent_platform_api.analyst.provider_service import ProviderAnalystService
from agent_platform_api.authorization import http
from agent_platform_api.authorization.application import Operation
from agent_platform_api.business.domain import Blueprint, Metadata, ResourceKind, RuntimeDefinition
from agent_platform_api.business.errors import ModelingError
from agent_platform_api.business.executable import draft_problem
from agent_platform_api.business.normalization import next_artifact_revision, owned_bpmn
from agent_platform_api.business.proposals import Interview, SetRuntimeDefinition
from agent_platform_api.business.readiness import evaluate
from agent_platform_api.business.resources import (
    RegistryResource,
    ResourceResolver,
    StaticResourceCatalog,
)
from agent_platform_api.business.service import ModelingService
from agent_platform_api.runtime.compiler import compile_workflow

BPMN = "http://www.omg.org/spec/BPMN/20100524/MODEL"
ROLE = UUID("9c8cc796-e8ed-489a-ae70-b03aa2f759b5")


def pool_interview(*, claim: bool = True, condition: bool = False) -> dict[str, Any]:
    field = str(uuid4())
    flow = (
        '<sequenceFlow id="f2" sourceRef="review" targetRef="end">'
        '<conditionExpression xsi:type="tFormalExpression" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">${ok}</conditionExpression>'
        "</sequenceFlow>"
        if condition
        else '<sequenceFlow id="f2" sourceRef="review" targetRef="end"/>'
    )
    actions = [{"action": "complete", "actor": "assignee", "outcome": "done"}]
    if claim:
        actions.insert(0, {"action": "claim", "actor": "candidate"})
    return {
        "kind": "interview",
        "interview": {
            "statement": "Synthetic pool review",
            "operations": [
                {
                    "kind": "set_data_schema",
                    "fields": [
                        {
                            "id": field,
                            "name": "Reason",
                            "field_type": "text",
                            "source": {"kind": "PlatformOwned"},
                        }
                    ],
                    "ui_fields": [{"field_id": field, "label": "Reason"}],
                },
                {
                    "kind": "set_workflow",
                    "value": {
                        "id": str(uuid4()),
                        "revision": 1,
                        "bpmn_xml": f'<definitions xmlns="{BPMN}"><process id="p">'
                        '<startEvent id="start"/><userTask id="review" name="Review"/>'
                        '<endEvent id="end"/>'
                        '<sequenceFlow id="f1" sourceRef="start" targetRef="review"/>'
                        f"{flow}</process></definitions>",
                        "nodes": [
                            {"id": "start", "name": "Start", "kind": "start"},
                            {"id": "review", "name": "Review", "kind": "human_task"},
                            {"id": "end", "name": "End", "kind": "end"},
                        ],
                    },
                },
                {
                    "kind": "set_runtime_definition",
                    "value": {
                        "human_tasks": [
                            {
                                "node_id": "review",
                                "assignment": {
                                    "mode": "pool",
                                    "user_ids": [],
                                    "scope": {"role_ids": [str(ROLE)]},
                                },
                                "actions": actions,
                                "forbid_self_approval": False,
                            }
                        ],
                        "status_mappings": [],
                    },
                },
            ],
        },
    }


def service() -> ModelingService:
    catalog = StaticResourceCatalog(
        (RegistryResource(id=ROLE, kind=ResourceKind.ROLE, name="值班审批人", version="1"),)
    )
    return ModelingService(MemoryBusinessRepository(MemoryState()), catalog=catalog)


def draft(modeling: ModelingService) -> UUID:
    return modeling.create(
        Blueprint(
            schema_version="4",
            metadata=Metadata(name="Synthetic", purpose="Autonomy"),
            runtime_definition=RuntimeDefinition(),
        ),
        actor_id=uuid4(),
        trace_id=uuid4(),
    ).id


def interview_of(payload: dict[str, Any]) -> Interview:
    response = parse_analyst_output(json.dumps(payload))
    assert isinstance(response, StructuredInterview)
    return response.interview


def test_role_designation_without_user_becomes_claimable_pool_with_named_outcomes() -> None:
    payload = pool_interview(claim=False)
    task = payload["interview"]["operations"][2]["value"]["human_tasks"][0]
    task["assignment"] = {"mode": "designated", "scope": {"role_ids": [str(ROLE)]}}
    task["actions"] = [{"action": "approve", "actor": "candidate"}]
    normalized = normalize_response_payload(payload)
    assert normalized != payload and task["assignment"]["mode"] == "designated"
    result = normalized["interview"]["operations"][2]["value"]["human_tasks"][0]
    assert result["assignment"] == {
        "mode": "pool",
        "user_ids": [],
        "scope": {"role_ids": [str(ROLE)]},
    }
    assert result["actions"] == [
        {"action": "claim", "actor": "candidate"},
        {"action": "approve", "actor": "assignee", "outcome": "approve"},
    ]
    assert normalize_response_payload(normalized) == normalized
    assert str(ROLE) in json.dumps(normalized) and 'user_ids": ["' not in json.dumps(normalized)


@pytest.mark.parametrize("mode", ["any_one", "multi_person"])
def test_role_scoped_group_without_humans_becomes_claimable_pool(mode: str) -> None:
    payload = pool_interview()
    task = payload["interview"]["operations"][2]["value"]["human_tasks"][0]
    task["assignment"]["mode"] = mode
    normalized = normalize_response_payload(payload)
    result = normalized["interview"]["operations"][2]["value"]["human_tasks"][0]
    assert result["assignment"]["mode"] == "pool"
    assert result["assignment"]["scope"] == {"role_ids": [str(ROLE)]}
    assert result["actions"][0] == {"action": "claim", "actor": "candidate"}
    assert normalize_response_payload(normalized) == normalized
    modeling = service()
    proposal = modeling.propose(
        draft(modeling),
        1,
        interview_of(payload),
        actor_id=uuid4(),
        trace_id=uuid4(),
        normalize=True,
    )
    assert draft_problem(proposal.proposed) is None


def test_group_assignment_without_people_or_role_is_not_invented() -> None:
    payload = pool_interview()
    task = payload["interview"]["operations"][2]["value"]["human_tasks"][0]
    task["assignment"] = {"mode": "any_one", "user_ids": []}
    rejected = parse_analyst_output(json.dumps(payload))
    assert isinstance(rejected, AnalystContentRejection) and rejected.code == "schema"
    assert "explicit Humans" in rejected.problems[0].message


def test_unmapped_transfer_exit_is_removed_without_adding_a_route() -> None:
    payload = pool_interview()
    workflow = payload["interview"]["operations"][1]["value"]
    before = set(re.findall(r'id="(f\d+)"', workflow["bpmn_xml"]))
    workflow["bpmn_xml"] = workflow["bpmn_xml"].replace(
        "</process>",
        '<userTask id="transfer" name="Transfer"/><endEvent id="cancelled" name="Cancelled"/>'
        '<sequenceFlow id="f3" sourceRef="review" targetRef="transfer"/>'
        '<sequenceFlow id="f4" sourceRef="transfer" targetRef="cancelled"/></process>',
    )
    workflow["nodes"].extend(
        [
            {"id": "transfer", "name": "Transfer", "kind": "human_task"},
            {"id": "cancelled", "name": "Cancelled", "kind": "end"},
        ]
    )
    task = payload["interview"]["operations"][2]["value"]["human_tasks"][0]
    task["actions"][1]["target_node_id"] = "end"
    task["actions"].append(
        {
            "action": "transfer",
            "actor": "assignee",
            "target_scope": {"role_ids": [str(ROLE)]},
        }
    )
    modeling = service()
    proposal = modeling.propose(
        draft(modeling),
        1,
        interview_of(payload),
        actor_id=uuid4(),
        trace_id=uuid4(),
        normalize=True,
    )
    candidate = proposal.proposed
    assert candidate.workflow is not None
    assert {node.id for node in candidate.workflow.nodes} == {"start", "review", "end"}
    assert "f3" not in candidate.workflow.bpmn_xml and "transfer" not in candidate.workflow.bpmn_xml
    after = set(re.findall(r'id="(f\d+)"', candidate.workflow.bpmn_xml))
    assert after <= before | {"f1", "f2"}
    assert "f3" not in after and "f4" not in after
    assert draft_problem(candidate) is None


def test_unresolvable_assignment_is_never_invented() -> None:
    payload = pool_interview()
    task = payload["interview"]["operations"][2]["value"]["human_tasks"][0]
    task["assignment"] = {"mode": "designated", "user_ids": []}
    rejected = parse_analyst_output(json.dumps(payload))
    assert isinstance(rejected, AnalystContentRejection) and rejected.code == "schema"
    assert [p.path for p in rejected.problems] == [
        "interview.interview.operations[2].set_runtime_definition.value.human_tasks[0].assignment"
    ]
    assert "exactly one Human" in rejected.problems[0].message


def test_applicant_task_keeps_applicant_actor_and_gets_default_completion() -> None:
    payload = pool_interview()
    task = payload["interview"]["operations"][2]["value"]["human_tasks"][0]
    task["assignment"] = {"mode": "designated", "user_ids": [], "applicant": True}
    task["actions"] = []
    interview = interview_of(payload)
    operation = interview.operations[2]
    assert isinstance(operation, SetRuntimeDefinition)
    runtime = operation.value
    assert runtime.human_tasks[0].actions[0].model_dump(exclude_none=True) == {
        "action": "submit",
        "actor": "applicant",
        "outcome": "submit",
        "confirmation": True,
    }


@pytest.mark.parametrize("text", ["not json", '{"kind":"questions","questions":[]}'])
def test_rejection_carries_structure_only(text: str) -> None:
    rejected = parse_analyst_output(text)
    assert isinstance(rejected, AnalystContentRejection)
    dumped = json.dumps(rejected.model_dump(mode="json"))
    assert "not json" not in dumped
    assert rejected.code == ("invalid_json" if text == "not json" else "schema")


def test_rejection_messages_never_echo_model_tags_or_unparsed_values() -> None:
    marker = "zz_model_marker_7f3"
    payload = pool_interview()
    payload["interview"]["operations"][0]["kind"] = marker
    task = payload["interview"]["operations"][2]["value"]["human_tasks"][0]
    task["assignment"]["scope"]["role_ids"] = [marker]
    rejected = parse_analyst_output(json.dumps(payload))
    assert isinstance(rejected, AnalystContentRejection)
    assert {problem.type for problem in rejected.problems} >= {"union_tag_invalid", "uuid_parsing"}
    assert marker not in json.dumps(rejected.model_dump(mode="json"))


def test_owned_bpmn_strips_flow_conditions_and_pins_timer_literal() -> None:
    xml = (
        f'<definitions xmlns="{BPMN}" xmlns:x="urn:x"><process id="p">'
        '<startEvent id="s" x:form="a"/><intermediateCatchEvent id="t">'
        "<timerEventDefinition><timeDuration>P7D</timeDuration></timerEventDefinition>"
        '</intermediateCatchEvent><endEvent id="e"><documentation>d</documentation></endEvent>'
        '<sequenceFlow id="f1" sourceRef="s" targetRef="t"><conditionExpression>${a}'
        '</conditionExpression></sequenceFlow><sequenceFlow id="f2" sourceRef="t" targetRef="e"/>'
        "</process></definitions>"
    )
    owned = owned_bpmn(xml, {"t": 604800})
    assert "conditionExpression" not in owned and "documentation" not in owned
    assert "urn:x" not in owned.split("<", 2)[2] and "PT604800S" in owned
    assert owned_bpmn(owned, {"t": 604800}) == owned
    clean = (
        f'<definitions xmlns="{BPMN}"><process id="p"><startEvent id="s"/></process></definitions>'
    )
    assert owned_bpmn(clean) == clean


def test_propose_normalizes_compile_only_shapes_and_derives_role_need() -> None:
    modeling = service()
    business = draft(modeling)
    payload = pool_interview(claim=False, condition=True)
    proposal = modeling.propose(
        business, 1, interview_of(payload), actor_id=uuid4(), trace_id=uuid4(), normalize=True
    )
    candidate = proposal.proposed
    assert (
        candidate.workflow is not None and "conditionExpression" not in candidate.workflow.bpmn_xml
    )
    review = next(n for n in candidate.workflow.nodes if n.id == "review")
    assert review.role_need == "由业务角色「值班审批人」处理"
    assert [r.kind for r in candidate.requirements] == [ResourceKind.ROLE]
    assert draft_problem(candidate) is None


def test_propose_rejects_draft_that_cannot_compile_with_problem_detail() -> None:
    modeling = service()
    business = draft(modeling)
    payload = pool_interview()
    payload["interview"]["operations"][2]["value"]["human_tasks"][0]["actions"] = [
        {"action": "claim", "actor": "candidate"},
        {"action": "complete", "actor": "applicant", "outcome": "done"},
    ]
    with pytest.raises(ModelingError, match="^proposal_not_executable$") as rejected:
        modeling.propose(
            business, 1, interview_of(payload), actor_id=uuid4(), trace_id=uuid4(), normalize=True
        )
    assert [(p.path, p.message) for p in rejected.value.problems] == [
        ("workflow", "explicit handling completion required")
    ]


def test_readiness_test_ready_implies_shared_compile_rules() -> None:
    modeling = service()
    business = draft(modeling)
    proposal = modeling.propose(
        business,
        1,
        interview_of(pool_interview()),
        actor_id=uuid4(),
        trace_id=uuid4(),
        normalize=True,
    )
    blueprint = proposal.proposed
    resolver = ResourceResolver(StaticResourceCatalog(()))
    facts = {f.key: f for f in evaluate(blueprint, resolver).facts}
    assert facts["workflow/executable"].state == "Confirmed"
    data = blueprint.model_dump(mode="json")
    data["runtime_definition"]["human_tasks"][0]["actions"] = [
        {"action": "complete", "actor": "assignee", "outcome": "done"}
    ]
    broken = Blueprint.model_validate(data)
    readiness = evaluate(broken, resolver)
    executable = next(f for f in readiness.facts if f.key == "workflow/executable")
    assert executable.state == "Conflict" and executable.detail == "pool requires explicit claim"
    assert not readiness.test_ready and not readiness.design_ready
    with pytest.raises(ValueError, match="pool requires explicit claim"):
        compile_workflow(broken, "parity")


def test_reused_workflow_revision_is_bumped_not_rejected() -> None:
    modeling = service()
    business = draft(modeling)
    first = modeling.propose(
        business,
        1,
        interview_of(pool_interview()),
        actor_id=uuid4(),
        trace_id=uuid4(),
        normalize=True,
    ).proposed
    changed = first.model_dump(mode="json")
    changed["runtime_definition"]["human_tasks"][0]["forbid_self_approval"] = True
    candidate = Blueprint.model_validate(changed)
    bumped = next_artifact_revision(candidate, (first,))
    assert bumped.workflow is not None and bumped.workflow.revision == 2
    assert next_artifact_revision(first, (first,)) == first


def test_executable_check_reports_deploy_rules_for_current_draft() -> None:
    modeling = service()
    business = draft(modeling)
    check = modeling.executable_check(business)
    assert not check.executable and check.problem == "explicit runtime definition required"


def test_executable_check_is_an_authorized_business_read_route() -> None:
    path = f"/v1/businesses/{uuid4()}/executable-check"
    assert http._route("GET", path, b"").operation is None
    assert http._route("POST", path, b"").operation == Operation("unknown", "unknown")


def test_context_catalog_and_guidance_are_optional_and_hash_neutral_when_absent() -> None:
    blueprint = Blueprint(metadata=Metadata(name="Synthetic", purpose="Hash"))
    message = AnalystMessage(
        id=uuid4(),
        conversation_id=uuid4(),
        turn_id=uuid4(),
        owner_id=uuid4(),
        role="user",
        text="Synthetic",
        created_at=datetime.now(UTC),
    )
    base = ProviderAnalystContext(
        business_id=uuid4(),
        business_revision=1,
        authoritative_draft=blueprint,
        message=message,
        conversation_history=(message,),
    )
    assert {"role_catalog", "modeling_guidance"}.isdisjoint(base.model_dump(mode="json"))
    with_catalog = ProviderAnalystContext.model_validate(
        {
            **base.model_dump(mode="json"),
            "role_catalog": [{"resource_id": str(ROLE), "version": "1", "name": "值班审批人"}],
            "modeling_guidance": {"rules": list(ANALYST_GUIDANCE_RULES)},
        }
    )
    restored = ProviderAnalystContext.model_validate(with_catalog.model_dump(mode="json"))
    assert restored == with_catalog and restored.role_catalog is not None
    assert restored.modeling_guidance is not None
    assert restored.modeling_guidance.version == "analyst-modeling-guidance/1"


def test_current_modeling_guidance_version_is_v2() -> None:
    """Keep the historical test ID while checking the explicitly selected current writer."""
    assert ANALYST_GUIDANCE_VERSION == "analyst-modeling-guidance/10"


def test_modeling_guidance_requires_statuses_and_only_start_fields() -> None:
    assert (
        "Define the Business statuses: at least one, exactly one initial. "
        "TEST readiness requires a status model."
    ) in ANALYST_GUIDANCE_RULES
    # Keep the historical test ID; F10B now requires fields at their responsible phase.
    phase = ANALYST_GUIDANCE_RULES[15]
    for clause in (
        "When a field must be supplied by a later human task, set required: true",
        "include its ID in that task's editable_field_ids",
        "At start, require only required fields that no human task lists in editable_field_ids",
        "fields editable by any human task may be absent at start",
        "After merging stored and submitted values, submit, approve and complete require only",
        "the current task's required editable fields",
        "reject and return require only the start-required fields",
        "exempting fields assigned to any human task",
        "claim imposes no required-field check",
        "Other actions retain their existing required-field behavior",
        "Optional fields remain optional",
        "type, range, source and node-editability checks still apply",
    ):
        assert clause in phase
    assert all("A field first filled by a later task stays required: false." not in rule
               for rule in ANALYST_GUIDANCE_RULES)
    assert all("If statuses exist" not in rule for rule in ANALYST_GUIDANCE_RULES)
    assert len(ANALYST_GUIDANCE_RULES) == 26
    assert "Transfer, delegate, withdraw and cancel are actions" in ANALYST_GUIDANCE_RULES[-7]
    assert "uses pool mode" in ANALYST_GUIDANCE_RULES[-6]
    assert "do not name one in the question" in ANALYST_GUIDANCE_RULES[-5]
    assert "at most once" in ANALYST_GUIDANCE_RULES[-4]
    assert "target_scope" in ANALYST_GUIDANCE_RULES[-3]
    time_limit = ANALYST_GUIDANCE_RULES[-2]
    assert "time_limit" in time_limit and "never invented" in time_limit
    visibility = ANALYST_GUIDANCE_RULES[-1]
    assert "editable_field_ids" in visibility and "restricted: true" in visibility
    assert "summary_field_ids" in visibility


def test_current_modeling_guidance_round_trips() -> None:
    guidance = ModelingGuidance(
        version=ANALYST_GUIDANCE_VERSION, rules=ANALYST_GUIDANCE_RULES
    )
    assert ModelingGuidance.model_validate(guidance.model_dump(mode="json")) == guidance


def test_existing_v1_modeling_guidance_remains_readable() -> None:
    saved = {
        "version": "analyst-modeling-guidance/1",
        "rules": [
            "Fields use stable UUIDs; ui_fields reference existing field ids. "
            "If statuses exist, exactly one is initial."
        ],
    }
    restored = ModelingGuidance.model_validate(saved)
    assert restored.model_dump(mode="json") == saved


def test_unknown_modeling_guidance_version_is_rejected() -> None:
    with pytest.raises(ValidationError, match="version"):
        ModelingGuidance.model_validate(
            {"version": "analyst-modeling-guidance/11", "rules": list(ANALYST_GUIDANCE_RULES)}
        )


def test_provider_context_records_current_modeling_guidance_version() -> None:
    case = IntegrationCase()
    conversation, turn = case.start_turn()
    provider = ProviderAnalystService(case.analyst.service, case.ledger)
    context = provider.context(conversation, turn.id)
    assert context.modeling_guidance is not None
    assert context.modeling_guidance.version == "analyst-modeling-guidance/10"
    assert context.modeling_guidance.rules == ANALYST_GUIDANCE_RULES


@pytest.mark.parametrize("normalize", [False, True])
def test_proposal_retains_source_interview_and_confirms_computed_blueprint(normalize: bool) -> None:
    modeling = service()
    business = draft(modeling)
    source = interview_of(pool_interview(claim=False, condition=normalize))
    canonical = source.model_dump_json()
    original = modeling.get(business)
    proposal = modeling.propose(
        business, 1, source, actor_id=uuid4(), trace_id=uuid4(), normalize=normalize
    )
    assert proposal.interview.model_dump_json() == canonical
    assert source.model_dump_json() == canonical
    assert modeling.get(business) == original
    assert modeling.get_proposal(business, proposal.id).interview == source
    assert proposal.proposed.workflow is not None
    review = next(node for node in proposal.proposed.workflow.nodes if node.id == "review")
    assert review.role_need == ("由业务角色「值班审批人」处理" if normalize else None)
    assert "conditionExpression" not in proposal.proposed.workflow.bpmn_xml
    confirmed = modeling.confirm(
        business, proposal.id, 1, actor_id=uuid4(), trace_id=uuid4()
    )
    assert confirmed.revision == 2
    assert confirmed.blueprint.workflow == proposal.proposed.workflow
    assert confirmed.blueprint.fields == proposal.proposed.fields
    assert confirmed.blueprint.runtime_definition == proposal.proposed.runtime_definition
    assert modeling.get_proposal(business, proposal.id).interview.model_dump_json() == canonical


def test_current_guidance_assigns_people_departments_and_leaders_never_roles() -> None:
    text = " ".join(ANALYST_GUIDANCE_RULES)
    for expected in (
        "directory_catalog",
        '"kind":"org_unit"',
        '"kind":"unit_leader"',
        "never use role_ids",
    ):
        assert expected.lower() in text.lower()
    assert "role_catalog" not in text
