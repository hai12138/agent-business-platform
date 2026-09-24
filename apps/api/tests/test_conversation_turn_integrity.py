"""Retained user messages and turns through public repository and migration boundaries."""

from dataclasses import dataclass
from typing import LiteralString
from uuid import uuid4

import psycopg
import pytest
from pydantic import ValidationError
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_agent_assembly_integrity import assembled_agent as assembled_agent
from test_agent_entry_authority import entry_authority as entry_authority
from test_agent_entry_configuration import entry_database as entry_database
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_conversation_integrity import ConversationIntegrityScenario
from test_conversation_integrity import stored_conversation as stored_conversation
from test_conversation_service import conversation_database as conversation_database
from test_conversation_turns import turn_database as turn_database
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.turn import ConversationTurns
from agent_platform_api.agent.turn_domain import (
    ConversationMessage,
    ConversationTurn,
    MessageRequest,
)
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.persistence.turn_migrations import TurnMigrationRunner
from agent_platform_api.persistence.turn_repository import PostgresTurnRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@dataclass(frozen=True)
class TurnIntegrityScenario:
    source: ConversationIntegrityScenario
    repository: PostgresTurnRepository
    service: ConversationTurns
    turn: ConversationTurn
    message: ConversationMessage


@pytest.fixture
def stored_turn(
    turn_database: str, stored_conversation: ConversationIntegrityScenario
) -> TurnIntegrityScenario:
    source = stored_conversation
    repository = PostgresTurnRepository(turn_database)
    service = ConversationTurns(repository, source.service)
    turn = service.send(
        source.created.id,
        MessageRequest(
            expected_conversation_revision=source.created.revision,
            idempotency_key="retained-message",
            text="A retained user message, not permission or confirmed business intent.",
        ),
        subject=source.source.assembly.source.other,
        trace_id=uuid4(),
    )
    return TurnIntegrityScenario(
        source, repository, service, turn, repository.messages(source.created.id, 100, 0)[0]
    )


@pytest.mark.parametrize(
    "forgery",
    [
        "owner",
        "conversation_revision",
        "exact_version",
        "agent_hash",
        "message_assoc",
        "input_hash",
        "archived_conversation",
    ],
)
def test_turn_rejects_forged_owner_source_message_and_input_without_erasing_prior_input(
    stored_turn: TurnIntegrityScenario, forgery: str
) -> None:
    scenario = stored_turn
    original, repository = scenario.turn, scenario.repository
    events = repository.events(original.id)
    proposed = original.model_copy(
        update={"id": uuid4(), "message_id": uuid4(), "idempotency_key": "forged-message"}
    )
    message = scenario.message.model_copy(
        update={"id": proposed.message_id, "turn_id": proposed.id}
    )
    if forgery == "owner":
        nonhuman = scenario.source.source.identities.create_service_identity(
            name="Not a turn owner"
        )
        proposed = proposed.model_copy(update={"owner_id": nonhuman.id})
        message = message.model_copy(update={"owner_id": nonhuman.id})
    elif forgery == "conversation_revision":
        proposed = proposed.model_copy(update={"conversation_revision": 2})
    elif forgery == "exact_version":
        assembly = scenario.source.source.assembly
        different = assembly.service.freeze(
            assembly.draft.id,
            assembly.draft.revision,
            subject=assembly.source.subject,
            trace_id=uuid4(),
        )
        proposed = proposed.model_copy(
            update={"agent_version_id": different.id, "agent_hash": different.integrity_hash}
        )
    elif forgery == "agent_hash":
        proposed = proposed.model_copy(update={"agent_hash": "0" * 64})
    elif forgery == "message_assoc":
        message = message.model_copy(update={"turn_id": original.id})
    elif forgery == "archived_conversation":
        scenario.source.service.archive(
            original.conversation_id,
            1,
            subject=scenario.source.source.assembly.source.other,
            trace_id=uuid4(),
        )
    digest = snapshot_hash(
        MessageRequest(
            expected_conversation_revision=proposed.conversation_revision,
            idempotency_key=proposed.idempotency_key,
            text=message.text,
        ).model_dump(mode="json")
    )
    proposed = proposed.model_copy(
        update={"input_hash": "0" * 64 if forgery == "input_hash" else digest}
    )
    if forgery in ("message_assoc", "input_hash"):
        with pytest.raises(AgentError, match="turn_integrity_conflict"):
            repository.accept(proposed, message)
    else:
        with pytest.raises(psycopg.IntegrityError):
            repository.accept(proposed, message)
    with pytest.raises(AgentError, match="turn_not_found"):
        repository.get(proposed.id)
    assert repository.existing(proposed.conversation_id, proposed.idempotency_key) is None
    assert repository.get(original.id) == original
    assert repository.history(original.id) == (original,)
    assert repository.events(original.id) == events
    assert repository.messages(original.conversation_id, 100, 0) == (scenario.message,)


