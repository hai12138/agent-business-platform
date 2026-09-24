"""Conversation retention and source integrity at repository and migration boundaries."""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import LiteralString
from uuid import uuid4

import psycopg
import pytest
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_agent_assembly_integrity import assembled_agent as assembled_agent
from test_agent_entry_authority import EntryAuthorityScenario
from test_agent_entry_authority import entry_authority as entry_authority
from test_agent_entry_configuration import entry_database as entry_database
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_conversation_service import conversation_database as conversation_database
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.conversation import ConversationService
from agent_platform_api.agent.conversation_domain import Conversation, ConversationRequest
from agent_platform_api.agent.entry_domain import AgentEntryPolicy, HumanEntrySelector
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.persistence.conversation_migrations import ConversationMigrationRunner
from agent_platform_api.persistence.conversation_repository import PostgresConversationRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@dataclass(frozen=True)
class ConversationIntegrityScenario:
    source: EntryAuthorityScenario
    repository: PostgresConversationRepository
    service: ConversationService
    created: Conversation


@pytest.fixture
def stored_conversation(
    conversation_database: str, entry_authority: EntryAuthorityScenario
) -> ConversationIntegrityScenario:
    owner = entry_authority.assembly.source.other
    configuration = entry_authority.configure(
        AgentEntryPolicy(
            access=HumanEntrySelector(user_ids=(owner.id,)),
            test_audience_user_ids=(owner.id,),
            channels=("web",),
        )
    )
    repository = PostgresConversationRepository(conversation_database)
    service = ConversationService(repository, entry_authority.entry)
    created = service.create_test(
        ConversationRequest(
            configuration_id=configuration.id,
            channel="web",
            title="Retained owner conversation",
            idempotency_key="retained-conversation",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    return ConversationIntegrityScenario(entry_authority, repository, service, created)


def with_request_hash(conversation: Conversation) -> Conversation:
    request = ConversationRequest(
        configuration_id=conversation.configuration_id,
        channel=conversation.channel,
        title=conversation.title,
        idempotency_key=conversation.idempotency_key,
    )
    return conversation.model_copy(
        update={
            "request_hash": snapshot_hash(
                {"request": request.model_dump(mode="json"), "mode": conversation.mode}
            )
        }
    )


@pytest.mark.parametrize(
    "forgery",
    [
        "agent_version",
        "agent_hash",
        "configuration",
        "entry_digest",
        "stale_revision",
        "service_owner",
    ],
)
def test_conversation_rejects_forged_source_or_nonhuman_owner_without_losing_history(
    stored_conversation: ConversationIntegrityScenario, forgery: str
) -> None:
    scenario = stored_conversation
    original, repository = scenario.created, scenario.repository
    original_events = repository.events(original.id)
    proposed = original.model_copy(update={"id": uuid4(), "idempotency_key": "forged-source"})
    if forgery == "agent_version":
        assembly = scenario.source.assembly
        version = assembly.service.freeze(
            assembly.draft.id,
            assembly.draft.revision,
            subject=assembly.source.subject,
            trace_id=uuid4(),
        )
        proposed = proposed.model_copy(
            update={"agent_version_id": version.id, "agent_hash": version.integrity_hash}
        )
    elif forgery == "agent_hash":
        proposed = proposed.model_copy(update={"agent_hash": "0" * 64})
    elif forgery == "configuration":
        proposed = proposed.model_copy(update={"configuration_id": uuid4()})
    elif forgery == "entry_digest":
        proposed = proposed.model_copy(update={"entry_digest": "0" * 64})
    elif forgery == "stale_revision":
        # The old source really exists, but cannot authorize creation after its head advances.
        configuration = scenario.source.administration.repository.get(original.configuration_id)
        scenario.source.administration.configure(
            configuration.agent_id,
            configuration.agent_version_id,
            configuration.revision,
            configuration.policy,
            subject=scenario.source.assembly.source.subject,
            trace_id=uuid4(),
        )
    else:
        service = scenario.source.identities.create_service_identity(
            name="Not a conversation owner"
        )
        proposed = proposed.model_copy(update={"owner_id": service.id})
    proposed = with_request_hash(proposed)
    with pytest.raises(psycopg.IntegrityError):
        repository.save(proposed, 0)
    with pytest.raises(AgentError, match="conversation_not_found"):
        repository.get(proposed.id)
    assert repository.existing(proposed.owner_id, proposed.idempotency_key) is None
    assert repository.get(original.id) == original
    assert repository.history(original.id) == (original,)
    assert repository.events(original.id) == original_events
    assert repository.list_owned(original.owner_id, True, 100, 0) == (original,)


def test_archiving_cannot_switch_candidate_test_to_runtime_even_with_a_matching_request_hash(
    stored_conversation: ConversationIntegrityScenario,
) -> None:
    scenario = stored_conversation
    original, repository = scenario.created, scenario.repository
    events = repository.events(original.id)
    forged = with_request_hash(
        original.model_copy(
            update={
                "revision": 2,
                "status": "archived",
                "mode": "runtime",
                "updated_at": datetime.now(UTC),
                "trace_id": uuid4(),
            }
        )
    )
    with pytest.raises(AgentError, match="conversation_revision_conflict"):
        repository.save(forged, 1)
    assert repository.get(original.id) == original
    assert repository.history(original.id) == (original,)
    assert repository.events(original.id) == events


@pytest.mark.parametrize("operation", ["create", "archive"])
def test_conversation_outbox_failure_rolls_back_head_and_history_atomically(
    conversation_database: str, stored_conversation: ConversationIntegrityScenario, operation: str
) -> None:
    scenario = stored_conversation
    original, repository = scenario.created, scenario.repository
    events = repository.events(original.id)
    owner = scenario.source.assembly.source.other
    request = ConversationRequest(
        configuration_id=original.configuration_id,
        channel="web",
        title="Atomic conversation creation",
        idempotency_key="outbox-retry",
    )
    with psycopg.connect(conversation_database) as connection:
        connection.execute(
            "ALTER TABLE platform_conversation.outbox "
            "ADD CONSTRAINT fixture_reject_conversation_event CHECK (false) NOT VALID"
        )
    try:
        with pytest.raises(psycopg.errors.CheckViolation):
            if operation == "create":
                scenario.service.create_test(request, subject=owner, trace_id=uuid4())
            else:
                scenario.service.archive(original.id, 1, subject=owner, trace_id=uuid4())
        assert repository.existing(owner.id, request.idempotency_key) is None
        assert repository.list_owned(owner.id, True, 100, 0) == (original,)
        assert repository.get(original.id) == original
        assert repository.history(original.id) == (original,)
        assert repository.events(original.id) == events
    finally:
        with psycopg.connect(conversation_database) as connection:
            connection.execute(
                "ALTER TABLE platform_conversation.outbox "
                "DROP CONSTRAINT fixture_reject_conversation_event"
            )
    if operation == "create":
        accepted = scenario.service.create_test(request, subject=owner, trace_id=uuid4())
        assert repository.existing(owner.id, request.idempotency_key) == accepted
        assert repository.history(accepted.id) == (accepted,)
        assert len(repository.events(accepted.id)) == 1
        assert repository.events(original.id) == events
    else:
        archived = scenario.service.archive(original.id, 1, subject=owner, trace_id=uuid4())
        assert repository.history(original.id) == (original, archived)
        assert len(repository.events(original.id)) == len(events) + 1
        assert repository.list_owned(owner.id, False, 100, 0) == ()


def test_conversation_history_events_and_archived_owner_facts_are_immutable(
    conversation_database: str, stored_conversation: ConversationIntegrityScenario
) -> None:
    scenario = stored_conversation
    original, repository = scenario.created, scenario.repository
    archived = scenario.service.archive(
        original.id, 1, subject=scenario.source.assembly.source.other, trace_id=uuid4()
    )
    events = repository.events(original.id)
    statements: tuple[LiteralString, ...] = (
        "UPDATE platform_conversation.conversation_revisions SET request_hash=request_hash "
        "WHERE conversation_id=%s AND revision=1",
        "DELETE FROM platform_conversation.conversation_revisions WHERE conversation_id=%s",
        "UPDATE platform_conversation.outbox SET actor_id=actor_id WHERE conversation_id=%s",
        "DELETE FROM platform_conversation.outbox WHERE conversation_id=%s",
        "DELETE FROM platform_conversation.heads WHERE id=%s",
    )
    for statement in statements:
        with (
            pytest.raises(psycopg.DatabaseError),
            psycopg.connect(conversation_database) as connection,
        ):
            connection.execute(statement, (original.id,))
        assert repository.get(original.id) == archived
        assert repository.history(original.id) == (original, archived)
        assert repository.events(original.id) == events
    with pytest.raises(psycopg.DatabaseError), psycopg.connect(conversation_database) as connection:
        connection.execute(
            "TRUNCATE platform_conversation.outbox, platform_conversation.conversation_revisions, "
            "platform_conversation.heads"
        )
    assert repository.get(original.id) == archived
    assert repository.history(original.id) == (original, archived)
    assert repository.events(original.id) == events


def test_conversation_migration_repeatable_rollback_preserves_entry_agent_and_business_sources(
    conversation_database: str, stored_conversation: ConversationIntegrityScenario
) -> None:
    scenario = stored_conversation
    original, repository = scenario.created, scenario.repository
    assembly = scenario.source.assembly
    entry_history = scenario.source.administration.repository.history(original.configuration_id)
    entry_events = scenario.source.administration.repository.events(original.configuration_id)
    runner = ConversationMigrationRunner(conversation_database)
    runner.up()
    runner.up()
    assert repository.get(original.id) == original
    runner.down()
    assert not runner.is_applied()
    assert (
        scenario.source.administration.repository.history(original.configuration_id)
        == entry_history
    )
    assert (
        scenario.source.administration.repository.events(original.configuration_id) == entry_events
    )
    assert (
        assembly.service.repository.version(original.agent_id, original.agent_version_id)
        == assembly.frozen
    )
    assert (
        assembly.source.services.publications.repository.publication(assembly.publication.id)
        == assembly.publication
    )
    assert (
        assembly.source.services.publications.modeling.version(
            assembly.source.version.business_id, assembly.source.version.id
        )
        == assembly.source.version
    )
    runner.up()
    assert runner.is_applied()
    assert repository.list_owned(original.owner_id, True, 100, 0) == ()
    repository.save(original, 0)
    assert repository.history(original.id) == (original,)


def test_unknown_conversation_downstream_reference_blocks_rollback_without_partial_history_loss(
    conversation_database: str, stored_conversation: ConversationIntegrityScenario
) -> None:
    scenario = stored_conversation
    original, repository = scenario.created, scenario.repository
    events = repository.events(original.id)
    with psycopg.connect(conversation_database) as connection:
        connection.execute(
            "CREATE TABLE platform_business.conversation_rollback_probe "
            "(conversation_id uuid REFERENCES platform_conversation.heads(id))"
        )
        connection.execute(
            "INSERT INTO platform_business.conversation_rollback_probe "
            "(conversation_id) VALUES (%s)",
            (original.id,),
        )
    try:
        with pytest.raises(psycopg.errors.DependentObjectsStillExist):
            ConversationMigrationRunner(conversation_database).down()
        assert ConversationMigrationRunner(conversation_database).is_applied()
        assert repository.get(original.id) == original
        assert repository.history(original.id) == (original,)
        assert repository.events(original.id) == events
    finally:
        with psycopg.connect(conversation_database) as connection:
            connection.execute("DROP TABLE platform_business.conversation_rollback_probe")
