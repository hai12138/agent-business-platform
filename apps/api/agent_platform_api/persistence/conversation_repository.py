from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb

from agent_platform_api.agent.conversation_domain import (
    Conversation,
    ConversationEvent,
    ConversationRequest,
)
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.business.version import snapshot_hash

from .connection import platform_connection


class PostgresConversationRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self._dsn):
            yield

    @staticmethod
    def _conversation(payload: dict[str, object], request_hash: str) -> Conversation:
        conversation = Conversation.model_validate(payload)
        request = ConversationRequest(
            configuration_id=conversation.configuration_id,
            channel=conversation.channel,
            title=conversation.title,
            idempotency_key=conversation.idempotency_key,
        )
        calculated = snapshot_hash(
            {"request": request.model_dump(mode="json"), "mode": conversation.mode}
        )
        if conversation.request_hash != request_hash or calculated != request_hash:
            raise AgentError("conversation_integrity_conflict")
        return conversation

    def get(self, identifier: UUID) -> Conversation:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload,request_hash FROM platform_conversation.heads WHERE id=%s",
                (identifier,),
            ).fetchone()
        if row is None:
            raise AgentError("conversation_not_found")
        return self._conversation(row[0], row[1])

    def existing(self, owner_id: UUID, key: str) -> Conversation | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload,request_hash FROM platform_conversation.heads "
                "WHERE owner_id=%s AND key=%s",
                (owner_id, key),
            ).fetchone()
        return self._conversation(row[0], row[1]) if row else None

    def list_owned(
        self,
        owner_id: UUID,
        include_archived: bool,
        limit: int,
        offset: int,
        agent_id: UUID | None = None,
        mode: str | None = None,
        newest: bool = False,
        channels: tuple[str, ...] | None = None,
    ) -> tuple[Conversation, ...]:
        order = "created_at DESC,id DESC" if newest else "created_at,id"
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT payload,request_hash FROM platform_conversation.heads "
                "WHERE owner_id=%s AND (%s OR status='active') "
                "AND (%s::uuid IS NULL OR agent_id=%s::uuid) "
                "AND (%s::text IS NULL OR mode=%s::text) "
                "AND (%s::text[] IS NULL OR channel = ANY(%s::text[])) "
                f"ORDER BY {order} LIMIT %s OFFSET %s",
                (
                    owner_id,
                    include_archived,
                    agent_id,
                    agent_id,
                    mode,
                    mode,
                    None if channels is None else list(channels),
                    None if channels is None else list(channels),
                    limit,
                    offset,
                ),  # fmt: skip
            ).fetchall()
        return tuple(self._conversation(row[0], row[1]) for row in rows)

    def save(self, conversation: Conversation, expected: int) -> None:
        payload = conversation.model_dump(mode="json")
        self._conversation(payload, conversation.request_hash)
        if expected < 0 or conversation.revision != expected + 1:
            raise AgentError("conversation_revision_conflict")
        with platform_connection(self._dsn) as connection:
            if expected == 0:
                if conversation.status != "active":
                    raise AgentError("conversation_revision_conflict")
                if self.existing(conversation.owner_id, conversation.idempotency_key) is not None:
                    raise AgentError("conversation_idempotency_conflict")
                if connection.execute(
                    "SELECT id FROM platform_conversation.heads WHERE id=%s", (conversation.id,)
                ).fetchone():
                    raise AgentError("conversation_revision_conflict")
                connection.execute(
                    "INSERT INTO platform_conversation.heads "
                    "(id,owner_id,agent_id,agent_version_id,agent_hash,configuration_id,"
                    "entry_revision,entry_digest,mode,channel,title,key,request_hash,status,"
                    "revision,created_at,updated_at,payload) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (
                        conversation.id,
                        conversation.owner_id,
                        conversation.agent_id,
                        conversation.agent_version_id,
                        conversation.agent_hash,
                        conversation.configuration_id,
                        conversation.entry_revision,
                        conversation.entry_digest,
                        conversation.mode,
                        conversation.channel,
                        conversation.title,
                        conversation.idempotency_key,
                        conversation.request_hash,
                        conversation.status,
                        conversation.revision,
                        conversation.created_at,
                        conversation.updated_at,
                        Jsonb(payload),
                    ),
                )
            else:
                previous = self.get(conversation.id)
                mutable = {"status", "revision", "trace_id", "updated_at"}
                if (
                    previous.revision != expected
                    or previous.status != "active"
                    or conversation.status != "archived"
                    or previous.model_dump(exclude=mutable)
                    != conversation.model_dump(exclude=mutable)
                ):
                    raise AgentError("conversation_revision_conflict")
                changed = connection.execute(
                    "UPDATE platform_conversation.heads "
                    "SET status=%s,revision=%s,updated_at=%s,payload=%s "
                    "WHERE id=%s AND revision=%s",
                    (
                        conversation.status,
                        conversation.revision,
                        conversation.updated_at,
                        Jsonb(payload),
                        conversation.id,
                        expected,
                    ),
                )
                if changed.rowcount != 1:
                    raise AgentError("conversation_revision_conflict")
            connection.execute(
                "INSERT INTO platform_conversation.conversation_revisions "
                "(conversation_id,revision,owner_id,request_hash,payload) VALUES (%s,%s,%s,%s,%s)",
                (
                    conversation.id,
                    conversation.revision,
                    conversation.owner_id,
                    conversation.request_hash,
                    Jsonb(payload),
                ),
            )
            event = ConversationEvent(
                id=uuid4(),
                conversation_id=conversation.id,
                revision=conversation.revision,
                operation="conversation.created" if expected == 0 else "conversation.archived",
                actor_id=conversation.owner_id,
                trace_id=conversation.trace_id,
                occurred_at=datetime.now(UTC),
            )
            connection.execute(
                "INSERT INTO platform_conversation.outbox "
                "(id,conversation_id,revision,actor_id,payload) VALUES (%s,%s,%s,%s,%s)",
                (
                    event.id,
                    event.conversation_id,
                    event.revision,
                    event.actor_id,
                    Jsonb(event.model_dump(mode="json")),
                ),
            )

    def history(self, identifier: UUID) -> tuple[Conversation, ...]:
        with platform_connection(self._dsn) as connection:
            self.get(identifier)
            rows = connection.execute(
                "SELECT payload,request_hash FROM platform_conversation.conversation_revisions "
                "WHERE conversation_id=%s ORDER BY revision",
                (identifier,),
            ).fetchall()
        return tuple(self._conversation(row[0], row[1]) for row in rows)

    def events(self, identifier: UUID) -> tuple[ConversationEvent, ...]:
        with platform_connection(self._dsn) as connection:
            self.get(identifier)
            rows = connection.execute(
                "SELECT payload FROM platform_conversation.outbox "
                "WHERE conversation_id=%s ORDER BY sequence",
                (identifier,),
            ).fetchall()
        return tuple(ConversationEvent.model_validate(row[0]) for row in rows)
