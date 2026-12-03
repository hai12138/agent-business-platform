from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb

from agent_platform_api.agent.availability_domain import (
    AgentAvailabilityEvent,
    AgentRuntimeAvailabilityState,
)
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.business.version import snapshot_hash

from .connection import platform_connection


class PostgresAgentAvailabilityRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self._dsn):
            yield

    @staticmethod
    def _state(payload: dict[str, object], integrity_hash: str) -> AgentRuntimeAvailabilityState:
        state = AgentRuntimeAvailabilityState.model_validate(payload)
        if (
            state.integrity_hash != integrity_hash
            or snapshot_hash(state.model_dump(mode="json")) != integrity_hash
            or len({item.publication_id for item in state.capabilities}) != len(state.capabilities)
        ):
            raise AgentError("agent_availability_integrity_conflict")
        return state

    def find(self, configuration_id: UUID) -> AgentRuntimeAvailabilityState | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload,integrity_hash FROM platform_agent.runtime_availability "
                "WHERE configuration_id=%s",
                (configuration_id,),
            ).fetchone()
        return self._state(row[0], row[1]) if row else None

    def save(self, state: AgentRuntimeAvailabilityState, expected: int) -> None:
        state = self._state(state.model_dump(mode="json"), state.integrity_hash)
        if expected < 0 or state.revision != expected + 1:
            raise AgentError("agent_availability_revision_conflict")
        with platform_connection(self._dsn) as connection:
            previous = self.find(state.configuration_id)
            if expected != (previous.revision if previous else 0):
                raise AgentError("agent_availability_revision_conflict")
            payload = Jsonb(state.model_dump(mode="json"))
            if previous is None:
                connection.execute(
                    "INSERT INTO platform_agent.runtime_availability "
                    "(configuration_id,configuration_revision,configuration_digest,agent_id,"
                    "agent_version_id,agent_hash,claim_id,claim_hash,result_id,result_hash,"
                    "model_evidence_hash,enabled,revision,actor_id,trace_id,changed_at,"
                    "integrity_hash,payload,dataqa_evidence_id) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (
                        state.configuration_id,
                        state.configuration_revision,
                        state.configuration_digest,
                        state.agent_id,
                        state.agent_version_id,
                        state.agent_hash,
                        state.claim_id,
                        state.claim_hash,
                        state.result_id,
                        state.result_hash,
                        state.model_evidence_hash,
                        state.enabled,
                        state.revision,
                        state.actor_id,
                        state.trace_id,
                        state.changed_at,
                        state.integrity_hash,
                        payload,
                        state.dataqa_evidence_id,
                    ),
                )
            else:
                changed = connection.execute(
                    "UPDATE platform_agent.runtime_availability "
                    "SET configuration_revision=%s,configuration_digest=%s,agent_id=%s,"
                    "agent_version_id=%s,agent_hash=%s,claim_id=%s,claim_hash=%s,result_id=%s,"
                    "result_hash=%s,model_evidence_hash=%s,enabled=%s,revision=%s,actor_id=%s,"
                    "trace_id=%s,changed_at=%s,integrity_hash=%s,payload=%s,dataqa_evidence_id=%s "
                    "WHERE configuration_id=%s AND revision=%s",
                    (
                        state.configuration_revision,
                        state.configuration_digest,
                        state.agent_id,
                        state.agent_version_id,
                        state.agent_hash,
                        state.claim_id,
                        state.claim_hash,
                        state.result_id,
                        state.result_hash,
                        state.model_evidence_hash,
                        state.enabled,
                        state.revision,
                        state.actor_id,
                        state.trace_id,
                        state.changed_at,
                        state.integrity_hash,
                        payload,
                        state.dataqa_evidence_id,
                        state.configuration_id,
                        expected,
                    ),
                )
                if changed.rowcount != 1:
                    raise AgentError("agent_availability_revision_conflict")
            connection.execute(
                "INSERT INTO platform_agent.runtime_availability_revisions "
                "(configuration_id,revision,configuration_revision,claim_id,result_id,"
                "actor_id,integrity_hash,payload) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    state.configuration_id,
                    state.revision,
                    state.configuration_revision,
                    state.claim_id,
                    state.result_id,
                    state.actor_id,
                    state.integrity_hash,
                    payload,
                ),
            )
            event = AgentAvailabilityEvent(
                id=uuid4(),
                configuration_id=state.configuration_id,
                revision=state.revision,
                operation="runtime.deployed" if state.enabled else "runtime.disabled",
                actor_id=state.actor_id,
                trace_id=state.trace_id,
                occurred_at=state.changed_at,
            )
            connection.execute(
                "INSERT INTO platform_agent.runtime_availability_outbox "
                "(id,configuration_id,revision,actor_id,trace_id,payload) "
                "VALUES (%s,%s,%s,%s,%s,%s)",
                (
                    event.id,
                    event.configuration_id,
                    event.revision,
                    event.actor_id,
                    event.trace_id,
                    Jsonb(event.model_dump(mode="json")),
                ),
            )

    def history(self, configuration_id: UUID) -> tuple[AgentRuntimeAvailabilityState, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT payload,integrity_hash FROM platform_agent.runtime_availability_revisions "
                "WHERE configuration_id=%s ORDER BY revision",
                (configuration_id,),
            ).fetchall()
        return tuple(self._state(row[0], row[1]) for row in rows)

    def events(self, configuration_id: UUID) -> tuple[AgentAvailabilityEvent, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT payload FROM platform_agent.runtime_availability_outbox "
                "WHERE configuration_id=%s ORDER BY sequence",
                (configuration_id,),
            ).fetchall()
        return tuple(AgentAvailabilityEvent.model_validate(row[0]) for row in rows)
