from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.instruction_repair_domain import (
    AgentInstructionRepair,
    AgentInstructionRepairEvent,
    AgentInstructionRepairResult,
    InstructionRepairOperation,
)
from agent_platform_api.business.domain import Definition
from agent_platform_api.business.version import snapshot_hash

from .connection import platform_connection

_CONFLICT = "instruction_repair_integrity_conflict"


class PostgresAgentInstructionRepairRepository:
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
    def _repair(cls, payload: dict[str, object], integrity_hash: str) -> AgentInstructionRepair:
        value = AgentInstructionRepair.model_validate(payload)
        cls._verify(value, integrity_hash)
        return value

    def repair(self, identifier: UUID) -> AgentInstructionRepair:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload,integrity_hash FROM platform_agent.instruction_repairs WHERE id=%s",
                (identifier,),
            ).fetchone()
        if row is None:
            raise AgentError("instruction_repair_not_found")
        return self._repair(row[0], row[1])

    def existing(self, run_id: UUID, actor_id: UUID, key: str) -> AgentInstructionRepair | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload,integrity_hash FROM platform_agent.instruction_repairs "
                "WHERE run_id=%s AND actor_id=%s AND key=%s",
                (run_id, actor_id, key),
            ).fetchone()
        return self._repair(row[0], row[1]) if row else None

    def repairs(
        self, run_id: UUID, actor_id: UUID, limit: int, offset: int
    ) -> tuple[AgentInstructionRepair, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT payload,integrity_hash FROM platform_agent.instruction_repairs "
                "WHERE run_id=%s AND actor_id=%s "
                "ORDER BY created_at DESC,id DESC LIMIT %s OFFSET %s",
                (run_id, actor_id, limit, offset),
            ).fetchall()
        return tuple(self._repair(row[0], row[1]) for row in rows)

    def has_pending(self, run_id: UUID, actor_id: UUID) -> bool:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT EXISTS (SELECT 1 FROM platform_agent.instruction_repairs g "
                "WHERE g.run_id=%s AND g.actor_id=%s AND NOT EXISTS ("
                "SELECT 1 FROM platform_agent.instruction_repair_results r "
                "WHERE r.repair_id=g.id))",
                (run_id, actor_id),
            ).fetchone()
        return bool(row and row[0])

    def _event(
        self,
        connection: object,
        repair_id: UUID,
        operation: InstructionRepairOperation,
        actor_id: UUID,
        trace_id: UUID,
        occurred_at: datetime,
    ) -> None:
        event = AgentInstructionRepairEvent(
            id=uuid4(),
            repair_id=repair_id,
            operation=operation,
            actor_id=actor_id,
            trace_id=trace_id,
            occurred_at=occurred_at,
        )
        connection.execute(  # type: ignore[attr-defined]
            "INSERT INTO platform_agent.instruction_repair_outbox "
            "(id,repair_id,operation,actor_id,trace_id,payload) VALUES (%s,%s,%s,%s,%s,%s)",
            (
                event.id,
                event.repair_id,
                event.operation,
                event.actor_id,
                event.trace_id,
                Jsonb(event.model_dump(mode="json")),
            ),
        )

    def add_repair(self, repair: AgentInstructionRepair) -> None:
        repair = self._repair(repair.model_dump(mode="json"), repair.integrity_hash)
        with platform_connection(self._dsn) as connection:
            if self.existing(repair.run_id, repair.actor_id, repair.idempotency_key):
                raise AgentError("instruction_repair_idempotency_conflict")
            connection.execute(
                "INSERT INTO platform_agent.instruction_repairs "
                "(id,run_id,run_hash,configuration_id,agent_id,agent_version_id,agent_hash,"
                "actor_id,trace_id,key,created_at,integrity_hash,payload) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    repair.id,
                    repair.run_id,
                    repair.run_hash,
                    repair.configuration_id,
                    repair.agent_id,
                    repair.agent_version_id,
                    repair.agent_hash,
                    repair.actor_id,
                    repair.trace_id,
                    repair.idempotency_key,
                    repair.created_at,
                    repair.integrity_hash,
                    Jsonb(repair.model_dump(mode="json")),
                ),
            )
            self._event(
                connection,
                repair.id,
                "runtime.instruction_repair_requested",
                repair.actor_id,
                repair.trace_id,
                repair.created_at,
            )

    def result(self, repair_id: UUID) -> AgentInstructionRepairResult | None:
        with platform_connection(self._dsn) as connection:
            self.repair(repair_id)
            row = connection.execute(
                "SELECT payload,integrity_hash FROM platform_agent.instruction_repair_results "
                "WHERE repair_id=%s",
                (repair_id,),
            ).fetchone()
        if row is None:
            return None
        value = AgentInstructionRepairResult.model_validate(row[0])
        self._verify(value, row[1])
        return value

    def add_result(self, result: AgentInstructionRepairResult) -> None:
        result = AgentInstructionRepairResult.model_validate(result.model_dump(mode="json"))
        self._verify(result, result.integrity_hash)
        with platform_connection(self._dsn) as connection:
            repair = self.repair(result.repair_id)
            connection.execute(
                "INSERT INTO platform_agent.instruction_repair_results "
                "(id,repair_id,repair_hash,error_code,actor_id,trace_id,created_at,"
                "integrity_hash,payload) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    result.id,
                    result.repair_id,
                    result.repair_hash,
                    result.error_code,
                    result.actor_id,
                    result.trace_id,
                    result.created_at,
                    result.integrity_hash,
                    Jsonb(result.model_dump(mode="json")),
                ),
            )
            self._event(
                connection,
                repair.id,
                "runtime.instruction_repair_completed",
                result.actor_id,
                result.trace_id,
                result.created_at,
            )
