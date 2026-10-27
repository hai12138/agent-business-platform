from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.turn_domain import (
    ConversationMessage,
    ConversationTurn,
    MessageRequest,
    TurnEvent,
    TurnOperation,
)
from agent_platform_api.business.version import snapshot_hash

from .connection import platform_connection


class PostgresTurnRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self._dsn):
            yield

    @staticmethod
    def _turn(
        payload: dict[str, object], input_hash: str, message_payload: dict[str, object]
    ) -> ConversationTurn:
        turn = ConversationTurn.model_validate(payload)
        message = ConversationMessage.model_validate(message_payload)
        request = MessageRequest(
            expected_conversation_revision=turn.conversation_revision,
            idempotency_key=turn.idempotency_key,
            text=message.text,
        )
        if (
            turn.input_hash != input_hash
            or snapshot_hash(request.model_dump(mode="json")) != input_hash
            or (
                message.id,
                message.turn_id,
                message.conversation_id,
                message.owner_id,
                message.created_at,
            )
            != (turn.message_id, turn.id, turn.conversation_id, turn.owner_id, turn.created_at)
        ):
            raise AgentError("turn_integrity_conflict")
        return turn

    def get(self, identifier: UUID) -> ConversationTurn:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT turn.payload,turn.input_hash,message.payload "
                "FROM platform_conversation.turns turn "
                "JOIN platform_conversation.messages message ON message.id=turn.message_id "
                "WHERE turn.id=%s",
                (identifier,),
            ).fetchone()
        if row is None:
            raise AgentError("turn_not_found")
        return self._turn(row[0], row[1], row[2])

    def pending_runtime(
        self, limit: int, after: UUID | None = None
    ) -> tuple[ConversationTurn, ...]:
        """Trusted bounded poll of committed ordinary messages; not a user listing."""
        if type(limit) is not int or not 1 <= limit <= 100:
            raise AgentError("invalid_runtime_turn_batch")
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT turn.payload,turn.input_hash,message.payload "
                "FROM platform_conversation.turns turn "
                "JOIN platform_conversation.heads conversation "
                "ON conversation.id=turn.conversation_id "
                "JOIN platform_conversation.messages message ON message.id=turn.message_id "
                "JOIN platform_conversation.turn_outbox event "
                "ON event.turn_id=turn.id AND event.revision=1 "
                "WHERE conversation.mode=%s AND conversation.status=%s AND turn.status=%s "
                "AND NOT EXISTS (SELECT 1 FROM platform_conversation.routing_claims claim "
                "WHERE claim.turn_id=turn.id) "
                "AND (%s::uuid IS NULL OR event.sequence > ("
                "SELECT cursor.sequence FROM platform_conversation.turn_outbox cursor "
                "WHERE cursor.turn_id=%s AND cursor.revision=1)) "
                "ORDER BY event.sequence LIMIT %s",
                ("runtime", "active", "accepted", after, after, limit),
            ).fetchall()
        return tuple(self._turn(row[0], row[1], row[2]) for row in rows)

    def existing(self, conversation_id: UUID, key: str) -> ConversationTurn | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT turn.payload,turn.input_hash,message.payload "
                "FROM platform_conversation.turns turn "
                "JOIN platform_conversation.messages message ON message.id=turn.message_id "
                "WHERE turn.conversation_id=%s AND turn.key=%s",
                (conversation_id, key),
            ).fetchone()
        return self._turn(row[0], row[1], row[2]) if row else None

    def message(self, identifier: UUID) -> ConversationMessage:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT turn.payload,turn.input_hash,message.payload "
                "FROM platform_conversation.messages message "
                "JOIN platform_conversation.turns turn ON turn.id=message.turn_id "
                "WHERE message.id=%s",
                (identifier,),
            ).fetchone()
        if row is None:
            raise AgentError("message_not_found")
        self._turn(row[0], row[1], row[2])
        return ConversationMessage.model_validate(row[2])

    def accept(self, turn: ConversationTurn, message: ConversationMessage) -> None:
        self._turn(turn.model_dump(mode="json"), turn.input_hash, message.model_dump(mode="json"))
        if turn.revision != 1 or turn.status != "accepted":
            raise AgentError("turn_revision_conflict")
        with platform_connection(self._dsn) as connection:
            if self.existing(turn.conversation_id, turn.idempotency_key) is not None:
                raise AgentError("turn_idempotency_conflict")
            if connection.execute(
                "SELECT id FROM platform_conversation.turns WHERE id=%s", (turn.id,)
            ).fetchone():
                raise AgentError("turn_revision_conflict")
            connection.execute(
                "INSERT INTO platform_conversation.turns "
                "(id,conversation_id,conversation_revision,owner_id,agent_version_id,agent_hash,"
                "message_id,key,input_hash,status,revision,created_at,updated_at,payload) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    turn.id,
                    turn.conversation_id,
                    turn.conversation_revision,
                    turn.owner_id,
                    turn.agent_version_id,
                    turn.agent_hash,
                    turn.message_id,
                    turn.idempotency_key,
                    turn.input_hash,
                    turn.status,
                    turn.revision,
                    turn.created_at,
                    turn.updated_at,
                    Jsonb(turn.model_dump(mode="json")),
                ),
            )
            connection.execute(
                "INSERT INTO platform_conversation.messages "
                "(id,conversation_id,turn_id,owner_id,payload) VALUES (%s,%s,%s,%s,%s)",
                (
                    message.id,
                    message.conversation_id,
                    message.turn_id,
                    message.owner_id,
                    Jsonb(message.model_dump(mode="json")),
                ),
            )
            self._record(turn)

    def save(self, turn: ConversationTurn, expected: int) -> None:
        turn = ConversationTurn.model_validate(turn.model_dump(mode="json"))
        if expected < 1 or turn.revision != expected + 1:
            raise AgentError("turn_revision_conflict")
        with platform_connection(self._dsn) as connection:
            previous = self.get(turn.id)
            mutable = {"status", "revision", "trace_id", "updated_at"}
            if (
                previous.revision != expected
                or (previous.status, turn.status)
                not in (
                    ("accepted", "routing"),
                    ("accepted", "cancelled"),
                    ("routing", "completed"),
                    ("routing", "failed"),
                    ("routing", "cancelled"),
                )
                or previous.model_dump(exclude=mutable) != turn.model_dump(exclude=mutable)
            ):
                raise AgentError("turn_revision_conflict")
            changed = connection.execute(
                "UPDATE platform_conversation.turns "
                "SET status=%s,revision=%s,updated_at=%s,payload=%s "
                "WHERE id=%s AND revision=%s",
                (
                    turn.status,
                    turn.revision,
                    turn.updated_at,
                    Jsonb(turn.model_dump(mode="json")),
                    turn.id,
                    expected,
                ),
            )
            if changed.rowcount != 1:
                raise AgentError("turn_revision_conflict")
            self._record(turn)

    def _record(self, turn: ConversationTurn) -> None:
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_conversation.turn_revisions "
                "(turn_id,revision,owner_id,input_hash,payload) VALUES (%s,%s,%s,%s,%s)",
                (
                    turn.id,
                    turn.revision,
                    turn.owner_id,
                    turn.input_hash,
                    Jsonb(turn.model_dump(mode="json")),
                ),
            )
            operations: dict[str, TurnOperation] = {
                "accepted": "turn.accepted",
                "routing": "turn.routing",
                "completed": "turn.completed",
                "failed": "turn.failed",
                "cancelled": "turn.cancelled",
            }
            event = TurnEvent(
                id=uuid4(),
                turn_id=turn.id,
                revision=turn.revision,
                operation=operations[turn.status],
                actor_id=turn.owner_id,
                trace_id=turn.trace_id,
                occurred_at=datetime.now(UTC),
            )
            connection.execute(
                "INSERT INTO platform_conversation.turn_outbox "
                "(id,turn_id,revision,actor_id,payload) VALUES (%s,%s,%s,%s,%s)",
                (
                    event.id,
                    turn.id,
                    turn.revision,
                    turn.owner_id,
                    Jsonb(event.model_dump(mode="json")),
                ),
            )

    def messages(
        self, conversation_id: UUID, limit: int, offset: int
    ) -> tuple[ConversationMessage, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT turn.payload,turn.input_hash,message.payload "
                "FROM platform_conversation.messages message "
                "JOIN platform_conversation.turns turn ON turn.id=message.turn_id "
                "WHERE message.conversation_id=%s ORDER BY message.sequence LIMIT %s OFFSET %s",
                (conversation_id, limit, offset),
            ).fetchall()
        result = []
        for row in rows:
            self._turn(row[0], row[1], row[2])
            result.append(ConversationMessage.model_validate(row[2]))
        return tuple(result)

    def history(self, identifier: UUID) -> tuple[ConversationTurn, ...]:
        with platform_connection(self._dsn) as connection:
            self.get(identifier)
            rows = connection.execute(
                "SELECT revision.payload,revision.input_hash,message.payload "
                "FROM platform_conversation.turn_revisions revision "
                "JOIN platform_conversation.turns turn ON turn.id=revision.turn_id "
                "JOIN platform_conversation.messages message ON message.id=turn.message_id "
                "WHERE revision.turn_id=%s ORDER BY revision.revision",
                (identifier,),
            ).fetchall()
        return tuple(self._turn(row[0], row[1], row[2]) for row in rows)

    def events(self, identifier: UUID) -> tuple[TurnEvent, ...]:
        with platform_connection(self._dsn) as connection:
            self.get(identifier)
            rows = connection.execute(
                "SELECT payload FROM platform_conversation.turn_outbox "
                "WHERE turn_id=%s ORDER BY sequence",
                (identifier,),
            ).fetchall()
        return tuple(TurnEvent.model_validate(row[0]) for row in rows)
