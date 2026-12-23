"""Confirmed Conversation task actions use the original My Work command and task."""

from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from starlette.types import Receive, Scope, Send
from test_access_http import SyntheticVerifier, access_request, bearer
from test_access_postgres import DSN
from test_conversation_task_action_confirmation import TaskActionScenario
from test_conversation_task_action_confirmation import (
    action_confirmation_database as action_confirmation_database,
)
from test_conversation_task_action_confirmation import (
    action_execution_database as action_execution_database,
)
from test_conversation_task_action_confirmation import agent_database as agent_database
from test_conversation_task_action_confirmation import (
    conversation_database as conversation_database,
)
from test_conversation_task_action_confirmation import database as database
from test_conversation_task_action_confirmation import entry_database as entry_database
from test_conversation_task_action_confirmation import modeling_database as modeling_database
from test_conversation_task_action_confirmation import publication_database as publication_database
from test_conversation_task_action_confirmation import routing_database as routing_database
from test_conversation_task_action_confirmation import runtime_database as runtime_database
from test_conversation_task_action_confirmation import task_action_database as task_action_database
from test_conversation_task_action_confirmation import task_action_scenario as task_action_scenario
from test_conversation_task_action_confirmation import turn_database as turn_database
from test_runtime_task_effects import Record, TaskEngine

from agent_platform_api.agent.action_confirmation_domain import (
    ActionConfirmationRequest,
    ActionOffer,
    ConfirmedActionInvocation,
    TaskActionPreparation,
)
from agent_platform_api.agent.action_confirmations import ConversationActions
from agent_platform_api.agent.action_execution import ConversationActionExecution
from agent_platform_api.agent.action_projection import TaskTarget
from agent_platform_api.agent.capability_queries import BusinessCapabilityQueries
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.gateway_authentication import VerifiedForward
from agent_platform_api.agent.invocations import AgentInvocationService
from agent_platform_api.agent.operations import ConversationOperationRecovery, RetainedAction
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import PermissionDomain, Subject
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.main import create_app
from agent_platform_api.persistence.action_confirmation_repository import (
    PostgresActionConfirmationRepository,
)
from agent_platform_api.persistence.action_execution_repository import (
    PostgresActionExecutionRepository,
)
from agent_platform_api.persistence.agent_invocation_migrations import (
    AgentInvocationMigrationRunner,
)
from agent_platform_api.persistence.agent_invocation_repository import (
    PostgresAgentInvocationRepository,
)
from agent_platform_api.persistence.conversation_operations_repository import (
    PostgresConversationOperationsRepository,
)
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.role_repository import PostgresPlatformRoleRepository
from agent_platform_api.role.service import PlatformRoleService
from agent_platform_api.runtime.admission import DispatchAdmission
from agent_platform_api.runtime.query_models import ReturnInfo, ReturnItem, TaskInteraction
from agent_platform_api.runtime.task_dispatch import TaskDispatcher

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def confirmed_task(
    scenario: TaskActionScenario,
) -> tuple[ConversationActions, ActionOffer, ConfirmedActionInvocation]:
    confirmations = ConversationActions(
        PostgresActionConfirmationRepository(scenario.dsn), scenario.routing, scenario.projection
    )
    scenario.routing.run(scenario.turn.id)
    offer = confirmations.prepare(
        scenario.conversation.id,
        scenario.turn.id,
        TaskActionPreparation(
            publication_id=scenario.publication_id,
            target=TaskTarget(task_id=scenario.task.id),
            expected_task_revision=scenario.task.revision,
            fields={str(scenario.source.version.blueprint.fields[0].id): "Confirmed task input"},
            comment="Human explicitly reviewed the task",
            expected_conversation_revision=scenario.conversation.revision,
            idempotency_key="task-confirmed-offer",
        ),
        subject=scenario.source.subject,
        trace_id=uuid4(),
    )
    invocation = confirmations.confirm(
        offer.id,
        ActionConfirmationRequest(
            offer_hash=offer.integrity_hash,
            expected_conversation_revision=scenario.conversation.revision,
            confirmed=True,
            idempotency_key="task-confirmed-invocation",
        ),
        subject=scenario.source.subject,
        trace_id=uuid4(),
    )
    return confirmations, offer, invocation


