from typing import Any
from uuid import UUID, uuid4

import pytest
from runtime_aggregation_fixtures import aggregation_scenario
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_runtime_aggregation import observe_synthetic_engine
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.authorization.domain import PermissionDomain
from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.runtime.tasks import TaskObservation

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.mark.parametrize("mode", ["designated", "rule_based"])
def test_restored_eligible_human_resolves_same_occurrence_without_losing_intervention(
    runtime_database: str,
    mode: str,
) -> None:
    def configure(data: dict[str, Any], role: UUID) -> None:
        if mode == "rule_based":
            node = data["runtime_definition"]["human_tasks"][0]
            human = node["assignment"]["user_ids"][0]
            rule = str(uuid4())
            data["rules"] = [
                {
                    "id": rule,
                    "name": "Current evidence",
                    "group": "assignment",
                    "conditions": [{"field_id": data["fields"][0]["id"], "operator": "present"}],
                    "decision": "select",
                }
            ]
            node["assignment"] = {
                "mode": "rule_based",
                "user_ids": [],
                "selections": [{"rule_id": rule, "user_id": human}],
            }

    scenario = aggregation_scenario(runtime_database, mode, configure_extra=configure)
    identities = IdentityService(PostgresIdentityRepository(runtime_database))
    human = scenario.humans[0]
    identities.set_platform_user_status(human, LifecycleStatus.DISABLED)
    task = observe_synthetic_engine(
        scenario, fields={str(scenario.version.blueprint.fields[0].id): "verified"}
    )
    assert task.state == "intervention_required" and not task.participants
    service = scenario.actions.human
    observation = TaskObservation(
        engine_task_id=task.engine_task_id,
        node_id=task.node_id,
        process_instance_id="process",
        definition_id="definition",
    )
    before = service.runtime.events(task.instance_id)
    assert service.observe(task.instance_id, observation, trace_id=uuid4()) == task
    assert service.runtime.events(task.instance_id) == before
    identities.set_platform_user_status(human, LifecycleStatus.ENABLED)
    resolved = service.observe(task.instance_id, observation, trace_id=uuid4())
    assert resolved.id == task.id and resolved.engine_task_id == task.engine_task_id
    assert resolved.state == "assigned" and resolved.error_code is None
    assert resolved.revision == task.revision + 1 and resolved.participants[0].user_id == human
    after = service.runtime.events(task.instance_id)
    assert set(e.id for e in before) <= set(e.id for e in after)
    assert len([e for e in after if e.event_type == "task.created"]) == 1
    assert any(e.event_type == "intervention.resolved" for e in after)
    assert any(e.event_type == "task.assigned" for e in after)
    assert service.observe(task.instance_id, observation, trace_id=uuid4()) == resolved
    assert service.runtime.events(task.instance_id) == after


def test_restoring_identity_does_not_restore_revoked_action_authority(
    runtime_database: str,
) -> None:
    scenario = aggregation_scenario(runtime_database, "designated")
    identities = IdentityService(PostgresIdentityRepository(runtime_database))
    human = scenario.humans[0]
    identities.set_platform_user_status(human, LifecycleStatus.DISABLED)
    task = observe_synthetic_engine(scenario)
    access = scenario.authorization.repository
    role = next(
        p.role_id for p in access.policy_snapshot().policies if p.resource_type == "human_task"
    )
    access.replace_role_policies(
        PermissionDomain.BUSINESS,
        role,
        (),
        expected_version=access.policy_state()[0],
        actor_id=scenario.applicant,
    )
    identities.set_platform_user_status(human, LifecycleStatus.ENABLED)
    assert (
        scenario.actions.human.observe(
            task.instance_id,
            TaskObservation(
                engine_task_id=task.engine_task_id,
                node_id=task.node_id,
                process_instance_id="process",
                definition_id="definition",
            ),
            trace_id=uuid4(),
        )
        == task
    )
    assert not scenario.actions.human.tasks.task(task.id).participants


@pytest.mark.parametrize("value", [None, "unverified", "verified"])
def test_node_precondition_is_required_before_assigning_work(
    runtime_database: str,
    value: str | None,
) -> None:
    def configure(data: dict[str, Any], role: UUID) -> None:
        rule_id = str(uuid4())
        data["rules"] = [
            {
                "id": rule_id,
                "name": "Required evidence",
                "group": "validation",
                "conditions": [
                    {"field_id": data["fields"][0]["id"], "operator": "eq", "value": "verified"}
                ],
                "decision": "eligible",
            }
        ]
        next(node for node in data["workflow"]["nodes"] if node["id"] == "review")[
            "precondition_rule_id"
        ] = rule_id

    scenario = aggregation_scenario(runtime_database, "designated", configure_extra=configure)
    task = observe_synthetic_engine(
        scenario, fields={str(scenario.version.blueprint.fields[0].id): value}
    )
    if value == "verified":
        assert task.state == "assigned" and task.error_code is None
        assert task.participants[0].user_id == scenario.humans[0]
    else:
        assert task.state == "intervention_required" and not task.participants
        assert task.error_code == (
            "node_precondition_unresolved" if value is None else "node_precondition_not_satisfied"
        )
