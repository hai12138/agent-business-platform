from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb

from agent_platform_api.analyst.domain import (
    AnalystConfirmation,
    AnalystConversation,
    AnalystError,
    AnalystEvent,
    AnalystMessage,
    StoredAnalystTurn,
    parse_analyst_turn,
)
from agent_platform_api.business.version import snapshot_hash

from .connection import platform_connection


class PostgresAnalystRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self._dsn):
            yield

    @staticmethod
    def _conversation(payload: object) -> AnalystConversation:
        result = AnalystConversation.model_validate(payload)
        if snapshot_hash(result.request.model_dump(mode="json")) != result.request_hash:
            raise AnalystError("analyst_integrity_conflict")
        return result

    @staticmethod
    def _turn(payload: object) -> StoredAnalystTurn:
        result = parse_analyst_turn(payload)
        if snapshot_hash(result.request.model_dump(mode="json")) != result.input_hash:
            raise AnalystError("analyst_integrity_conflict")
        if result.job is not None and (
            result.job.turn_id != result.id
            or result.job.context.business_id != result.business_id
            or result.job.context.business_revision != result.request.expected_business_revision
            or result.job.context.message.id != result.message_id
            or result.job.context.message.text != result.request.text
            or snapshot_hash(result.job.context.model_dump(mode="json")) != result.job.context_hash
        ):
            raise AnalystError("analyst_integrity_conflict")
        return result

    def get(self, identifier: UUID) -> AnalystConversation:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload FROM platform_business.analyst_conversations WHERE id=%s",
                (identifier,),
            ).fetchone()
        if row is None:
            raise AnalystError("analyst_conversation_not_found")
        return self._conversation(row[0])

    def for_business(self, business_id: UUID, owner_id: UUID) -> tuple[AnalystConversation, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT payload FROM platform_business.analyst_conversations "
                "WHERE business_id=%s AND owner_id=%s "
                "ORDER BY (payload->>'created_at')::timestamptz DESC,id DESC LIMIT 50",
                (business_id, owner_id),
            ).fetchall()
        return tuple(self._conversation(row[0]) for row in rows)

    def existing(self, owner_id: UUID, key: str) -> AnalystConversation | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload FROM platform_business.analyst_conversations "
                "WHERE owner_id=%s AND key=%s",
                (owner_id, key),
            ).fetchone()
        return self._conversation(row[0]) if row else None

    def create(self, conversation: AnalystConversation) -> None:
        self._conversation(conversation.model_dump())
        if conversation.status != "active" or conversation.revision != 1:
            raise AnalystError("analyst_conversation_revision_conflict")
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_business.analyst_conversations "
                "(id,owner_id,business_id,key,revision,status,payload) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (
                    conversation.id,
                    conversation.owner_id,
                    conversation.business_id,
                    conversation.request.idempotency_key,
                    conversation.revision,
                    conversation.status,
                    Jsonb(conversation.model_dump(mode="json")),
                ),
            )
            connection.execute(
                "INSERT INTO platform_business.analyst_outbox "
                "(id,conversation_id,owner_id,operation,trace_id) VALUES (%s,%s,%s,%s,%s)",
                (
                    uuid4(),
                    conversation.id,
                    conversation.owner_id,
                    "analyst.created",
                    conversation.trace_id,
                ),
            )

    def archive(self, conversation: AnalystConversation, expected: int) -> None:
        self._conversation(conversation.model_dump())
        if conversation.status != "archived" or conversation.revision != expected + 1:
            raise AnalystError("analyst_conversation_revision_conflict")
        with platform_connection(self._dsn) as connection:
            changed = connection.execute(
                "UPDATE platform_business.analyst_conversations "
                "SET revision=%s,status=%s,payload=%s WHERE id=%s AND revision=%s AND status=%s",
                (
                    conversation.revision,
                    conversation.status,
                    Jsonb(conversation.model_dump(mode="json")),
                    conversation.id,
                    expected,
                    "active",
                ),
            )
            if changed.rowcount != 1:
                raise AnalystError("analyst_conversation_revision_conflict")
            connection.execute(
                "INSERT INTO platform_business.analyst_archives "
                "(conversation_id,owner_id,revision,payload) VALUES (%s,%s,%s,%s)",
                (
                    conversation.id,
                    conversation.owner_id,
                    conversation.revision,
                    Jsonb(conversation.model_dump(mode="json")),
                ),
            )
            connection.execute(
                "INSERT INTO platform_business.analyst_outbox "
                "(id,conversation_id,owner_id,revision,operation,trace_id) "
                "VALUES (%s,%s,%s,%s,%s,%s)",
                (
                    uuid4(),
                    conversation.id,
                    conversation.owner_id,
                    conversation.revision,
                    "analyst.archived",
                    conversation.trace_id,
                ),
            )

    def archive_record(self, conversation_id: UUID) -> AnalystConversation | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload FROM platform_business.analyst_archives WHERE conversation_id=%s",
                (conversation_id,),
            ).fetchone()
        return self._conversation(row[0]) if row else None

    def turn(self, conversation_id: UUID, identifier: UUID) -> StoredAnalystTurn:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload FROM platform_business.analyst_turns "
                "WHERE conversation_id=%s AND id=%s",
                (conversation_id, identifier),
            ).fetchone()
        if row is None:
            raise AnalystError("analyst_turn_not_found")
        return self._turn(row[0])

    def existing_turn(self, conversation_id: UUID, key: str) -> StoredAnalystTurn | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload FROM platform_business.analyst_turns "
                "WHERE conversation_id=%s AND key=%s",
                (conversation_id, key),
            ).fetchone()
        return self._turn(row[0]) if row else None

    def has_open_turn(self, conversation_id: UUID) -> bool:
        # The application mutation transaction holds the shared security latch;
        # the check and new accepted Turn insertion therefore serialize together.
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT EXISTS(SELECT 1 FROM platform_business.analyst_turns "
                "WHERE conversation_id=%s AND status IN (%s,%s))",
                (conversation_id, "accepted", "generating"),
            ).fetchone()
        return bool(row and row[0])

    def pending(
        self, limit: int = 100, after: UUID | None = None
    ) -> tuple[StoredAnalystTurn, ...]:
        """Trusted delivery input, not an owner-visible cross-conversation listing."""
        return self._pending(limit, None, after)

    def pending_provider(
        self, identifiers: tuple[UUID, ...], limit: int = 100
    ) -> tuple[StoredAnalystTurn, ...]:
        if not identifiers:
            return ()
        if len(identifiers) > 100 or len(set(identifiers)) != len(identifiers):
            raise AnalystError("analyst_invalid_delivery_limit")
        return self._pending(limit, identifiers)

    def _pending(
        self, limit: int, identifiers: tuple[UUID, ...] | None, after: UUID | None = None
    ) -> tuple[StoredAnalystTurn, ...]:
        if type(limit) is not int or not 1 <= limit <= 100:
            raise AnalystError("analyst_invalid_delivery_limit")
        cursor = (
            "AND (%s::uuid IS NULL OR e.sequence > ("
            "SELECT cursor.sequence FROM platform_business.analyst_outbox cursor "
            "WHERE cursor.turn_id=%s AND cursor.operation=%s)) "
        )
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT t.payload FROM platform_business.analyst_turns AS t "
                "JOIN platform_business.analyst_conversations AS c ON c.id=t.conversation_id "
                "JOIN platform_business.analyst_outbox AS e ON e.turn_id=t.id "
                "AND e.conversation_id=t.conversation_id AND e.owner_id=t.owner_id "
                "AND e.revision=t.revision AND e.operation=%s "
                "WHERE t.status=%s AND c.status=%s "
                + ("AND t.id=ANY(%s) " if identifiers is not None else "")
                + cursor
                + "ORDER BY e.sequence LIMIT %s",
                (
                    "analyst.accepted",
                    "accepted",
                    "active",
                    *( (list(identifiers),) if identifiers is not None else () ),
                    after,
                    after,
                    "analyst.accepted",
                    limit,
                ),
            ).fetchall()
        return tuple(self._turn(row[0]) for row in rows)

    def save_turn(
        self, turn: StoredAnalystTurn, expected: int, message: AnalystMessage | None = None
    ) -> None:
        self._turn(turn.model_dump())
        if turn.revision != expected + 1:
            raise AnalystError("analyst_turn_revision_conflict")
        with platform_connection(self._dsn) as connection:
            if expected == 0:
                if turn.status != "accepted" or message is None or message.role != "user":
                    raise AnalystError("analyst_turn_revision_conflict")
                connection.execute(
                    "INSERT INTO platform_business.analyst_turns "
                    "(id,conversation_id,owner_id,business_id,business_revision,key,"
                    "revision,status,payload) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (
                        turn.id,
                        turn.conversation_id,
                        turn.owner_id,
                        turn.business_id,
                        turn.request.expected_business_revision,
                        turn.request.idempotency_key,
                        turn.revision,
                        turn.status,
                        Jsonb(turn.model_dump(mode="json")),
                    ),
                )
            else:
                changed = connection.execute(
                    "UPDATE platform_business.analyst_turns SET revision=%s,status=%s,payload=%s "
                    "WHERE id=%s AND conversation_id=%s AND revision=%s",
                    (
                        turn.revision,
                        turn.status,
                        Jsonb(turn.model_dump(mode="json")),
                        turn.id,
                        turn.conversation_id,
                        expected,
                    ),
                )
                if changed.rowcount != 1:
                    raise AnalystError("analyst_turn_revision_conflict")
            connection.execute(
                "INSERT INTO platform_business.analyst_turn_revisions "
                "(turn_id,revision,payload) VALUES (%s,%s,%s)",
                (turn.id, turn.revision, Jsonb(turn.model_dump(mode="json"))),
            )
            if message is not None:
                connection.execute(
                    "INSERT INTO platform_business.analyst_messages "
                    "(id,conversation_id,turn_id,owner_id,role,payload) VALUES (%s,%s,%s,%s,%s,%s)",
                    (
                        message.id,
                        message.conversation_id,
                        message.turn_id,
                        message.owner_id,
                        message.role,
                        Jsonb(message.model_dump(mode="json")),
                    ),
                )
            connection.execute(
                "INSERT INTO platform_business.analyst_outbox "
                "(id,conversation_id,owner_id,turn_id,revision,operation,trace_id) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (
                    uuid4(),
                    turn.conversation_id,
                    turn.owner_id,
                    turn.id,
                    turn.revision,
                    "analyst." + turn.status,
                    turn.trace_id,
                ),
            )

    def messages(self, conversation_id: UUID) -> tuple[AnalystMessage, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT payload FROM platform_business.analyst_messages "
                "WHERE conversation_id=%s ORDER BY sequence",
                (conversation_id,),
            ).fetchall()
        return tuple(AnalystMessage.model_validate(row[0]) for row in rows)

    def confirmation(self, conversation_id: UUID, key: str) -> AnalystConfirmation | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload FROM platform_business.analyst_confirmations "
                "WHERE conversation_id=%s AND key=%s",
                (conversation_id, key),
            ).fetchone()
        if row is None:
            return None
        result = AnalystConfirmation.model_validate(row[0])
        if result.request_hash != snapshot_hash(
            {"turn_id": str(result.turn_id), "request": result.request.model_dump(mode="json")}
        ):
            raise AnalystError("analyst_integrity_conflict")
        return result

    def context_messages(
        self, conversation_id: UUID, through_message_id: UUID, limit: int = 100
    ) -> tuple[AnalystMessage, ...]:
        if not 1 <= limit <= 100:
            raise AnalystError("analyst_invalid_context_limit")
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT payload FROM (SELECT sequence,payload "
                "FROM platform_business.analyst_messages WHERE conversation_id=%s "
                "AND sequence <= (SELECT sequence FROM platform_business.analyst_messages "
                "WHERE conversation_id=%s AND id=%s) "
                "ORDER BY sequence DESC LIMIT %s) AS bounded_history ORDER BY sequence",
                (conversation_id, conversation_id, through_message_id, limit),
            ).fetchall()
        return tuple(AnalystMessage.model_validate(row[0]) for row in rows)

    def confirm(self, confirmation: AnalystConfirmation) -> None:
        confirmation = AnalystConfirmation.model_validate(confirmation.model_dump())
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_business.analyst_confirmations "
                "(id,conversation_id,turn_id,business_id,proposal_id,actor_id,key,"
                "business_revision,payload) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    confirmation.id,
                    confirmation.conversation_id,
                    confirmation.turn_id,
                    confirmation.business_id,
                    confirmation.proposal_id,
                    confirmation.actor_id,
                    confirmation.request.idempotency_key,
                    confirmation.business_revision,
                    Jsonb(confirmation.model_dump(mode="json")),
                ),
            )

            connection.execute(
                "INSERT INTO platform_business.analyst_outbox "
                "(id,conversation_id,owner_id,operation,trace_id,confirmation_id) "
                "VALUES (%s,%s,%s,%s,%s,%s)",
                (
                    uuid4(),
                    confirmation.conversation_id,
                    confirmation.actor_id,
                    "analyst.confirmed",
                    confirmation.trace_id,
                    confirmation.id,
                ),
            )

    def events(self, conversation_id: UUID) -> tuple[AnalystEvent, ...]:
        with platform_connection(self._dsn) as connection:
            self.get(conversation_id)
            rows = connection.execute(
                "SELECT id,conversation_id,owner_id,turn_id,revision,confirmation_id,"
                "operation,trace_id,occurred_at FROM platform_business.analyst_outbox "
                "WHERE conversation_id=%s ORDER BY sequence",
                (conversation_id,),
            ).fetchall()
        return tuple(
            AnalystEvent(
                id=row[0],
                conversation_id=row[1],
                owner_id=row[2],
                turn_id=row[3],
                revision=row[4],
                confirmation_id=row[5],
                operation=row[6],
                trace_id=row[7],
                occurred_at=row[8],
            )
            for row in rows
        )