def test_confirmed_action_completes_the_original_task_through_shared_s3_command(
    task_action_scenario: TaskActionScenario,
) -> None:
    scenario = task_action_scenario
    owner = scenario.source.subject
    queries = scenario.source.services.testing.queries
    runtime = queries.human.runtime
    repository = PostgresActionExecutionRepository(scenario.dsn)
    confirmations = ConversationActions(
        PostgresActionConfirmationRepository(scenario.dsn), scenario.routing, scenario.projection
    )
    execution = ConversationActionExecution(repository, confirmations)
    original = queries.human.tasks.task(scenario.task.id)
    original_instance = runtime.instance(original.instance_id)
    instance_ids = tuple(instance.id for instance in runtime.list_instances())
    before = (runtime.pending_commands(), runtime.outbox())
    with pytest.raises(AgentError, match="action_confirmation_not_found"):
        execution.execute(
            VerifiedForward(
                invocation_ref=scenario.turn.id,
                execution_id=uuid4(),
                trace_id=uuid4(),
                mode="action",
            )
        )
    scenario.routing.run(scenario.turn.id)
    offer = confirmations.prepare(
        scenario.conversation.id,
        scenario.turn.id,
        TaskActionPreparation(
            publication_id=scenario.publication_id,
            target=TaskTarget(task_id=original.id),
            expected_task_revision=original.revision,
            fields={
                str(scenario.source.version.blueprint.fields[0].id): "Reviewed in Conversation"
            },
            comment="Human reviewed the exact existing task",
            expected_conversation_revision=scenario.conversation.revision,
            idempotency_key="task-execution-offer",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    invocation = confirmations.confirm(
        offer.id,
        ActionConfirmationRequest(
            offer_hash=offer.integrity_hash,
            expected_conversation_revision=scenario.conversation.revision,
            confirmed=True,
            idempotency_key="task-execution-confirmation",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    assert (runtime.pending_commands(), runtime.outbox()) == before
    assert queries.human.tasks.task(original.id) == original
    callback = VerifiedForward(
        invocation_ref=invocation.id,
        execution_id=invocation.execution_id,
        trace_id=invocation.trace_id,
        mode="action",
    )
    pending = execution.execute(callback)
    assert pending.result.state == "pending"
    link = repository.get(invocation.id)
    command = runtime.receipt(link.command_id)
    task_command = queries.actions.commands.command(command.id)
    assert command.id == pending.result.command_ref and command.kind == "task"
    assert command.actor_id == owner.id and command.target_id == original.id
    assert command.trace_id == invocation.trace_id
    assert link.instance_id == original.instance_id
    assert task_command.before == original
    assert task_command.request.action == "complete" and task_command.request.confirmed
    assert task_command.request.expected_revision == original.revision
    assert task_command.request.fields == offer.request.fields
    assert isinstance(offer.request, TaskActionPreparation)
    assert task_command.request.comment == offer.request.comment
    assert task_command.request.target_user_id == offer.request.target_user_id
    assert runtime.admission(command.id) == DispatchAdmission(
        authority="conversation_action", reference_id=invocation.id
    )
    reserved = queries.human.tasks.task(original.id)
    assert reserved.pending_command_id == command.id
    assert reserved in queries.my_work(owner).items
    assert runtime.instance(original.instance_id) == original_instance
    assert tuple(instance.id for instance in runtime.list_instances()) == instance_ids
    assert execution.execute(callback) == pending
    engine = TaskEngine()
    engine.record = Record(
        id=scenario.observation.engine_task_id,
        definition_id=scenario.observation.definition_id,
        instance_id=scenario.observation.process_instance_id,
    )
    completed = TaskDispatcher(queries.actions, engine, admission=execution).dispatch(command.id)
    assert completed.state == "succeeded" and engine.writes == 1
    task = queries.human.tasks.task(original.id)
    assert task.id == original.id and task.state == "completed" and task.pending_command_id is None
    # TaskPage retains readable history; consumers group the same public state facts.
    work = queries.my_work(owner).items
    assert task in tuple(item for item in work if item.state == "completed")
    assert original.id not in {
        item.id for item in work if item.state in ("unclaimed", "assigned", "in_progress")
    }
    interaction = queries.interaction(task.id, owner)
    assert interaction.task == task and all(not action.enabled for action in interaction.actions)
    instance = runtime.instance(original.instance_id)
    assert instance.source == original_instance.source
    assert instance.fields == {**original_instance.fields, **offer.request.fields}
    assert tuple(instance.id for instance in runtime.list_instances()) == instance_ids
    current = execution.execute(callback)
    assert current.result.state == "succeeded" and current.result.command_ref == command.id
    assert current.result_ref == pending.result_ref
    assert execution.receipt(invocation.id, subject=owner, trace_id=uuid4()) == current
    assert repository.get(invocation.id) == link
    assert len(repository.events(invocation.id)) == 1
    assert (
        TaskDispatcher(queries.actions, engine, admission=execution).dispatch(command.id)
        == completed
    )
    assert engine.writes == 1


def test_revoked_current_capability_blocks_queued_task_action_before_external_effect(
    task_action_scenario: TaskActionScenario,
) -> None:
    scenario = task_action_scenario
    owner = scenario.source.subject
    queries = scenario.source.services.testing.queries
    runtime = queries.human.runtime
    confirmations, offer, invocation = confirmed_task(scenario)
    repository = PostgresActionExecutionRepository(scenario.dsn)
    execution = ConversationActionExecution(repository, confirmations)
    original = queries.human.tasks.task(scenario.task.id)
    original_instance = runtime.instance(original.instance_id)
    instances = runtime.list_instances()
    callback = VerifiedForward(
        invocation_ref=invocation.id,
        execution_id=invocation.execution_id,
        trace_id=invocation.trace_id,
        mode="action",
    )
    pending = execution.execute(callback)
    link, events = repository.get(invocation.id), repository.events(invocation.id)
    snapshot = scenario.source.access.policy_snapshot()
    scenario.source.access.replace_role_policies(
        PermissionDomain.BUSINESS,
        scenario.source.role_id,
        tuple(
            replace(policy, id=uuid4())
            for policy in snapshot.policies
            if policy.domain is PermissionDomain.BUSINESS
            and policy.role_id == scenario.source.role_id
            and policy.resource_type != "business_capability"
        ),
        expected_version=snapshot.version,
        actor_id=owner.id,
    )
    with pytest.raises(AccessDeniedError):
        execution.execute(callback)
    with pytest.raises(AccessDeniedError):
        execution.receipt(invocation.id, subject=owner, trace_id=uuid4())
    assert runtime.receipt(pending.result.command_ref).state == "pending"
    assert runtime.list_instances() == instances
    engine = TaskEngine()
    engine.record = Record(
        id=scenario.observation.engine_task_id,
        definition_id=scenario.observation.definition_id,
        instance_id=scenario.observation.process_instance_id,
    )
    denied = TaskDispatcher(queries.actions, engine, admission=execution).dispatch(link.command_id)
    assert denied.state == "failed" and denied.error_code == "current_action_denied"
    assert engine.writes == 0
    retained = queries.human.tasks.task(original.id)
    assert retained.id == original.id and retained.instance_id == original.instance_id
    assert retained.state == original.state and retained.participants == original.participants
    assert retained.pending_command_id is None
    assert retained.revision > original.revision
    assert runtime.instance(original.instance_id) == original_instance
    assert runtime.list_instances() == instances
    assert confirmations.repository.offer(offer.id) == offer
    assert confirmations.repository.get(invocation.id) == invocation
    assert repository.get(invocation.id) == link and repository.events(invocation.id) == events


@pytest.mark.parametrize("completed", [False, True], ids=["reserved", "completed"])
@pytest.mark.parametrize("revocation", ["capability", "entry", "user_disabled"])
def test_matching_confirmation_retry_recovers_retained_task_without_another_effect(
    task_action_scenario: TaskActionScenario, completed: bool, revocation: str
) -> None:
    scenario = task_action_scenario
    owner = scenario.source.subject
    if revocation == "user_disabled":
        # Retain a real recovery administrator through public services; never bypass
        # the installation's last-administrator guard to construct a disabled actor.
        identities = IdentityService(PostgresIdentityRepository(scenario.dsn))
        recovery = identities.create_platform_user()
        identities.bind_identity(
            platform_user_id=recovery.id,
            issuer="https://http.example.test",
            subject="retained-confirmation-recovery-admin",
        )
        administrator_role = next(
            policy.role_id
            for policy in scenario.source.access.policy_snapshot().policies
            if policy.domain is PermissionDomain.PLATFORM
            and policy.resource_type == "permission_policy"
            and policy.action == "update"
        )
        PlatformRoleService(PostgresPlatformRoleRepository(scenario.dsn)).assign_user(
            administrator_role, recovery.id
        )
    queries = scenario.source.services.testing.queries
    confirmations, offer, invocation = confirmed_task(scenario)
    repository = PostgresActionExecutionRepository(scenario.dsn)
    execution = ConversationActionExecution(repository, confirmations)
    pending = execution.execute(
        VerifiedForward(
            invocation_ref=invocation.id,
            execution_id=invocation.execution_id,
            trace_id=invocation.trace_id,
            mode="action",
        )
    )
    engine = TaskEngine()
    engine.record = Record(
        id=scenario.observation.engine_task_id,
        definition_id=scenario.observation.definition_id,
        instance_id=scenario.observation.process_instance_id,
    )
    if completed:
        result = TaskDispatcher(queries.actions, engine, admission=execution).dispatch(
            pending.result.command_ref
        )
        assert result.state == "succeeded"
    task = queries.human.tasks.task(scenario.task.id)
    assert (task.state == "completed") is completed
    if not completed:
        assert task.pending_command_id == pending.result.command_ref
    before = (queries.human.runtime.outbox(), repository.events(invocation.id), engine.writes)
    assert confirmations.confirm(
        offer.id, invocation.request, subject=owner, trace_id=uuid4()
    ) == invocation
    assert confirmations.get(invocation.id, subject=owner, trace_id=uuid4()) == invocation
    receipt = execution.receipt(invocation.id, subject=owner, trace_id=uuid4())
    assert receipt.result_ref == pending.result_ref
    assert receipt.result.command_ref == pending.result.command_ref
    assert receipt.result.state == ("succeeded" if completed else "pending")
    assert queries.human.tasks.task(scenario.task.id) == task
    assert (
        queries.human.runtime.outbox(), repository.events(invocation.id), engine.writes
    ) == before

    for changed in (
        {"offer_hash": "0" * 64},
        {"expected_conversation_revision": invocation.request.expected_conversation_revision + 1},
        {"idempotency_key": "another-confirmation"},
    ):
        with pytest.raises(AgentError, match="action_confirmation_.*conflict"):
            confirmations.confirm(
                offer.id,
                invocation.request.model_copy(update=changed),
                subject=owner,
                trace_id=uuid4(),
            )
    with pytest.raises(AccessDeniedError):
        confirmations.confirm(
            offer.id, invocation.request, subject=scenario.source.other, trace_id=uuid4()
        )
    with pytest.raises(AccessDeniedError):
        confirmations.get(invocation.id, subject=scenario.source.other, trace_id=uuid4())
    if revocation == "user_disabled":
        IdentityService(PostgresIdentityRepository(scenario.dsn)).set_platform_user_status(
            owner.id, LifecycleStatus.DISABLED
        )
    else:
        snapshot = scenario.source.access.policy_snapshot()
        domain = (
            PermissionDomain.BUSINESS if revocation == "capability" else PermissionDomain.PLATFORM
        )
        resource = "business_capability" if revocation == "capability" else "agent_test_runtime"
        role_id = next(
            policy.role_id
            for policy in snapshot.policies
            if policy.domain is domain and policy.resource_type == resource
        )
        scenario.source.access.replace_role_policies(
            domain,
            role_id,
            tuple(
                replace(policy, id=uuid4())
                for policy in snapshot.policies
                if policy.domain is domain
                and policy.role_id == role_id
                and policy.resource_type != resource
            ),
            expected_version=snapshot.version,
            actor_id=owner.id,
        )
    with pytest.raises(AccessDeniedError):
        confirmations.confirm(offer.id, invocation.request, subject=owner, trace_id=uuid4())
    with pytest.raises(AccessDeniedError):
        confirmations.get(invocation.id, subject=owner, trace_id=uuid4())
    assert confirmations.repository.get(invocation.id) == invocation
    assert queries.human.tasks.task(scenario.task.id) == task
    assert (
        queries.human.runtime.outbox(), repository.events(invocation.id), engine.writes
    ) == before


def test_owner_operation_recovery_reads_original_completed_task_and_omits_revoked_operations(
    task_action_scenario: TaskActionScenario,
) -> None:
    scenario = task_action_scenario
    owner = scenario.source.subject
    migration = AgentInvocationMigrationRunner(scenario.dsn)
    migration.up()
    try:
        confirmations, offer, invocation = confirmed_task(scenario)
        execution = ConversationActionExecution(
            PostgresActionExecutionRepository(scenario.dsn), confirmations
        )
        queries = scenario.source.services.testing.queries
        recovery = ConversationOperationRecovery(
            PostgresConversationOperationsRepository(scenario.dsn), confirmations, execution,
            AgentInvocationService(
                PostgresAgentInvocationRepository(scenario.dsn), scenario.routing,
                BusinessCapabilityQueries(
                    scenario.source.services.publications, queries,
                    scenario.source.services.testing.authorization,
                ),
            ),
        )
        extra = confirmations.prepare(
            scenario.conversation.id, scenario.turn.id,
            offer.request.model_copy(update={"idempotency_key": "another-unconfirmed-offer"}),
            subject=owner, trace_id=uuid4(),
        )
        before = (queries.human.runtime.outbox(), queries.human.runtime.pending_commands())
        first = recovery.list(
            scenario.conversation.id, scenario.turn.id,
            subject=owner, trace_id=uuid4(), limit=1,
        )
        assert first.next_offset == 1 and len(first.items) == 1
        second = recovery.list(
            scenario.conversation.id, scenario.turn.id,
            subject=owner, trace_id=uuid4(), limit=1, offset=1,
        )
        assert second.next_offset is None and len(second.items) == 1
        assert {item.offer.id for item in (*first.items, *second.items)
                if isinstance(item, RetainedAction)} == {offer.id, extra.id}
        assert (queries.human.runtime.outbox(), queries.human.runtime.pending_commands()) == before
        with pytest.raises(AccessDeniedError):
            recovery.list(
                scenario.conversation.id, scenario.turn.id,
                subject=scenario.source.other, trace_id=uuid4(),
            )
        pending = execution.execute(VerifiedForward(
            invocation_ref=invocation.id, execution_id=invocation.execution_id,
            trace_id=invocation.trace_id, mode="action",
        ))
        engine = TaskEngine()
        engine.record = Record(
            id=scenario.observation.engine_task_id,
            definition_id=scenario.observation.definition_id,
            instance_id=scenario.observation.process_instance_id,
        )
        assert TaskDispatcher(queries.actions, engine, admission=execution).dispatch(
            pending.result.command_ref
        ).state == "succeeded"
        authority = scenario.source.services.publications.authority
        app = create_app(access_application=AccessApplication(
            authority.repository, authority.directory, SyntheticVerifier(), authority.authorization
        ))
        app.state.conversation_operations = recovery
        path = f"/v1/conversations/{scenario.conversation.id}/turns/{scenario.turn.id}/operations"
        execution_before = (
            queries.human.runtime.outbox(),
            execution.repository.events(invocation.id),
            engine.writes,
        )
        status, body = access_request(app, "GET", path, headers=bearer("reader-token"))
        assert status == 200 and isinstance(body, dict)
        expected = recovery.list(
            scenario.conversation.id, scenario.turn.id, subject=owner, trace_id=uuid4()
        )
        assert body == expected.model_dump(mode="json")
        assert len(expected.items) == 1
        item = expected.items[0]
        assert isinstance(item, RetainedAction)
        assert item.offer == offer and item.confirmation == invocation
        assert item.receipt is not None and item.receipt.result.state == "succeeded"
        assert item.receipt.result.command_ref == pending.result.command_ref
        assert access_request(app, "GET", path)[0] == 401
        async def with_query(scope: Scope, receive: Receive, send: Send) -> None:
            route, _, query = str(scope["path"]).partition("?")
            await app({**scope, "path": route, "query_string": query.encode()}, receive, send)

        assert access_request(
            with_query, "GET", path + "?limit=101", headers=bearer("reader-token")
        )[0] == 422
        snapshot = scenario.source.access.policy_snapshot()
        scenario.source.access.replace_role_policies(
            PermissionDomain.BUSINESS, scenario.source.role_id,
            tuple(replace(policy, id=uuid4()) for policy in snapshot.policies
                  if policy.domain is PermissionDomain.BUSINESS
                  and policy.role_id == scenario.source.role_id
                  and policy.resource_type != "business_capability"),
            expected_version=snapshot.version, actor_id=owner.id,
        )
        hidden = recovery.list(
            scenario.conversation.id, scenario.turn.id, subject=owner, trace_id=uuid4()
        )
        assert hidden.items == ()
        assert (queries.human.runtime.outbox(), execution.repository.events(invocation.id),
                engine.writes) == execution_before
    finally:
        migration.down()


def test_a_task_offer_carries_its_application_context_and_hides_sensitive_values_from_egress(
    task_action_scenario: TaskActionScenario,
) -> None:
    """CR-APPROVER-VISIBILITY: what is filled but not submitted by the offer is shown beside it."""
    scenario = task_action_scenario
    owner = scenario.source.subject
    queries = scenario.source.services.testing.queries
    confirmations = ConversationActions(
        PostgresActionConfirmationRepository(scenario.dsn), scenario.routing, scenario.projection
    )
    field = scenario.source.version.blueprint.fields[0]
    scenario.routing.run(scenario.turn.id)
    offer = confirmations.prepare(
        scenario.conversation.id,
        scenario.turn.id,
        TaskActionPreparation(
            publication_id=scenario.publication_id,
            target=TaskTarget(task_id=scenario.task.id),
            expected_task_revision=queries.human.tasks.task(scenario.task.id).revision,
            fields={str(field.id): "Reviewed in Conversation"},
            expected_conversation_revision=scenario.conversation.revision,
            idempotency_key="context-offer",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    assert confirmations.offer_context(offer.id, subject=owner, trace_id=uuid4()).returned is None
    reason = ReturnInfo(
        node_id="approve",
        node_name="审批",
        action="reject",
        items=(ReturnItem(comment="利率太少", at=datetime.now(UTC)),),
    )
    # the scenario's instance holds no values: give the current view some
    real = queries.interaction

    def valued(task_id: UUID, subject: Subject) -> TaskInteraction:
        view = real(task_id, subject)
        return view.model_copy(
            update={
                "fields": tuple(f.model_copy(update={"value": "已填"}) for f in view.fields),
                "returned": reason,
            }
        )

    queries.interaction = valued  # type: ignore[method-assign]
    filled = [(f.id, f.value) for f in valued(scenario.task.id, owner).fields]
    assert len(filled) == 2
    # the real read_offer ran when the offer was made; the faked values would trip its hash check
    confirmations.read_offer = lambda identifier, **_kw: offer  # type: ignore[method-assign]
    # a field the offer itself submits is not repeated as context
    context = confirmations.offer_context(offer.id, subject=owner, trace_id=uuid4())
    assert [(f.id, f.value) for f in context.fields] == [
        (identifier, value) for identifier, value in filled if identifier != field.id
    ]
    submitted = offer.model_copy(
        update={"request": offer.request.model_copy(update={"fields": {}})}
    )
    confirmations.read_offer = lambda identifier, **_kw: submitted  # type: ignore[method-assign]
    context = confirmations.offer_context(offer.id, subject=owner, trace_id=uuid4())
    assert [(f.id, f.value) for f in context.fields] == filled
    assert context.returned == reason
    summary = confirmations.offer_egress_summary(offer.id, subject=owner, trace_id=uuid4())
    assert all(label for label, _ in summary)
    app = create_app(
        access_application=AccessApplication(
            scenario.source.services.publications.authority.repository,
            scenario.source.services.publications.authority.directory,
            SyntheticVerifier(),
            scenario.source.services.publications.authority.authorization,
        )
    )
    app.state.conversation_actions = confirmations
    status, body = access_request(
        app,
        "GET",
        f"/v1/conversation-action-offers/{offer.id}/context",
        headers=bearer("reader-token"),
    )
    assert status == 200 and body == context.model_dump(mode="json")
