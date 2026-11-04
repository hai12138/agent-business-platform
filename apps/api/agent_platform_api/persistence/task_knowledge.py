"""Append-only task knowledge read evidence; task/instance state is never changed."""

from contextlib import AbstractContextManager
from uuid import UUID

from psycopg.types.json import Jsonb

from agent_platform_api.runtime.task_knowledge import NodeKnowledgeEvidence

from .connection import platform_connection
from .content_repository import PostgresContentRepository


class PostgresTaskKnowledge:
    def __init__(self, content: PostgresContentRepository) -> None:
        self.content, self.dsn = content, content.dsn

    def transaction(self) -> AbstractContextManager[None]:
        return self.content.transaction()

    def existing(self, task: UUID, actor: UUID, key: UUID) -> NodeKnowledgeEvidence | None:
        with platform_connection(self.dsn) as connection:
            row = connection.execute(
                "SELECT payload FROM platform_runtime.knowledge_reads "
                "WHERE task_id=%s AND actor_id=%s AND idempotency_key=%s",
                (task, actor, key),
            ).fetchone()
        return NodeKnowledgeEvidence.model_validate(row[0]) if row else None

    def save(self, value: NodeKnowledgeEvidence) -> None:
        event = self.content.event(
            "runtime.knowledge_read", value.configuration.task_id, value.actor_id, value.trace_id
        )
        with platform_connection(self.dsn) as connection:
            connection.execute(
                "INSERT INTO platform_runtime.knowledge_reads "
                "(id,task_id,actor_id,idempotency_key,payload,event_id) VALUES (%s,%s,%s,%s,%s,%s)",
                (
                    value.id,
                    value.configuration.task_id,
                    value.actor_id,
                    value.idempotency_key,
                    Jsonb(value.model_dump(mode="json")),
                    event,
                ),
            )
