"""A workflow and its runtime definition form one unconfirmed modeling proposal."""

from uuid import uuid4

import pytest
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_runtime_blueprint_contract import runtime_blueprint_payload

from agent_platform_api.business.domain import Blueprint, Metadata, RuntimeDefinition
from agent_platform_api.business.errors import ModelingError
from agent_platform_api.business.proposals import Interview
from agent_platform_api.business.service import ModelingService
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_runtime_definition_and_workflow_are_proposed_together_then_human_confirmed(
    modeling_database: str,  # noqa: F811
) -> None:
    actor = IdentityService(PostgresIdentityRepository(modeling_database)).create_platform_user()
    service = ModelingService(PostgresBusinessRepository(modeling_database))
    initial = service.create(
        Blueprint(
            schema_version="4",
            metadata=Metadata(name="A discovered process", purpose="Model the discovered facts"),
            runtime_definition=RuntimeDefinition(),
        ),
        actor_id=actor.id,
        trace_id=uuid4(),
    )
    payload = runtime_blueprint_payload()
    interview = Interview.model_validate(
        {
            "statement": "Propose these discovered workflow and interaction facts together",
            "operations": [
                {"kind": "set_workflow", "value": payload["workflow"]},
                {
                    "kind": "set_data_schema",
                    "fields": payload["fields"],
                    "ui_fields": payload["ui_fields"],
                },
                {
                    "kind": "set_status_model",
                    "statuses": payload["statuses"],
                    "transitions": payload["transitions"],
                },
                {"kind": "set_runtime_definition", "value": payload["runtime_definition"]},
            ],
        }
    )
    proposal = service.propose(initial.id, 1, interview, actor_id=actor.id, trace_id=uuid4())
    assert proposal.status == "pending"
    assert {"workflow", "runtime_definition"} <= {item.section for item in proposal.diff}
    assert proposal.proposed.runtime_definition is not None
    assert proposal.proposed.runtime_definition.human_tasks[0].node_id == "review"
    assert service.get(initial.id) == initial
    assert service.versions(initial.id) == ()
    confirmed = service.confirm(initial.id, proposal.id, 1, actor_id=actor.id, trace_id=uuid4())
    assert confirmed.revision == 2 and confirmed.blueprint.schema_version == "4"
    assert confirmed.blueprint.runtime_definition == proposal.proposed.runtime_definition
    assert service.get_proposal(initial.id, proposal.id).status == "confirmed"
    assert service.history(initial.id)[0].blueprint == initial.blueprint
    assert service.versions(initial.id) == ()


@pytest.mark.parametrize("problem", ["missing_runtime", "wrong_node", "legacy_v1"])
def test_interview_does_not_bypass_runtime_consistency_or_upgrade_legacy_drafts(
    modeling_database: str,
    problem: str,  # noqa: F811
) -> None:
    actor = IdentityService(PostgresIdentityRepository(modeling_database)).create_platform_user()
    service = ModelingService(PostgresBusinessRepository(modeling_database))
    metadata = Metadata(name="Retained facts", purpose="No implicit schema upgrade")
    initial = service.create(
        Blueprint(metadata=metadata)
        if problem == "legacy_v1"
        else Blueprint(
            schema_version="4", metadata=metadata, runtime_definition=RuntimeDefinition()
        ),
        actor_id=actor.id,
        trace_id=uuid4(),
    )
    payload = runtime_blueprint_payload()
    if problem == "wrong_node":
        payload["runtime_definition"]["human_tasks"][0]["node_id"] = "not_in_workflow"
    operations = [
        {"kind": "set_workflow", "value": payload["workflow"]},
        {"kind": "set_data_schema", "fields": payload["fields"], "ui_fields": payload["ui_fields"]},
        {
            "kind": "set_status_model",
            "statuses": payload["statuses"],
            "transitions": payload["transitions"],
        },
    ]
    if problem != "missing_runtime":
        operations.append(
            {"kind": "set_runtime_definition", "value": payload["runtime_definition"]}
        )
    interview = Interview.model_validate(
        {"statement": "Unconfirmed facts", "operations": operations}
    )
    with pytest.raises(ModelingError, match="invalid_proposal"):
        service.propose(initial.id, 1, interview, actor_id=actor.id, trace_id=uuid4())
    assert service.get(initial.id) == initial
    assert service.proposals(initial.id) == ()
    assert len(service.history(initial.id)) == 1
    assert service.versions(initial.id) == ()
