"""An Outbox failure cannot leave a usable Offer, confirmation, or queued S3 effect behind."""

from uuid import uuid4

import psycopg
import pytest
from test_access_postgres import DSN, validated_test_dsn
from test_conversation_action_confirmation import StartActionScenario
from test_conversation_action_execution import (
    action_confirmation_database as action_confirmation_database,
)
from test_conversation_action_execution import (
    action_execution_database as action_execution_database,
)
from test_conversation_action_execution import agent_database as agent_database
from test_conversation_action_execution import conversation_database as conversation_database
from test_conversation_action_execution import database as database
from test_conversation_action_execution import entry_database as entry_database
from test_conversation_action_execution import modeling_database as modeling_database
from test_conversation_action_execution import publication_database as publication_database
from test_conversation_action_execution import routing_database as routing_database
from test_conversation_action_execution import runtime_database as runtime_database
from test_conversation_action_execution import start_action_scenario as start_action_scenario
from test_conversation_action_execution import turn_database as turn_database
from test_conversation_action_migrations import confirmed_start

from agent_platform_api.agent.action_confirmation_domain import (
    ActionConfirmationRequest,
    ActionOffer,
    ConfirmedActionInvocation,
)
from agent_platform_api.agent.action_confirmations import ConversationActions
from agent_platform_api.agent.action_execution import ConversationActionExecution
from agent_platform_api.agent.action_execution_domain import ConversationActionReceipt
from agent_platform_api.agent.gateway_authentication import VerifiedForward
from agent_platform_api.persistence.action_confirmation_repository import (
    PostgresActionConfirmationRepository,
)
from agent_platform_api.persistence.action_execution_repository import (
    PostgresActionExecutionRepository,
)
from agent_platform_api.runtime.admission import DispatchAdmission

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.mark.parametrize("stage", ["offer", "confirmation", "execution"])
def test_failed_action_outbox_rolls_back_its_fact_and_all_runtime_effects_without_consuming_key(
    action_execution_database: str,
    start_action_scenario: StartActionScenario,
    stage: str,
) -> None:
    scenario = start_action_scenario
    assert scenario.dsn == action_execution_database
    repository = PostgresActionConfirmationRepository(scenario.dsn)
    confirmations = ConversationActions(repository, scenario.routing, scenario.projection)
    executions = PostgresActionExecutionRepository(scenario.dsn)
    execution = ConversationActionExecution(executions, confirmations)
    original_offer, original_invocation = confirmed_start(scenario)
    original_events = repository.events(original_offer.id)
    preparation = original_offer.request.model_copy(update={"idempotency_key": "atomic-offer"})
    target_offer = (
        confirmations.prepare(
            scenario.conversation.id,
            scenario.turn.id,
            preparation,
            subject=scenario.source.other,
            trace_id=uuid4(),
        )
        if stage == "confirmation"
        else original_offer
    )
    confirmation = ActionConfirmationRequest(
        offer_hash=target_offer.integrity_hash,
        expected_conversation_revision=scenario.conversation.revision,
        confirmed=True,
        idempotency_key="atomic-confirmation",
    )
    target_events = repository.events(target_offer.id)
    forward = VerifiedForward(
        invocation_ref=original_invocation.id,
        execution_id=original_invocation.execution_id,
        trace_id=original_invocation.trace_id,
        mode="action",
    )

    def mutate() -> ActionOffer | ConfirmedActionInvocation | ConversationActionReceipt:
        if stage == "offer":
            return confirmations.prepare(
                scenario.conversation.id,
                scenario.turn.id,
                preparation,
                subject=scenario.source.other,
                trace_id=uuid4(),
            )
        if stage == "confirmation":
            return confirmations.confirm(
                target_offer.id, confirmation, subject=scenario.source.other, trace_id=uuid4()
            )
        return execution.execute(forward)

    runtime = scenario.source.services.testing.queries.human.runtime
    before = (runtime.list_instances(), runtime.pending_commands(), runtime.outbox())
    command_key = "conversation-action:" + str(original_invocation.id)
    assert runtime.existing(original_invocation.owner_id, command_key) is None
    old_admissions = {
        event.command_id: runtime.admission(event.command_id)
        for event in runtime.outbox()
        if event.command_id is not None
    }
    publication_repository = scenario.source.services.publications.repository
    publication = publication_repository.publication(scenario.publication_id)
    publication_events = publication_repository.events(scenario.source.candidate.id)
    turn = scenario.routing.turns.repository.get(scenario.turn.id)
    # Only fixture-owned NOT VALID constraints inject a storage fault. Existing Outbox
    # history is preserved, and no internal collaborator or product-state write is mocked.
    additions = {
        "offer": (
            "ALTER TABLE platform_agent.action_confirmation_outbox ADD CONSTRAINT "
            "conversation_action_outbox_probe CHECK "
            "(operation <> 'conversation_action.offered') NOT VALID"
        ),
        "confirmation": (
            "ALTER TABLE platform_agent.action_confirmation_outbox ADD CONSTRAINT "
            "conversation_action_outbox_probe CHECK "
            "(operation <> 'conversation_action.confirmed') NOT VALID"
        ),
        "execution": (
            "ALTER TABLE platform_agent.action_execution_outbox ADD CONSTRAINT "
            "conversation_action_outbox_probe CHECK (false) NOT VALID"
        ),
    }
    removal = (
        "ALTER TABLE platform_agent.action_execution_outbox "
        "DROP CONSTRAINT conversation_action_outbox_probe"
        if stage == "execution"
        else "ALTER TABLE platform_agent.action_confirmation_outbox "
        "DROP CONSTRAINT conversation_action_outbox_probe"
    )
    assert DSN is not None
    with psycopg.connect(validated_test_dsn(DSN)) as connection:
        connection.execute(additions[stage])
    try:
        with pytest.raises(psycopg.errors.CheckViolation, match="conversation_action_outbox_probe"):
            mutate()
        assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == before
        assert runtime.existing(original_invocation.owner_id, command_key) is None
        assert {
            identifier: runtime.admission(identifier) for identifier in old_admissions
        } == old_admissions
        assert repository.offer(original_offer.id) == original_offer
        assert repository.get(original_invocation.id) == original_invocation
        assert repository.events(original_offer.id) == original_events
        assert repository.events(target_offer.id) == target_events
        if stage == "offer":
            assert (
                repository.existing_offer(scenario.conversation.id, preparation.idempotency_key)
                is None
            )
        elif stage == "confirmation":
            assert repository.offer(target_offer.id) == target_offer
            assert repository.confirmation(target_offer.id) is None
            assert (
                repository.existing(scenario.conversation.id, confirmation.idempotency_key) is None
            )
        else:
            assert executions.find(original_invocation.id) is None
            assert executions.events(original_invocation.id) == ()
        assert publication_repository.publication(scenario.publication_id) == publication
        assert publication_repository.events(scenario.source.candidate.id) == publication_events
        assert scenario.routing.turns.repository.get(scenario.turn.id) == turn
        assert (
            scenario.routing.turns.conversations.repository.get(scenario.conversation.id)
            == scenario.conversation
        )
    finally:
        with psycopg.connect(validated_test_dsn(DSN)) as connection:
            connection.execute(removal)

    result = mutate()
    assert mutate() == result
    if isinstance(result, ActionOffer):
        assert repository.existing_offer(scenario.conversation.id, preparation.idempotency_key) == (
            result
        )
        assert len(repository.events(result.id)) == 1
    elif isinstance(result, ConfirmedActionInvocation):
        assert repository.confirmation(target_offer.id) == result
        assert len(repository.events(target_offer.id)) == 2
    else:
        assert result.result.state == "pending"
        link = executions.get(original_invocation.id)
        assert result.result.command_ref == link.command_id
        assert len(executions.events(original_invocation.id)) == 1
        assert len(runtime.list_instances()) == len(before[0]) + 1
        assert runtime.admission(link.command_id) == DispatchAdmission(
            authority="conversation_action", reference_id=original_invocation.id
        )
    if stage != "execution":
        assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == before
