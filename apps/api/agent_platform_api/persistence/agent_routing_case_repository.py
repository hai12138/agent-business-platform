from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.routing_case_domain import (
    AgentRoutingCaseGeneration,
    AgentRoutingCaseGenerationEvent,
    AgentRoutingCaseGenerationResult,
    RoutingCaseOperation,
)
from agent_platform_api.business.domain import Definition
from agent_platform_api.business.version import snapshot_hash

from .connection import platform_connection

_CONFLICT = "routing_case_generation_integrity_conflict"


class PostgresAgentRoutingCaseRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self._dsn):
            yield

    @staticmethod
    def _verify(value: Definition, integrity_hash: str) -> None:
        payload = value.model_dump(mode="json")
        if (
            payload.get("integrity_hash") != integrity_hash
            or snapshot_hash(payload) != integrity_hash
        ):
            raise AgentError(_CONFLICT)

    @classmethod
    def _generation(
        cls, payload: dict[str, object], integrity_hash: str
    ) -> AgentRoutingCaseGeneration:
        value = AgentRoutingCaseGeneration.model_validate(payload)
        cls._verify(value, integrity_hash)
        return value

    def generation(self, identifier: UUID) -> AgentRoutingCaseGeneration:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload,integrity_hash FROM platform_agent.routing_case_generations "
                "WHERE id=%s",
                (identifier,),
            ).fetchone()
        if row is None:
            raise AgentError("routing_case_generation_not_found")
        return self._generation(row[0], row[1])

    def existing(
        self, configuration_id: UUID, actor_id: UUID, key: str
    ) -> AgentRoutingCaseGeneration | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload,integrity_hash FROM platform_agent.routing_case_generations "
                "WHERE configuration_id=%s AND actor_id=%s AND key=%s",
                (configuration_id, actor_id, key),
            ).fetchone()
        return self._generation(row[0], row[1]) if row else None

    def generations(
        self, configuration_id: UUID, actor_id: UUID, limit: int, offset: int
    ) -> tuple[AgentRoutingCaseGeneration, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT payload,integrity_hash FROM platform_agent.routing_case_generations "
                "WHERE configuration_id=%s AND actor_id=%s "
                "ORDER BY created_at DESC,id DESC LIMIT %s OFFSET %s",
                (configuration_id, actor_id, limit, offset),
            ).fetchall()
        return tuple(self._generation(row[0], row[1]) for row in rows)

    def has_pending(self, configuration_id: UUID, actor_id: UUID) -> bool:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT EXISTS (SELECT 1 FROM platform_agent.routing_case_generations g "
                "WHERE g.configuration_id=%s AND g.actor_id=%s AND NOT EXISTS ("
                "SELECT 1 FROM platform_agent.routing_case_results r WHERE r.generation_id=g.id))",
                (configuration_id, actor_id),
            ).fetchone()
        return bool(row and row[0])

    def _event(
        self,
        connection: object,
        generation_id: UUID,
        operation: RoutingCaseOperation,
        actor_id: UUID,
        trace_id: UUID,
        occurred_at: datetime,
    ) -> None:
        event = AgentRoutingCaseGenerationEvent(
            id=uuid4(),
            generation_id=generation_id,
            operation=operation,
            actor_id=actor_id,
            trace_id=trace_id,
            occurred_at=occurred_at,
        )
        connection.execute(  # type: ignore[attr-defined]
            "INSERT INTO platform_agent.routing_case_outbox "
            "(id,generation_id,operation,actor_id,trace_id,payload) VALUES (%s,%s,%s,%s,%s,%s)",
            (
                event.id,
                event.generation_id,
                event.operation,
                event.actor_id,
                event.trace_id,
                Jsonb(event.model_dump(mode="json")),
            ),
        )

    def add_generation(self, generation: AgentRoutingCaseGeneration) -> None:
        generation = self._generation(generation.model_dump(mode="json"), generation.integrity_hash)
        with platform_connection(self._dsn) as connection:
            if self.existing(
                generation.configuration_id, generation.actor_id, generation.idempotency_key
            ):
                raise AgentError("routing_case_generation_idempotency_conflict")
            connection.execute(
                "INSERT INTO platform_agent.routing_case_generations "
                "(id,configuration_id,configuration_revision,configuration_digest,agent_id,"
                "agent_version_id,agent_hash,actor_id,trace_id,key,created_at,integrity_hash,"
                "payload) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    generation.id,
                    generation.configuration_id,
                    generation.configuration_revision,
                    generation.configuration_digest,
                    generation.agent_id,
                    generation.agent_version_id,
                    generation.agent_hash,
                    generation.actor_id,
                    generation.trace_id,
                    generation.idempotency_key,
                    generation.created_at,
                    generation.integrity_hash,
                    Jsonb(generation.model_dump(mode="json")),
                ),
            )
            self._event(
                connection, generation.id, "runtime.routing_case_generation_requested",
                generation.actor_id, generation.trace_id, generation.created_at,
            )

    def result(self, generation_id: UUID) -> AgentRoutingCaseGenerationResult | None:
        with platform_connection(self._dsn) as connection:
            self.generation(generation_id)
            row = connection.execute(
                "SELECT payload,integrity_hash FROM platform_agent.routing_case_results "
                "WHERE generation_id=%s",
                (generation_id,),
            ).fetchone()
        if row is None:
            return None
        value = AgentRoutingCaseGenerationResult.model_validate(row[0])
        self._verify(value, row[1])
        return value

    def add_result(self, result: AgentRoutingCaseGenerationResult) -> None:
        result = AgentRoutingCaseGenerationResult.model_validate(result.model_dump(mode="json"))
        self._verify(result, result.integrity_hash)
        with platform_connection(self._dsn) as connection:
            generation = self.generation(result.generation_id)
            connection.execute(
                "INSERT INTO platform_agent.routing_case_results "
                "(id,generation_id,generation_hash,error_code,actor_id,trace_id,created_at,"
                "integrity_hash,payload) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    result.id,
                    result.generation_id,
                    result.generation_hash,
                    result.error_code,
                    result.actor_id,
                    result.trace_id,
                    result.created_at,
                    result.integrity_hash,
                    Jsonb(result.model_dump(mode="json")),
                ),
            )
            self._event(
                connection, generation.id, "runtime.routing_case_generation_completed",
                result.actor_id, result.trace_id, result.created_at,
            )
