from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.failure_diagnosis_domain import (
    AgentFailureDiagnosis,
    AgentFailureDiagnosisEvent,
    AgentFailureDiagnosisResult,
    DiagnosisOperation,
)
from agent_platform_api.business.domain import Definition
from agent_platform_api.business.version import snapshot_hash

from .connection import platform_connection

_CONFLICT = "failure_diagnosis_integrity_conflict"


class PostgresAgentFailureDiagnosisRepository:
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
    def _diagnosis(cls, payload: dict[str, object], integrity_hash: str) -> AgentFailureDiagnosis:
        value = AgentFailureDiagnosis.model_validate(payload)
        cls._verify(value, integrity_hash)
        return value

    def diagnosis(self, identifier: UUID) -> AgentFailureDiagnosis:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload,integrity_hash FROM platform_agent.failure_diagnoses WHERE id=%s",
                (identifier,),
            ).fetchone()
        if row is None:
            raise AgentError("failure_diagnosis_not_found")
        return self._diagnosis(row[0], row[1])

    def existing(self, run_id: UUID, actor_id: UUID, key: str) -> AgentFailureDiagnosis | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload,integrity_hash FROM platform_agent.failure_diagnoses "
                "WHERE run_id=%s AND actor_id=%s AND key=%s",
                (run_id, actor_id, key),
            ).fetchone()
        return self._diagnosis(row[0], row[1]) if row else None

    def diagnoses(
        self, run_id: UUID, actor_id: UUID, limit: int, offset: int
    ) -> tuple[AgentFailureDiagnosis, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT payload,integrity_hash FROM platform_agent.failure_diagnoses "
                "WHERE run_id=%s AND actor_id=%s "
                "ORDER BY created_at DESC,id DESC LIMIT %s OFFSET %s",
                (run_id, actor_id, limit, offset),
            ).fetchall()
        return tuple(self._diagnosis(row[0], row[1]) for row in rows)

    def has_pending(self, run_id: UUID, actor_id: UUID) -> bool:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT EXISTS (SELECT 1 FROM platform_agent.failure_diagnoses g "
                "WHERE g.run_id=%s AND g.actor_id=%s AND NOT EXISTS ("
                "SELECT 1 FROM platform_agent.failure_diagnosis_results r "
                "WHERE r.diagnosis_id=g.id))",
                (run_id, actor_id),
            ).fetchone()
        return bool(row and row[0])

    def _event(
        self,
        connection: object,
        diagnosis_id: UUID,
        operation: DiagnosisOperation,
        actor_id: UUID,
        trace_id: UUID,
        occurred_at: datetime,
    ) -> None:
        event = AgentFailureDiagnosisEvent(
            id=uuid4(),
            diagnosis_id=diagnosis_id,
            operation=operation,
            actor_id=actor_id,
            trace_id=trace_id,
            occurred_at=occurred_at,
        )
        connection.execute(  # type: ignore[attr-defined]
            "INSERT INTO platform_agent.failure_diagnosis_outbox "
            "(id,diagnosis_id,operation,actor_id,trace_id,payload) VALUES (%s,%s,%s,%s,%s,%s)",
            (
                event.id,
                event.diagnosis_id,
                event.operation,
                event.actor_id,
                event.trace_id,
                Jsonb(event.model_dump(mode="json")),
            ),
        )

    def add_diagnosis(self, diagnosis: AgentFailureDiagnosis) -> None:
        diagnosis = self._diagnosis(diagnosis.model_dump(mode="json"), diagnosis.integrity_hash)
        with platform_connection(self._dsn) as connection:
            if self.existing(diagnosis.run_id, diagnosis.actor_id, diagnosis.idempotency_key):
                raise AgentError("failure_diagnosis_idempotency_conflict")
            connection.execute(
                "INSERT INTO platform_agent.failure_diagnoses "
                "(id,run_id,run_hash,configuration_id,agent_id,agent_version_id,agent_hash,"
                "actor_id,trace_id,key,created_at,integrity_hash,payload) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    diagnosis.id,
                    diagnosis.run_id,
                    diagnosis.run_hash,
                    diagnosis.configuration_id,
                    diagnosis.agent_id,
                    diagnosis.agent_version_id,
                    diagnosis.agent_hash,
                    diagnosis.actor_id,
                    diagnosis.trace_id,
                    diagnosis.idempotency_key,
                    diagnosis.created_at,
                    diagnosis.integrity_hash,
                    Jsonb(diagnosis.model_dump(mode="json")),
                ),
            )
            self._event(
                connection,
                diagnosis.id,
                "runtime.failure_diagnosis_requested",
                diagnosis.actor_id,
                diagnosis.trace_id,
                diagnosis.created_at,
            )

    def result(self, diagnosis_id: UUID) -> AgentFailureDiagnosisResult | None:
        with platform_connection(self._dsn) as connection:
            self.diagnosis(diagnosis_id)
            row = connection.execute(
                "SELECT payload,integrity_hash FROM platform_agent.failure_diagnosis_results "
                "WHERE diagnosis_id=%s",
                (diagnosis_id,),
            ).fetchone()
        if row is None:
            return None
        value = AgentFailureDiagnosisResult.model_validate(row[0])
        self._verify(value, row[1])
        return value

    def add_result(self, result: AgentFailureDiagnosisResult) -> None:
        result = AgentFailureDiagnosisResult.model_validate(result.model_dump(mode="json"))
        self._verify(result, result.integrity_hash)
        with platform_connection(self._dsn) as connection:
            diagnosis = self.diagnosis(result.diagnosis_id)
            connection.execute(
                "INSERT INTO platform_agent.failure_diagnosis_results "
                "(id,diagnosis_id,diagnosis_hash,error_code,actor_id,trace_id,created_at,"
                "integrity_hash,payload) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    result.id,
                    result.diagnosis_id,
                    result.diagnosis_hash,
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
                diagnosis.id,
                "runtime.failure_diagnosis_completed",
                result.actor_id,
                result.trace_id,
                result.created_at,
            )
