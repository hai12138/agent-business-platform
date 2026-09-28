"""Repository integrity cannot turn a valid digest into another Human's confirmation."""

from uuid import uuid4

import psycopg
import pytest
from test_access_postgres import DSN
from test_conversation_action_confirmation import StartActionScenario
from test_conversation_action_confirmation import (
    action_confirmation_database as action_confirmation_database,
)
from test_conversation_action_confirmation import agent_database as agent_database
from test_conversation_action_confirmation import conversation_database as conversation_database
from test_conversation_action_confirmation import database as database
from test_conversation_action_confirmation import entry_database as entry_database
from test_conversation_action_confirmation import modeling_database as modeling_database
from test_conversation_action_confirmation import publication_database as publication_database
from test_conversation_action_confirmation import routing_database as routing_database
from test_conversation_action_confirmation import runtime_database as runtime_database
from test_conversation_action_confirmation import start_action_scenario as start_action_scenario
from test_conversation_action_confirmation import turn_database as turn_database
from test_conversation_action_migrations import confirmed_start

from agent_platform_api.agent.action_confirmations import ConversationActions
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.persistence.action_confirmation_repository import (
    PostgresActionConfirmationRepository,
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.mark.parametrize("forgery", ["owner", "agent_version", "capability"])
def test_recalculated_confirmation_digest_cannot_legitimize_foreign_source_associations(
    start_action_scenario: StartActionScenario,
    forgery: str,
) -> None:
    scenario = start_action_scenario
    original_offer, original = confirmed_start(scenario)
    repository = PostgresActionConfirmationRepository(scenario.dsn)
    service = ConversationActions(repository, scenario.routing, scenario.projection)
    # A second legitimate, still-unconfirmed Offer avoids passing merely on uniqueness of
    # the first confirmation. Only the source association is forged through the public Repo.
    offer = service.prepare(
        scenario.conversation.id,
        scenario.turn.id,
        original_offer.request.model_copy(update={"idempotency_key": "second-legitimate-offer"}),
        subject=scenario.source.other,
        trace_id=uuid4(),
    )
    request = original.request.model_copy(
        update={"offer_hash": offer.integrity_hash, "idempotency_key": "forged-confirmation"}
    )
    forged = original.model_copy(
        update={
            "id": uuid4(),
            "offer_id": offer.id,
            "offer_hash": offer.integrity_hash,
            "request": request,
            "execution_id": uuid4(),
            "request_id": uuid4(),
            "request_hash": snapshot_hash(
                {"offer_id": str(offer.id), "request": request.model_dump(mode="json")}
            ),
        }
    )
    if forgery == "owner":
        forged = forged.model_copy(update={"owner_id": scenario.source.subject.id})
    elif forgery == "agent_version":
        forged = forged.model_copy(update={"agent_version_id": uuid4()})
    else:
        forged = forged.model_copy(
            update={"capability": forged.capability.model_copy(update={"digest": "0" * 64})}
        )
    forged = forged.model_copy(
        update={"integrity_hash": snapshot_hash(forged.model_dump(mode="json"))}
    )
    original_events, offered_events = (
        repository.events(original_offer.id),
        repository.events(offer.id),
    )
    runtime = scenario.source.services.testing.queries.human.runtime
    before = (runtime.list_instances(), runtime.pending_commands(), runtime.outbox())
    with pytest.raises(psycopg.errors.CheckViolation, match="confirmation source mismatch"):
        repository.add_confirmation(forged)
    assert repository.confirmation(offer.id) is None
    assert repository.offer(offer.id) == offer
    assert repository.get(original.id) == original
    assert repository.events(original_offer.id) == original_events
    assert repository.events(offer.id) == offered_events
    assert (runtime.list_instances(), runtime.pending_commands(), runtime.outbox()) == before
