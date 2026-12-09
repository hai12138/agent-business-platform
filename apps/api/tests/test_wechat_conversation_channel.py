"""A wechat entry stays wechat from admission to the stored conversation (regression: the entry
context once turned `wechat` into `h5`, so creation failed its request-hash integrity check)."""

from uuid import uuid4

import psycopg
import pytest
from test_access_postgres import DSN
from test_access_postgres import database as database  # noqa: F401
from test_agent_assembly import agent_database as agent_database  # noqa: F401
from test_agent_assembly_integrity import assembled_agent as assembled_agent  # noqa: F401
from test_agent_entry_authority import EntryAuthorityScenario
from test_agent_entry_authority import entry_authority as entry_authority  # noqa: F401
from test_agent_entry_configuration import entry_database as entry_database  # noqa: F401
from test_business_postgres import modeling_database as modeling_database  # noqa: F401
from test_business_publication import publication_database as publication_database  # noqa: F401
from test_conversation_service import conversation_database as conversation_database  # noqa: F401
from test_runtime_postgres import runtime_database as runtime_database  # noqa: F401

from agent_platform_api.agent.conversation import ConversationService
from agent_platform_api.agent.conversation_domain import ConversationRequest
from agent_platform_api.agent.domain import AgentConfiguration
from agent_platform_api.agent.entry_domain import AgentEntryPolicy, HumanEntrySelector
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.persistence.conversation_repository import PostgresConversationRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]
CHANNELS = ("web", "h5", "wechat")


def wechat_entry(scenario: EntryAuthorityScenario, owner_id):  # type: ignore[no-untyped-def]
    assembly = scenario.assembly
    base = assembly.draft
    config = AgentConfiguration(
        name="Wechat capable agent",
        instruction="Use only the selected published capability.",
        publication_ids=assembly.frozen.configuration.publication_ids,
        model_policy=ResourceReference(resource_id=uuid4(), version="test-model-policy/1"),
        channel_intent=CHANNELS,
    )
    subject = assembly.source.subject
    created = assembly.service.create(config, subject=subject, trace_id=uuid4())
    frozen = assembly.service.freeze(
        created.id, created.revision, subject=subject, trace_id=uuid4()
    )
    del base
    return scenario.administration.configure(
        created.id,
        frozen.id,
        0,
        AgentEntryPolicy(
            access=HumanEntrySelector(user_ids=(owner_id,)),
            test_audience_user_ids=(owner_id,),
            channels=CHANNELS,
        ),
        subject=subject,
        trace_id=uuid4(),
    )


@pytest.mark.parametrize("channel", CHANNELS)
def test_the_admitted_entry_context_keeps_the_requested_channel(
    conversation_database: str, entry_authority: EntryAuthorityScenario, channel: str
) -> None:
    owner = entry_authority.assembly.source.other
    configuration = wechat_entry(entry_authority, owner.id)
    context = entry_authority.entry.require_test_entry(
        configuration.id,
        channel,
        subject=owner,
        trace_id=uuid4(),  # type: ignore[arg-type]
    )
    assert context.channel == channel


def test_a_wechat_conversation_is_created_and_read_back_with_its_integrity_intact(
    conversation_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    with psycopg.connect(conversation_database, autocommit=True) as connection:
        connection.execute(
            "ALTER TABLE platform_conversation.heads DROP CONSTRAINT heads_channel_check;"
            "ALTER TABLE platform_conversation.heads ADD CONSTRAINT heads_channel_check "
            "CHECK (channel IN ('web','h5','wechat'))"
        )  # migration 0146's relaxation, the only part this table needs
    owner = entry_authority.assembly.source.other
    configuration = wechat_entry(entry_authority, owner.id)
    service = ConversationService(
        PostgresConversationRepository(conversation_database), entry_authority.entry
    )
    request = ConversationRequest(
        configuration_id=configuration.id,
        channel="wechat",
        title="微信对话",
        idempotency_key="wechat-regression",
    )
    created = service.create_test(request, subject=owner, trace_id=uuid4())
    assert created.channel == "wechat"
    again = service.create_test(request, subject=owner, trace_id=uuid4())
    assert again.id == created.id  # the idempotent read-back verifies the stored request hash
    assert service.get(created.id, subject=owner, trace_id=uuid4()).channel == "wechat"
