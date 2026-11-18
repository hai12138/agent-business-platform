"""Offer-time attachment checks: this conversation's, this owner's, not removed."""

from uuid import uuid4

from test_access_postgres import database as database  # noqa: F401 -- fixture
from test_agent_assembly import agent_database as agent_database  # noqa: F401
from test_agent_assembly_integrity import assembled_agent as assembled_agent  # noqa: F401
from test_agent_entry_authority import entry_authority as entry_authority  # noqa: F401
from test_agent_entry_configuration import entry_database as entry_database  # noqa: F401
from test_business_postgres import modeling_database as modeling_database  # noqa: F401
from test_business_publication import publication_database as publication_database  # noqa: F401
from test_conversation_attachments import Scenario, attachment_scenario  # noqa: F401
from test_conversation_service import conversation_database as conversation_database  # noqa: F401
from test_runtime_postgres import runtime_database as runtime_database  # noqa: F401

from agent_platform_api.agent.attachment_bridge import AgentAttachments
from agent_platform_api.content.attachments import RemoveAttachment


def bridge(dsn: str) -> AgentAttachments:
    value = AgentAttachments.__new__(AgentAttachments)
    value.dsn = dsn
    return value


def test_only_an_attached_attachment_of_this_conversation_and_owner_is_accepted(
    attachment_scenario: Scenario,  # noqa: F811
) -> None:
    s = attachment_scenario
    checks = bridge(s.dsn)
    receipt = s.attach()
    identity = str(receipt.attachment_id)
    assert checks.conversation_attached(s.conversation.id, s.owner.id, identity)
    assert (
        checks.conversation_file(s.conversation.id, s.owner.id, receipt.attachment_id) == s.file_id
    )
    assert not checks.conversation_attached(uuid4(), s.owner.id, identity)
    assert not checks.conversation_attached(s.conversation.id, uuid4(), identity)
    assert not checks.conversation_attached(s.conversation.id, s.owner.id, str(uuid4()))
    assert not checks.conversation_attached(s.conversation.id, s.owner.id, "not-a-uuid")
    listed = checks.listing(s.conversation.id, s.owner.id)
    assert [item["attachment_id"] for item in listed] == [identity]
    assert checks.file_name(s.conversation.id, s.owner.id, identity) == listed[0]["name"]
    removal = RemoveAttachment(
        expected_revision=1, expected_conversation_revision=1, idempotency_key=uuid4()
    )
    s.service.remove(s.conversation.id, receipt.attachment_id, removal, s.owner, uuid4())
    assert not checks.conversation_attached(s.conversation.id, s.owner.id, identity)
    assert checks.listing(s.conversation.id, s.owner.id) == []