def test_repository_never_persists_a_caller_nominated_system_message(
    stored_turn: TurnIntegrityScenario,
) -> None:
    scenario = stored_turn
    turn = scenario.turn.model_copy(
        update={"id": uuid4(), "message_id": uuid4(), "idempotency_key": "role-forgery"}
    )
    message = scenario.message.model_copy(
        update={"id": turn.message_id, "turn_id": turn.id, "role": "system"}
    )
    turn = turn.model_copy(
        update={
            "input_hash": snapshot_hash(
                MessageRequest(
                    expected_conversation_revision=turn.conversation_revision,
                    idempotency_key=turn.idempotency_key,
                    text=message.text,
                ).model_dump(mode="json")
            )
        }
    )
    with pytest.raises(ValidationError):
        scenario.repository.accept(turn, message)
    assert scenario.repository.existing(turn.conversation_id, turn.idempotency_key) is None
    assert scenario.repository.messages(turn.conversation_id, 100, 0) == (scenario.message,)


@pytest.mark.parametrize("operation", ["accept", "cancel"])
def test_turn_outbox_failure_atomically_rolls_back_message_head_and_history(
    turn_database: str, stored_turn: TurnIntegrityScenario, operation: str
) -> None:
    scenario = stored_turn
    original, repository = scenario.turn, scenario.repository
    owner = scenario.source.source.assembly.source.other
    events = repository.events(original.id)
    request = MessageRequest(
        expected_conversation_revision=original.conversation_revision,
        idempotency_key="after-outbox-recovery",
        text="No partial turn survives an event failure.",
    )
    with psycopg.connect(turn_database) as connection:
        connection.execute(
            "ALTER TABLE platform_conversation.turn_outbox "
            "ADD CONSTRAINT fixture_reject_turn_event CHECK (false) NOT VALID"
        )
    try:
        with pytest.raises(psycopg.errors.CheckViolation):
            if operation == "accept":
                scenario.service.send(
                    original.conversation_id, request, subject=owner, trace_id=uuid4()
                )
            else:
                scenario.service.cancel(
                    original.conversation_id, original.id, 1, subject=owner, trace_id=uuid4()
                )
        assert repository.get(original.id) == original
        assert repository.history(original.id) == (original,)
        assert repository.events(original.id) == events
        assert repository.messages(original.conversation_id, 100, 0) == (scenario.message,)
        assert repository.existing(original.conversation_id, request.idempotency_key) is None
    finally:
        with psycopg.connect(turn_database) as connection:
            connection.execute(
                "ALTER TABLE platform_conversation.turn_outbox "
                "DROP CONSTRAINT fixture_reject_turn_event"
            )
    if operation == "accept":
        accepted = scenario.service.send(
            original.conversation_id, request, subject=owner, trace_id=uuid4()
        )
        assert repository.existing(original.conversation_id, request.idempotency_key) == accepted
        assert repository.history(accepted.id) == (accepted,)
        assert len(repository.events(accepted.id)) == 1
        messages = repository.messages(original.conversation_id, 100, 0)
        assert len(messages) == 2 and messages[0] == scenario.message
        assert messages[1].turn_id == accepted.id and messages[1].text == request.text
    else:
        cancelled = scenario.service.cancel(
            original.conversation_id, original.id, 1, subject=owner, trace_id=uuid4()
        )
        assert repository.history(original.id) == (original, cancelled)
        assert len(repository.events(original.id)) == len(events) + 1
        assert repository.messages(original.conversation_id, 100, 0) == (scenario.message,)
    assert scenario.source.repository.get(original.conversation_id) == scenario.source.created


