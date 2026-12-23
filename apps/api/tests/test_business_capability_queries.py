from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from publication_fixtures import publication_scenario
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_runtime_dispatch import ExternalEngine
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.capability_queries import BusinessCapabilityQueries, QueryInput
from agent_platform_api.authorization.domain import DataScope, PermissionDomain
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import Blueprint
from agent_platform_api.persistence.publication_repository import PostgresPublicationRepository
from agent_platform_api.persistence.role_repository import PostgresBusinessRoleRepository
from agent_platform_api.role.service import BusinessRoleService
from agent_platform_api.runtime.dispatch import RuntimeDispatcher
from agent_platform_api.runtime.domain import BusinessStart
from agent_platform_api.runtime.query_models import (
    InstanceDetail,
    InstancePage,
    ReturnInfo,
    ReturnItem,
    TaskInteraction,
)
from agent_platform_api.runtime.service import RuntimeService
from agent_platform_api.runtime.tasks import TaskObservation

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.mark.parametrize("problem", ["input", "collection_output"])
def test_query_cannot_publish_silently_ignored_contract_fields(
    publication_database: str, problem: str
) -> None:
    with pytest.raises(ValueError, match="query_field_mapping_required"):
        publication_scenario(
            publication_database,
            unmapped_input=problem == "input",
            collection_fields=problem == "collection_output",
        )


def test_published_query_rechecks_current_authority_and_disable(publication_database: str) -> None:
    scenario = publication_scenario(publication_database)
    service, testing = scenario.services.publications, scenario.services.testing
    testing.query(scenario.candidate.id, subject=scenario.subject, trace_id=uuid4())
    publication = service.publish(scenario.candidate.id, subject=scenario.subject, trace_id=uuid4())
    runtime = BusinessCapabilityQueries(service, testing.queries, testing.authorization)
    result = runtime.query(publication.id, QueryInput(), subject=scenario.subject, trace_id=uuid4())
    assert isinstance(result, InstancePage) and result.items == ()
    with pytest.raises(AccessDeniedError):
        runtime.query(publication.id, QueryInput(), subject=scenario.other, trace_id=uuid4())
    with pytest.raises(ValueError, match="query_target_mismatch"):
        runtime.query(
            publication.id,
            QueryInput(target_id=uuid4()),
            subject=scenario.subject,
            trace_id=uuid4(),
        )
    service.disable(publication.id, subject=scenario.subject, trace_id=uuid4())
    with pytest.raises(ValueError, match="publication_disabled"):
        runtime.query(publication.id, QueryInput(), subject=scenario.subject, trace_id=uuid4())


