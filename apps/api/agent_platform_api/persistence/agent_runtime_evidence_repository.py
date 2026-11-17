from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.runtime_evidence_domain import (
    AgentRuntimeEvidenceEvent,
    AgentRuntimeEvidenceOperation,
    AgentRuntimeTestAttempt,
    AgentRuntimeTestClaim,
    AgentRuntimeTestDispatch,
    AgentRuntimeTestResult,
)
from agent_platform_api.business.domain import Definition
from agent_platform_api.business.version import snapshot_hash

from .connection import platform_connection


class PostgresAgentRuntimeEvidenceRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self._dsn):
            yield

    @staticmethod
    def _claim(payload: dict[str, object], integrity_hash: str) -> AgentRuntimeTestClaim:
        claim = AgentRuntimeTestClaim.model_validate(payload)
        if (
            claim.integrity_hash != integrity_hash
            or snapshot_hash(claim.model_dump(mode="json")) != integrity_hash
            or snapshot_hash(claim.model_evidence.model_dump(mode="json"))
            != claim.model_evidence_hash
            or len({item.publication_id for item in claim.capabilities}) != len(claim.capabilities)
        ):
            raise AgentError("agent_runtime_test_integrity_conflict")
        return claim

    def claim(self, identifier: UUID) -> AgentRuntimeTestClaim:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload,integrity_hash FROM platform_agent.runtime_test_claims WHERE id=%s",
                (identifier,),
            ).fetchone()
        if row is None:
            raise AgentError("agent_runtime_test_not_found")
        return self._claim(row[0], row[1])

    def existing(
        self, configuration_id: UUID, actor_id: UUID, key: str
    ) -> AgentRuntimeTestClaim | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload,integrity_hash FROM platform_agent.runtime_test_claims "
                "WHERE configuration_id=%s AND actor_id=%s AND key=%s",
                (configuration_id, actor_id, key),
            ).fetchone()
        return self._claim(row[0], row[1]) if row else None

    def latest_claims(
        self, configuration_id: UUID, actor_id: UUID, limit: int
    ) -> tuple[AgentRuntimeTestClaim, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT payload,integrity_hash FROM platform_agent.runtime_test_claims "
                "WHERE configuration_id=%s AND actor_id=%s "
                "ORDER BY created_at DESC,id DESC LIMIT %s",
                (configuration_id, actor_id, limit),
            ).fetchall()
        return tuple(self._claim(row[0], row[1]) for row in rows)

    def add_claim(self, claim: AgentRuntimeTestClaim) -> None:
        claim = self._claim(claim.model_dump(mode="json"), claim.integrity_hash)
        with platform_connection(self._dsn) as connection:
            if self.existing(claim.configuration_id, claim.actor_id, claim.idempotency_key):
                raise AgentError("agent_runtime_test_idempotency_conflict")
            connection.execute(
                "INSERT INTO platform_agent.runtime_test_claims "
                "(id,configuration_id,configuration_revision,configuration_digest,agent_id,"
                "agent_version_id,agent_hash,model_evidence_hash,actor_id,trace_id,key,"
                "created_at,integrity_hash,payload) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    claim.id,
                    claim.configuration_id,
                    claim.configuration_revision,
                    claim.configuration_digest,
                    claim.agent_id,
                    claim.agent_version_id,
                    claim.agent_hash,
                    claim.model_evidence_hash,
                    claim.actor_id,
                    claim.trace_id,
                    claim.idempotency_key,
                    claim.created_at,
                    claim.integrity_hash,
                    Jsonb(claim.model_dump(mode="json")),
                ),
            )
            event = AgentRuntimeEvidenceEvent(
                id=uuid4(),
                claim_id=claim.id,
                actor_id=claim.actor_id,
                trace_id=claim.trace_id,
                occurred_at=claim.created_at,
            )
            connection.execute(
                "INSERT INTO platform_agent.runtime_evidence_outbox "
                "(id,claim_id,operation,actor_id,trace_id,payload) VALUES (%s,%s,%s,%s,%s,%s)",
                (
                    event.id,
                    event.claim_id,
                    event.operation,
                    event.actor_id,
                    event.trace_id,
                    Jsonb(event.model_dump(mode="json")),
                ),
            )

    @staticmethod
    def _verify(value: Definition, integrity_hash: str) -> None:
        payload = value.model_dump(mode="json")
        if (
            payload.get("integrity_hash") != integrity_hash
            or snapshot_hash(payload) != integrity_hash
        ):
            raise AgentError("agent_runtime_test_integrity_conflict")

    def attempt(self, identifier: UUID) -> AgentRuntimeTestAttempt | None:
        with platform_connection(self._dsn) as connection:
            self.claim(identifier)
            row = connection.execute(
                "SELECT payload,integrity_hash FROM platform_agent.runtime_test_attempts "
                "WHERE claim_id=%s",
                (identifier,),
            ).fetchone()
        if row is None:
            return None
        attempt = AgentRuntimeTestAttempt.model_validate(row[0])
        self._verify(attempt, row[1])
        return attempt

    def add_attempt(self, attempt: AgentRuntimeTestAttempt) -> None:
        attempt = AgentRuntimeTestAttempt.model_validate(attempt.model_dump(mode="json"))
        self._verify(attempt, attempt.integrity_hash)
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_agent.runtime_test_attempts "
                "(id,claim_id,claim_hash,conversation_id,turn_id,actor_id,trace_id,created_at,"
                "integrity_hash,payload) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    attempt.id,
                    attempt.claim_id,
                    attempt.claim_hash,
                    attempt.conversation_id,
                    attempt.turn_id,
                    attempt.actor_id,
                    attempt.trace_id,
                    attempt.created_at,
                    attempt.integrity_hash,
                    Jsonb(attempt.model_dump(mode="json")),
                ),
            )
            self._event(
                attempt.claim_id,
                "runtime.test_started",
                attempt.actor_id,
                attempt.trace_id,
                attempt.created_at,
            )

    def dispatch(self, identifier: UUID) -> AgentRuntimeTestDispatch | None:
        with platform_connection(self._dsn) as connection:
            self.claim(identifier)
            row = connection.execute(
                "SELECT payload,integrity_hash FROM platform_agent.runtime_test_dispatches "
                "WHERE claim_id=%s",
                (identifier,),
            ).fetchone()
        if row is None:
            return None
        dispatch = AgentRuntimeTestDispatch.model_validate(row[0])
        self._verify(dispatch, row[1])
        return dispatch

    def add_dispatch(self, dispatch: AgentRuntimeTestDispatch) -> None:
        dispatch = AgentRuntimeTestDispatch.model_validate(dispatch.model_dump(mode="json"))
        self._verify(dispatch, dispatch.integrity_hash)
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_agent.runtime_test_dispatches "
                "(claim_id,attempt_id,invocation_id,invocation_hash,actor_id,trace_id,created_at,"
                "integrity_hash,payload) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    dispatch.claim_id,
                    dispatch.attempt_id,
                    dispatch.invocation_id,
                    dispatch.invocation_hash,
                    dispatch.actor_id,
                    dispatch.trace_id,
                    dispatch.created_at,
                    dispatch.integrity_hash,
                    Jsonb(dispatch.model_dump(mode="json")),
                ),
            )
            self._event(
                dispatch.claim_id,
                "runtime.test_prepared",
                dispatch.actor_id,
                dispatch.trace_id,
                dispatch.created_at,
            )

    def result(self, identifier: UUID) -> AgentRuntimeTestResult | None:
        with platform_connection(self._dsn) as connection:
            self.claim(identifier)
            row = connection.execute(
                "SELECT payload,integrity_hash FROM platform_agent.runtime_test_results "
                "WHERE claim_id=%s",
                (identifier,),
            ).fetchone()
        if row is None:
            return None
        result = AgentRuntimeTestResult.model_validate(row[0])
        self._verify(result, row[1])
        return result

    def result_by_id(self, identifier: UUID) -> AgentRuntimeTestResult:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT claim_id FROM platform_agent.runtime_test_results WHERE id=%s",
                (identifier,),
            ).fetchone()
            result = self.result(row[0]) if row else None
        if result is None or result.id != identifier:
            raise AgentError("agent_runtime_test_result_not_found")
        return result

    def add_result(self, result: AgentRuntimeTestResult) -> None:
        result = AgentRuntimeTestResult.model_validate(result.model_dump(mode="json"))
        self._verify(result, result.integrity_hash)
        session = result.tool_call_id is not None
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_agent.runtime_test_results "
                "(id,claim_id,claim_hash,attempt_id,conversation_id,turn_id,response_id,response_hash,"
                + ("source_kind,tool_call_id," if session else "")
                + "invocation_id,invocation_hash,execution_id,receipt_ref,receipt_hash,"
                "model_evidence_hash,actor_id,trace_id,created_at,integrity_hash,payload) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,"
                + ("%s,%s," if session else "")
                + "%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    result.id,
                    result.claim_id,
                    result.claim_hash,
                    result.attempt_id,
                    result.conversation_id,
                    result.turn_id,
                    result.response_id,
                    result.response_hash,
                    *(("agent_session", result.tool_call_id) if session else ()),
                    result.invocation_id,
                    result.invocation_hash,
                    result.execution_id,
                    result.receipt_ref,
                    result.receipt_hash,
                    result.model_evidence_hash,
                    result.actor_id,
                    result.trace_id,
                    result.created_at,
                    result.integrity_hash,
                    Jsonb(result.model_dump(mode="json")),
                ),
            )
            self._event(
                result.claim_id,
                "runtime.test_passed",
                result.actor_id,
                result.trace_id,
                result.created_at,
            )

    def _event(
        self,
        claim_id: UUID,
        operation: AgentRuntimeEvidenceOperation,
        actor_id: UUID,
        trace_id: UUID,
        occurred_at: datetime,
    ) -> None:
        event = AgentRuntimeEvidenceEvent(
            id=uuid4(),
            claim_id=claim_id,
            operation=operation,
            actor_id=actor_id,
            trace_id=trace_id,
            occurred_at=occurred_at,
        )
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_agent.runtime_evidence_outbox "
                "(id,claim_id,operation,actor_id,trace_id,payload) VALUES (%s,%s,%s,%s,%s,%s)",
                (
                    event.id,
                    claim_id,
                    operation,
                    actor_id,
                    trace_id,
                    Jsonb(event.model_dump(mode="json")),
                ),
            )

    def events(self, identifier: UUID) -> tuple[AgentRuntimeEvidenceEvent, ...]:
        with platform_connection(self._dsn) as connection:
            self.claim(identifier)
            rows = connection.execute(
                "SELECT payload FROM platform_agent.runtime_evidence_outbox "
                "WHERE claim_id=%s ORDER BY sequence",
                (identifier,),
            ).fetchall()
        return tuple(AgentRuntimeEvidenceEvent.model_validate(row[0]) for row in rows)
