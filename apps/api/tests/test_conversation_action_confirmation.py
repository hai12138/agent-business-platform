"""A routed Action is not Human confirmation or an S3 command."""

from collections.abc import Iterator
from dataclasses import dataclass, replace
from uuid import UUID, uuid4

import pytest
from publication_fixtures import PublicationScenario, publication_scenario
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_action_publication_evidence import evidence_database
from test_agent_assembly import agent_database as agent_database
from test_agent_assembly import assembly_service, grant_agent_authoring
from test_agent_entry_configuration import entry_database as entry_database
from test_agent_router import SelectPresentedIntent
from test_business_postgres import modeling_database as modeling_database
from test_conversation_routing import routing_database as routing_database
from test_conversation_service import conversation_database as conversation_database
from test_conversation_turns import turn_database as turn_database
from test_runtime_dispatch import ExternalEngine
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.action_confirmation_domain import (
    ActionConfirmationRequest,
    StartActionPreparation,
)
from agent_platform_api.agent.action_confirmations import ConversationActions
from agent_platform_api.agent.action_intents import StartActionInput
from agent_platform_api.agent.action_projection import BusinessActionProjection, StartTarget
from agent_platform_api.agent.capability_queries import BusinessCapabilityQueries
from agent_platform_api.agent.conversation import ConversationService
from agent_platform_api.agent.conversation_domain import Conversation, ConversationRequest
from agent_platform_api.agent.domain import AgentConfiguration, AgentVersion
from agent_platform_api.agent.entry import AgentEntryService, AgentRuntimeAdministration
from agent_platform_api.agent.entry_domain import AgentEntryPolicy, HumanEntrySelector
from agent_platform_api.agent.router import AgentRouter
from agent_platform_api.agent.routing import ConversationRouting
from agent_platform_api.agent.turn import ConversationTurns
from agent_platform_api.agent.turn_domain import ConversationTurn, MessageRequest
from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.action_confirmation_migrations import (
    ActionConfirmationMigrationRunner,
)
from agent_platform_api.persistence.action_confirmation_repository import (
    PostgresActionConfirmationRepository,
)
from agent_platform_api.persistence.agent_entry_repository import PostgresAgentEntryRepository
from agent_platform_api.persistence.conversation_repository import PostgresConversationRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.role_repository import (
    PostgresBusinessRoleRepository,
    PostgresPlatformRoleRepository,
)
from agent_platform_api.persistence.routing_repository import PostgresRoutingRepository
from agent_platform_api.persistence.turn_repository import PostgresTurnRepository
from agent_platform_api.role.domain import RoleStatus
from agent_platform_api.role.service import BusinessRoleService, PlatformRoleService
from agent_platform_api.runtime.dispatch import RuntimeDispatcher
from agent_platform_api.runtime.engine import WorkflowEnginePort
from agent_platform_api.runtime.service import RuntimeService

# Preserve the shared fixture name while explicitly exporting it to typed consumers.
publication_database = evidence_database

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def action_confirmation_database(routing_database: str) -> Iterator[str]:  # noqa: F811
    runner = ActionConfirmationMigrationRunner(routing_database)
    runner.up()
    try:
        yield routing_database
    finally:
        runner.down()


@dataclass(frozen=True)
class StartActionScenario:
    dsn: str
    source: PublicationScenario
    conversation: Conversation
    turn: ConversationTurn
    version: AgentVersion
    publication_id: UUID
    deployment_id: UUID
    routing: ConversationRouting
    projection: BusinessActionProjection


