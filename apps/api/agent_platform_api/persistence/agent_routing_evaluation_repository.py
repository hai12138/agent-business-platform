from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.routing_evaluation_domain import (
    AgentRoutingEvaluationEvent,
    AgentRoutingEvaluationResult,
    AgentRoutingEvaluationRun,
    RoutingEvaluationOperation,
)
from agent_platform_api.business.domain import Definition
from agent_platform_api.business.version import snapshot_hash

from .connection import platform_connection

_CONFLICT = "routing_evaluation_integrity_conflict"


class PostgresAgentRoutingEvaluationRepository:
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
    def _run(cls, payload: dict[str, object], integrity_hash: str) -> AgentRoutingEvaluationRun:
        run = AgentRoutingEvaluationRun.model_validate(payload)
        cls._verify(run, integrity_hash)
        if snapshot_hash(run.model_evidence.model_dump(mode="json")) != run.model_evidence_hash:
            raise AgentError(_CONFLICT)
        return run

    def run(self, identifier: UUID) -> AgentRoutingEvaluationRun:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload,integrity_hash FROM platform_agent.routing_evaluation_runs "
                "WHERE id=%s",
                (identifier,),
            ).fetchone()
        if row is None:
            raise AgentError("routing_evaluation_not_found")
        return self._run(row[0], row[1])

    def existing(
        self, configuration_id: UUID, actor_id: UUID, key: str
    ) -> AgentRoutingEvaluationRun | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload,integrity_hash FROM platform_agent.routing_evaluation_runs "
                "WHERE configuration_id=%s AND actor_id=%s AND key=%s",
                (configuration_id, actor_id, key),
            ).fetchone()
        return self._run(row[0], row[1]) if row else None

    def runs(
        self, configuration_id: UUID, actor_id: UUID, limit: int, offset: int
    ) -> tuple[AgentRoutingEvaluationRun, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT payload,integrity_hash FROM platform_agent.routing_evaluation_runs "
                "WHERE configuration_id=%s AND actor_id=%s "
                "ORDER BY created_at DESC,id DESC LIMIT %s OFFSET %s",
                (configuration_id, actor_id, limit, offset),
            ).fetchall()
        return tuple(self._run(row[0], row[1]) for row in rows)

    def has_incomplete(self, configuration_id: UUID, actor_id: UUID) -> bool:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT EXISTS (SELECT 1 FROM platform_agent.routing_evaluation_runs r "
                "WHERE r.configuration_id=%s AND r.actor_id=%s AND "
                "(SELECT count(*) FROM platform_agent.routing_evaluation_results x "
                "WHERE x.run_id=r.id)<jsonb_array_length(r.payload->'cases'))",
                (configuration_id, actor_id),
            ).fetchone()
        return bool(row and row[0])

    def latest_completed(
        self, agent_version_id: UUID, agent_hash: str
    ) -> AgentRoutingEvaluationRun | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT r.payload,r.integrity_hash FROM platform_agent.routing_evaluation_runs r "
                "WHERE r.agent_version_id=%s AND r.agent_hash=%s AND "
                "(SELECT count(*) FROM platform_agent.routing_evaluation_results x "
                "WHERE x.run_id=r.id)=jsonb_array_length(r.payload->'cases') "
                "ORDER BY r.created_at DESC,r.id DESC LIMIT 1",
                (agent_version_id, agent_hash),
            ).fetchone()
        return self._run(row[0], row[1]) if row else None

    def _event(
        self,
        connection: object,
        run_id: UUID,
        case_index: int,
        operation: RoutingEvaluationOperation,
        actor_id: UUID,
        trace_id: UUID,
        occurred_at: object,
    ) -> None:
        event = AgentRoutingEvaluationEvent.model_validate(
            {
                "id": uuid4(),
                "run_id": run_id,
                "case_index": case_index,
                "operation": operation,
                "actor_id": actor_id,
                "trace_id": trace_id,
                "occurred_at": occurred_at,
            }
        )
        connection.execute(  # type: ignore[attr-defined]
            "INSERT INTO platform_agent.routing_evaluation_outbox "
            "(id,run_id,case_index,operation,actor_id,trace_id,payload) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s)",
            (
                event.id,
                event.run_id,
                event.case_index,
                event.operation,
                event.actor_id,
                event.trace_id,
                Jsonb(event.model_dump(mode="json")),
            ),
        )

    def add_run(self, run: AgentRoutingEvaluationRun) -> None:
        run = self._run(run.model_dump(mode="json"), run.integrity_hash)
        with platform_connection(self._dsn) as connection:
            if self.existing(run.configuration_id, run.actor_id, run.idempotency_key):
                raise AgentError("routing_evaluation_idempotency_conflict")
            connection.execute(
                "INSERT INTO platform_agent.routing_evaluation_runs "
                "(id,configuration_id,configuration_revision,configuration_digest,agent_id,"
                "agent_version_id,agent_hash,model_evidence_hash,actor_id,trace_id,key,"
                "created_at,integrity_hash,payload) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    run.id,
                    run.configuration_id,
                    run.configuration_revision,
                    run.configuration_digest,
                    run.agent_id,
                    run.agent_version_id,
                    run.agent_hash,
                    run.model_evidence_hash,
                    run.actor_id,
                    run.trace_id,
                    run.idempotency_key,
                    run.created_at,
                    run.integrity_hash,
                    Jsonb(run.model_dump(mode="json")),
                ),
            )
            self._event(
                connection, run.id, -1, "runtime.routing_evaluation_requested",
                run.actor_id, run.trace_id, run.created_at,
            )

    def results(self, run_id: UUID) -> tuple[AgentRoutingEvaluationResult, ...]:
        with platform_connection(self._dsn) as connection:
            self.run(run_id)
            rows = connection.execute(
                "SELECT payload,integrity_hash FROM platform_agent.routing_evaluation_results "
                "WHERE run_id=%s ORDER BY case_index",
                (run_id,),
            ).fetchall()
        items = []
        for row in rows:
            item = AgentRoutingEvaluationResult.model_validate(row[0])
            self._verify(item, row[1])
            items.append(item)
        return tuple(items)

    def add_result(self, result: AgentRoutingEvaluationResult) -> None:
        result = AgentRoutingEvaluationResult.model_validate(result.model_dump(mode="json"))
        self._verify(result, result.integrity_hash)
        with platform_connection(self._dsn) as connection:
            run = self.run(result.run_id)
            connection.execute(
                "INSERT INTO platform_agent.routing_evaluation_results "
                "(id,run_id,run_hash,case_index,conversation_id,turn_id,response_id,"
                "response_hash,verdict,actor_id,trace_id,created_at,integrity_hash,payload) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    result.id,
                    result.run_id,
                    result.run_hash,
                    result.case_index,
                    result.conversation_id,
                    result.turn_id,
                    result.response_id,
                    result.response_hash,
                    result.verdict,
                    result.actor_id,
                    result.trace_id,
                    result.created_at,
                    result.integrity_hash,
                    Jsonb(result.model_dump(mode="json")),
                ),
            )
            self._event(
                connection, run.id, result.case_index,
                "runtime.routing_evaluation_case_recorded",
                result.actor_id, result.trace_id, result.created_at,
            )
            row = connection.execute(
                "SELECT count(*) FROM platform_agent.routing_evaluation_results WHERE run_id=%s",
                (run.id,),
            ).fetchone()
            if row and row[0] == len(run.cases):
                self._event(
                    connection, run.id, -1, "runtime.routing_evaluation_completed",
                    result.actor_id, result.trace_id, result.created_at,
                )
