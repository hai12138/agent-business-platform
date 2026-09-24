"""A model Port executes outside transactions and cannot retain stale authorization."""

from uuid import uuid4

import pytest
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_agent_assembly_integrity import assembled_agent as assembled_agent
from test_agent_entry_authority import entry_authority as entry_authority
from test_agent_entry_configuration import entry_database as entry_database
from test_agent_router_security import RouterScenario
from test_agent_router_security import routing as routing
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_conversation_service import conversation_database as conversation_database
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.context import LayeredContext
from agent_platform_api.agent.router import AgentRouter, IntentClassification
from agent_platform_api.persistence.connection import require_standalone_dispatch

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_router_releases_transaction_before_model_then_rechecks_publication(
    routing: RouterScenario,  # noqa: F811
) -> None:
    source = routing.authority.assembly.source
    publication = routing.authority.assembly.publication

    class RevocationDuringModel:
        """Synthetic model latency boundary, with a separate current administrative change."""

        def classify(self, context: LayeredContext) -> IntentClassification:
            require_standalone_dispatch()
            assert tuple(c.reference.publication_id for c in context.layers[2].items) == (
                publication.id,
            )
            source.services.publications.disable(
                publication.id, subject=source.subject, trace_id=uuid4()
            )
            return IntentClassification(matching_publication_ids=(publication.id,))

    result = AgentRouter(routing.conversations, routing.queries, RevocationDuringModel()).route(
        routing.conversation.id, "Read current facts", subject=source.other, trace_id=uuid4()
    )
    assert result.outcome == "no_match" and result.choices == ()
    assert not result.requires_confirmation
    assert routing.conversations.repository.get(routing.conversation.id) == routing.conversation