def test_turn_message_and_revision_evidence_remain_immutable_after_cancellation(
    turn_database: str, stored_turn: TurnIntegrityScenario
) -> None:
    scenario = stored_turn
    original, repository = scenario.turn, scenario.repository
    cancelled = scenario.service.cancel(
        original.conversation_id,
        original.id,
        1,
        subject=scenario.source.source.assembly.source.other,
        trace_id=uuid4(),
    )
    events = repository.events(original.id)
    statements: tuple[LiteralString, ...] = (
        "UPDATE platform_conversation.messages SET payload=payload WHERE turn_id=%s",
        "DELETE FROM platform_conversation.messages WHERE turn_id=%s",
        "UPDATE platform_conversation.turn_revisions SET input_hash=input_hash WHERE turn_id=%s",
        "DELETE FROM platform_conversation.turn_revisions WHERE turn_id=%s",
        "UPDATE platform_conversation.turn_outbox SET actor_id=actor_id WHERE turn_id=%s",
        "DELETE FROM platform_conversation.turn_outbox WHERE turn_id=%s",
        "DELETE FROM platform_conversation.turns WHERE id=%s",
    )
    for statement in statements:
        with pytest.raises(psycopg.DatabaseError), psycopg.connect(turn_database) as connection:
            connection.execute(statement, (original.id,))
        assert repository.get(original.id) == cancelled
        assert repository.history(original.id) == (original, cancelled)
        assert repository.events(original.id) == events
        assert repository.messages(original.conversation_id, 100, 0) == (scenario.message,)
    with pytest.raises(psycopg.DatabaseError), psycopg.connect(turn_database) as connection:
        connection.execute(
            "TRUNCATE platform_conversation.turn_outbox, platform_conversation.turn_revisions, "
            "platform_conversation.messages, platform_conversation.turns"
        )
    assert repository.history(original.id) == (original, cancelled)
    assert repository.events(original.id) == events
    assert repository.messages(original.conversation_id, 100, 0) == (scenario.message,)


def test_turn_migration_up_down_up_retains_parent_conversation_and_entry_history(
    turn_database: str, stored_turn: TurnIntegrityScenario
) -> None:
    scenario = stored_turn
    original, repository = scenario.turn, scenario.repository
    parent = scenario.source.created
    parent_history = scenario.source.repository.history(parent.id)
    parent_events = scenario.source.repository.events(parent.id)
    entry = scenario.source.source.administration.repository.get(parent.configuration_id)
    runner = TurnMigrationRunner(turn_database)
    runner.up()
    runner.up()
    assert repository.get(original.id) == original
    runner.down()
    assert not runner.is_applied()
    assert scenario.source.repository.get(parent.id) == parent
    assert scenario.source.repository.history(parent.id) == parent_history
    assert scenario.source.repository.events(parent.id) == parent_events
    assert scenario.source.source.administration.repository.get(parent.configuration_id) == entry
    runner.up()
    assert runner.is_applied()
    assert repository.messages(parent.id, 100, 0) == ()
    repository.accept(original, scenario.message)
    assert repository.history(original.id) == (original,)
    assert repository.messages(parent.id, 100, 0) == (scenario.message,)


def test_unknown_turn_downstream_fk_blocks_migration_without_partial_history_loss(
    turn_database: str, stored_turn: TurnIntegrityScenario
) -> None:
    scenario = stored_turn
    original, repository = scenario.turn, scenario.repository
    events = repository.events(original.id)
    with psycopg.connect(turn_database) as connection:
        connection.execute(
            "CREATE TABLE platform_business.turn_rollback_probe "
            "(turn_id uuid REFERENCES platform_conversation.turns(id))"
        )
        connection.execute(
            "INSERT INTO platform_business.turn_rollback_probe (turn_id) VALUES (%s)",
            (original.id,),
        )
    try:
        with pytest.raises(psycopg.errors.DependentObjectsStillExist):
            TurnMigrationRunner(turn_database).down()
        assert TurnMigrationRunner(turn_database).is_applied()
        assert repository.get(original.id) == original
        assert repository.history(original.id) == (original,)
        assert repository.events(original.id) == events
        assert repository.messages(original.conversation_id, 100, 0) == (scenario.message,)
        assert scenario.source.repository.get(original.conversation_id) == scenario.source.created
    finally:
        with psycopg.connect(turn_database) as connection:
            connection.execute("DROP TABLE platform_business.turn_rollback_probe")