@pytest.mark.parametrize("operation", ["instance", "task"])
@pytest.mark.parametrize("scope", [DataScope.ALL, DataScope.SELF_OWNED])
def test_exact_target_query_uses_s3_facts_and_rejects_another_version(
    publication_database: str, operation: str, scope: DataScope
) -> None:
    scenario = publication_scenario(publication_database, operation=operation, scope=scope)
    service, testing = scenario.services.publications, scenario.services.testing
    human = testing.queries.human
    runtime = RuntimeService(human.runtime, human.versions)
    deployed = runtime.deploy(
        scenario.version.business_id,
        scenario.version.id,
        actor_id=scenario.subject.id,
        key="deploy",
        trace_id=uuid4(),
    )
    external = ExternalEngine(human.runtime.deployment(deployed.target_id).process_key)
    dispatcher = RuntimeDispatcher(human.runtime, external, human.authorization)
    assert dispatcher.dispatch(deployed.id).state == "succeeded"
    field_id = str(scenario.version.blueprint.fields[0].id)
    applicant = scenario.subject
    if operation == "task":
        # Distinct applicant preserves the existing modeled self-approval restriction.
        BusinessRoleService(PostgresBusinessRoleRepository(publication_database)).assign_user(
            scenario.role_id, scenario.other.id
        )
        applicant = scenario.other
    started = runtime.start(
        BusinessStart(
            deployment_id=deployed.target_id,
            source="admin_test",
            idempotency_key="start",
            fields={field_id: "Visible test input"},
        ),
        actor_id=applicant.id,
        trace_id=uuid4(),
    )
    assert dispatcher.dispatch(started.id).state == "succeeded"
    instance = human.runtime.instance(started.target_id)
    target = instance.id
    if operation == "task":
        task = human.observe(
            instance.id,
            TaskObservation(
                engine_task_id="task",
                process_instance_id="process-1",
                definition_id="definition-1",
                node_id="review",
            ),
            trace_id=uuid4(),
        )
        assert task.state == "assigned" and task.participants[0].user_id == scenario.subject.id
        target = task.id
    request = QueryInput(target_id=target)
    tested = testing.query(
        scenario.candidate.id, request, subject=scenario.subject, trace_id=uuid4()
    )
    assert tested.state == "passed"
    stored = PostgresPublicationRepository(publication_database).query_execution(
        tested.execution_ref
    )
    assert (
        stored.candidate_id == scenario.candidate.id and stored.digest == scenario.candidate.digest
    )
    assert stored.input == request
    assert isinstance(stored.result, (InstanceDetail, TaskInteraction))
    assert stored.result.summary.id == instance.id
    published = service.publish(scenario.candidate.id, subject=scenario.subject, trace_id=uuid4())
    queries = BusinessCapabilityQueries(service, testing.queries, testing.authorization)
    result = queries.query(published.id, request, subject=scenario.subject, trace_id=uuid4())
    assert isinstance(result, (InstanceDetail, TaskInteraction))
    assert result.summary.id == instance.id
    assert result.summary.version_id == scenario.version.id
    assert tuple(str(field.id) for field in result.fields) == (field_id,)
    assert result.fields[0].value == "Visible test input"
    assert len(testing.queries.instance_detail(instance.id, scenario.subject).fields) == 2
    if isinstance(result, TaskInteraction):
        # why the task came back is another handler's free text: it never goes with the result
        read = testing.queries.interaction
        reason = ReturnInfo(
            node_id="approve",
            node_name="审批",
            action="reject",
            items=(ReturnItem(comment="利率太少", at=datetime.now(UTC)),),
        )
        testing.queries.interaction = lambda *a: read(*a).model_copy(  # type: ignore[method-assign]
            update={"returned": reason}
        )
        again = queries.query(published.id, request, subject=scenario.subject, trace_id=uuid4())
        assert isinstance(again, TaskInteraction) and again.returned is None
        assert again.model_dump(mode="json").keys() == result.model_dump(mode="json").keys()
        testing.queries.interaction = read  # type: ignore[method-assign]
    original = tuple(
        p
        for p in scenario.access.policy_snapshot().policies
        if p.domain is PermissionDomain.BUSINESS and p.role_id == scenario.role_id
    )
    scenario.access.replace_role_policies(
        PermissionDomain.BUSINESS,
        scenario.role_id,
        tuple(replace(p, id=uuid4()) for p in original if p.resource_type == "business_capability"),
        expected_version=scenario.access.policy_snapshot().version,
        actor_id=scenario.subject.id,
    )
    with pytest.raises(AccessDeniedError):
        queries.query(published.id, request, subject=scenario.subject, trace_id=uuid4())
    scenario.access.replace_role_policies(
        PermissionDomain.BUSINESS,
        scenario.role_id,
        tuple(replace(p, id=uuid4()) for p in original),
        expected_version=scenario.access.policy_snapshot().version,
        actor_id=scenario.subject.id,
    )
    if scope is DataScope.SELF_OWNED and operation == "instance":
        BusinessRoleService(PostgresBusinessRoleRepository(publication_database)).assign_user(
            scenario.role_id, scenario.other.id
        )
        assert (
            testing.queries.instance_detail(instance.id, scenario.other).summary.id == instance.id
        )
        with pytest.raises(AccessDeniedError):
            queries.query(published.id, request, subject=scenario.other, trace_id=uuid4())
    draft = service.modeling.get(scenario.version.business_id)
    changed = Blueprint.model_validate(
        {
            **draft.blueprint.model_dump(mode="json"),
            "metadata": {"name": "New revision", "purpose": "Exact target check"},
        }
    )
    draft = service.modeling.save(
        draft.id, draft.revision, changed, actor_id=scenario.subject.id, trace_id=uuid4()
    )
    new_version = service.modeling.freeze(
        draft.id, draft.revision, actor_id=scenario.subject.id, trace_id=uuid4()
    )
    other = service.prepare(
        scenario.candidate.mapping.model_copy(update={"business_version_id": new_version.id}),
        subject=scenario.subject,
        trace_id=uuid4(),
    )
    with pytest.raises(ValueError, match="query_target_mismatch"):
        testing.query(other.id, request, subject=scenario.subject, trace_id=uuid4())
    assert service.repository.passing_test(other.id, other.digest) is None
    assert human.runtime.instance(instance.id) == instance