def build_start_action_scenario(
    dsn: str, *, engine: WorkflowEnginePort | None = None
) -> StartActionScenario:
    source = publication_scenario(dsn, operation="start")
    services, owner = source.services, source.other
    human = services.testing.queries.human
    runtime = human.runtime
    deployment = RuntimeService(runtime, human.versions).deploy(
        source.version.business_id,
        source.version.id,
        actor_id=source.subject.id,
        key="confirmation-publication-deploy",
        trace_id=uuid4(),
    )
    if engine is None:
        engine = ExternalEngine(runtime.deployment(deployment.target_id).process_key)
    worker = RuntimeDispatcher(runtime, engine, human.authorization, admission=services.actions)
    assert worker.dispatch(deployment.id).state == "succeeded"
    candidate_test = services.actions.enqueue_test(
        source.candidate.id,
        StartActionInput(
            deployment_id=deployment.target_id,
            confirmed=True,
            idempotency_key="confirmation-publication-test",
        ),
        subject=source.subject,
        trace_id=uuid4(),
    )
    assert worker.dispatch(candidate_test.command_id).state == "succeeded"
    services.action_testing.record(candidate_test.id, subject=source.subject, trace_id=uuid4())
    publication = services.publications.publish(
        source.candidate.id, subject=source.subject, trace_id=uuid4()
    )
    grant_agent_authoring(dsn, source)
    assembly = assembly_service(dsn, source)
    draft = assembly.create(
        AgentConfiguration(
            name="Confirm an exact Action",
            instruction="Offer the selected Action; model text never confirms it.",
            publication_ids=(publication.id,),
            model_policy=ResourceReference(resource_id=uuid4(), version="test-model-policy/1"),
        ),
        subject=source.subject,
        trace_id=uuid4(),
    )
    version = assembly.freeze(draft.id, draft.revision, subject=source.subject, trace_id=uuid4())
    # The end-user has Business authority and explicitly separate candidate Agent TEST entry,
    # but no Business publication TEST grant and no Agent authoring authority.
    BusinessRoleService(PostgresBusinessRoleRepository(dsn)).assign_user(source.role_id, owner.id)
    roles = PlatformRoleService(PostgresPlatformRoleRepository(dsn))
    entry_role = roles.create_role(code="confirmation-entry", name="Explicit TEST entry")
    for subject in (source.subject, owner):
        roles.assign_user(entry_role.id, subject.id)
    source.access.replace_role_policies(
        PermissionDomain.PLATFORM,
        entry_role.id,
        tuple(
            PermissionPolicy(
                uuid4(),
                entry_role.id,
                PermissionDomain.PLATFORM,
                action,
                "agent_test_runtime",
                DecisionEffect.ALLOW,
                environment="TEST",
            )
            for action in ("test", "deploy")
        ),
        expected_version=source.access.policy_snapshot().version,
        actor_id=source.subject.id,
    )
    administration = AgentRuntimeAdministration(
        PostgresAgentEntryRepository(dsn),
        assembly.repository,
        assembly.authority,
        PostgresBusinessRoleRepository(dsn),
    )
    configured = administration.configure(
        draft.id,
        version.id,
        0,
        AgentEntryPolicy(
            access=HumanEntrySelector(user_ids=(owner.id, source.subject.id)),
            test_audience_user_ids=(owner.id, source.subject.id),
            channels=("web",),
        ),
        subject=source.subject,
        trace_id=uuid4(),
    )
    conversations = ConversationService(
        PostgresConversationRepository(dsn), AgentEntryService(administration)
    )
    conversation = conversations.create_test(
        ConversationRequest(
            configuration_id=configured.id,
            channel="web",
            title="Explicit confirmation",
            idempotency_key="start-action-conversation",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    turns = ConversationTurns(PostgresTurnRepository(dsn), conversations)
    turn = turns.send(
        conversation.id,
        MessageRequest(
            expected_conversation_revision=conversation.revision,
            idempotency_key="start-action-message",
            text="Start it. I confirm in this text.",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    projection = BusinessActionProjection(
        services.publications, services.testing.queries, services.testing.authorization
    )
    routing = ConversationRouting(
        PostgresRoutingRepository(dsn),
        turns,
        AgentRouter(
            conversations,
            BusinessCapabilityQueries(
                services.publications, services.testing.queries, services.testing.authorization
            ),
            SelectPresentedIntent(),
            actions=projection,
        ),
        model_evidence="test_adapter",
    )
    return StartActionScenario(
        dsn,
        source,
        conversation,
        turn,
        version,
        publication.id,
        deployment.target_id,
        routing,
        projection,
    )


@pytest.fixture
def start_action_scenario(action_confirmation_database: str) -> StartActionScenario:
    """Synthetic engine. Real Flowable acceptance uses build_start_action_scenario directly."""
    return build_start_action_scenario(action_confirmation_database)


def test_start_action_requires_a_separate_retained_human_confirmation_without_business_effect(
    start_action_scenario: StartActionScenario,
) -> None:
    scenario = start_action_scenario
    dsn, source = scenario.dsn, scenario.source
    owner = source.other
    conversation, turn, version = scenario.conversation, scenario.turn, scenario.version
    routing, projection = scenario.routing, scenario.projection
    runtime = source.services.testing.queries.human.runtime
    before = (runtime.list_instances(), runtime.pending_commands(), runtime.outbox())
    response = routing.run(turn.id)
    assert response.decision.outcome == "single_match"
    assert response.decision.requires_confirmation is True
    assert response.decision.choices[0].kind == "Action"
    assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == before
    repository = PostgresActionConfirmationRepository(dsn)
    service = ConversationActions(repository, routing, projection)
    preparation = StartActionPreparation(
        publication_id=scenario.publication_id,
        target=StartTarget(deployment_id=scenario.deployment_id),
        fields={str(source.version.blueprint.fields[0].id): "User-entered reference"},
        expected_conversation_revision=conversation.revision,
        idempotency_key="offer-once",
    )
    offer = service.prepare(conversation.id, turn.id, preparation, subject=owner, trace_id=uuid4())
    assert offer.owner_id == owner.id and offer.conversation_revision == conversation.revision
    assert offer.response_id == response.id and offer.response_hash == response.integrity_hash
    assert offer.capability == version.capabilities[0]
    assert isinstance(offer.request, StartActionPreparation)
    assert offer.request.target.deployment_id == scenario.deployment_id
    assert offer.request.fields == {
        str(source.version.blueprint.fields[0].id): "User-entered reference"
    }
    assert repository.confirmation(offer.id) is None
    assert (
        service.prepare(conversation.id, turn.id, preparation, subject=owner, trace_id=uuid4())
        == offer
    )
    assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == before

    confirmation = ActionConfirmationRequest(
        offer_hash=offer.integrity_hash,
        expected_conversation_revision=conversation.revision,
        confirmed=True,
        idempotency_key="human-confirm-once",
    )
    with pytest.raises(AccessDeniedError):
        service.confirm(offer.id, confirmation, subject=source.subject, trace_id=uuid4())
    invocation = service.confirm(offer.id, confirmation, subject=owner, trace_id=uuid4())
    assert invocation.mode == "action" and invocation.owner_id == owner.id
    assert invocation.offer_id == offer.id and invocation.offer_hash == offer.integrity_hash
    assert invocation.conversation_id == conversation.id and invocation.turn_id == turn.id
    assert invocation.capability == version.capabilities[0]
    assert repository.confirmation(offer.id) == invocation
    assert service.confirm(offer.id, confirmation, subject=owner, trace_id=uuid4()) == invocation
    assert service.get(invocation.id, subject=owner, trace_id=uuid4()) == invocation
    assert [event.operation for event in repository.events(offer.id)] == [
        "conversation_action.offered",
        "conversation_action.confirmed",
    ]
    assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == before


@pytest.mark.parametrize("revocation", ["user_disabled", "role_disabled", "capability_grant"])
def test_confirmed_start_cannot_be_replayed_after_current_authority_revocation(
    start_action_scenario: StartActionScenario,
    revocation: str,
) -> None:
    scenario = start_action_scenario
    source, owner = scenario.source, scenario.source.other
    conversation, turn = scenario.conversation, scenario.turn
    scenario.routing.run(turn.id)
    repository = PostgresActionConfirmationRepository(scenario.dsn)
    service = ConversationActions(repository, scenario.routing, scenario.projection)
    offer = service.prepare(
        conversation.id,
        turn.id,
        StartActionPreparation(
            publication_id=scenario.publication_id,
            target=StartTarget(deployment_id=scenario.deployment_id),
            fields={str(source.version.blueprint.fields[0].id): "Confirmed exactly once"},
            expected_conversation_revision=conversation.revision,
            idempotency_key="revoke-offer",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    request = ActionConfirmationRequest(
        offer_hash=offer.integrity_hash,
        expected_conversation_revision=conversation.revision,
        confirmed=True,
        idempotency_key="revoke-confirmation",
    )
    invocation = service.confirm(offer.id, request, subject=owner, trace_id=uuid4())
    events = repository.events(offer.id)
    runtime = source.services.testing.queries.human.runtime
    before = (runtime.list_instances(), runtime.pending_commands(), runtime.outbox())
    if revocation == "user_disabled":
        IdentityService(PostgresIdentityRepository(scenario.dsn)).set_platform_user_status(
            owner.id, LifecycleStatus.DISABLED
        )
    elif revocation == "role_disabled":
        BusinessRoleService(PostgresBusinessRoleRepository(scenario.dsn)).set_role_status(
            source.role_id, RoleStatus.DISABLED
        )
    else:
        snapshot = source.access.policy_snapshot()
        source.access.replace_role_policies(
            PermissionDomain.BUSINESS,
            source.role_id,
            tuple(
                replace(policy, id=uuid4())
                for policy in snapshot.policies
                if policy.domain is PermissionDomain.BUSINESS
                and policy.role_id == source.role_id
                and policy.resource_type != "business_capability"
            ),
            expected_version=snapshot.version,
            actor_id=source.subject.id,
        )
    with pytest.raises(AccessDeniedError):
        service.confirm(offer.id, request, subject=owner, trace_id=uuid4())
    with pytest.raises(AccessDeniedError):
        service.get(invocation.id, subject=owner, trace_id=uuid4())
    assert repository.get(invocation.id) == invocation
    assert repository.offer(offer.id) == offer
    assert repository.events(offer.id) == events
    assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == before
