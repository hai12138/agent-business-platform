from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.routing_evaluation_domain import (
    AgentRoutingEvaluationChatTurn,
    AgentRoutingEvaluationEvent,
    AgentRoutingEvaluationFollowUp,
    AgentRoutingEvaluationOverride,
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

    def diagnosis_source(self, diagnosis_id: UUID) -> tuple[UUID, UUID] | None:
        """(run, person) of a completed failure diagnosis, or None."""
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT d.run_id,d.actor_id FROM platform_agent.failure_diagnoses d "
                "JOIN platform_agent.failure_diagnosis_results x ON x.diagnosis_id=d.id "
                "WHERE d.id=%s AND x.error_code IS NULL",
                (diagnosis_id,),
            ).fetchone()
        return (row[0], row[1]) if row else None

    def inferred_repair(self, run: AgentRoutingEvaluationRun) -> tuple[UUID, UUID, UUID] | None:
        """For a run recorded before repair lineage: the latest completed diagnosis of the same
        agent and person before it, on an older agent version, when this run is the first
        ordinary run of its agent version."""
        if run.purpose is not None:
            return None
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT d.id,d.run_id,b.agent_version_id FROM platform_agent.failure_diagnoses d "
                "JOIN platform_agent.failure_diagnosis_results x "
                "ON x.diagnosis_id=d.id AND x.error_code IS NULL "
                "JOIN platform_agent.routing_evaluation_runs b ON b.id=d.run_id "
                "JOIN platform_agent.versions bv ON bv.id=b.agent_version_id "
                "JOIN platform_agent.versions rv ON rv.id=%s "
                "WHERE d.actor_id=%s AND d.agent_id=%s AND d.created_at<%s "
                "AND bv.agent_id=rv.agent_id AND bv.revision<rv.revision "
                "AND NOT EXISTS (SELECT 1 FROM platform_agent.routing_evaluation_runs e "
                "WHERE e.agent_version_id=%s AND e.created_at<%s "
                "AND e.payload->>'purpose' IS NULL) "
                "ORDER BY d.created_at DESC LIMIT 1",
                (
                    run.agent_version_id,
                    run.actor_id,
                    run.agent_id,
                    run.created_at,
                    run.agent_version_id,
                    run.created_at,
                ),
            ).fetchone()
        return (row[0], row[1], row[2]) if row else None

    def latest_completed(
        self, agent_version_id: UUID, agent_hash: str
    ) -> AgentRoutingEvaluationRun | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT r.payload,r.integrity_hash FROM platform_agent.routing_evaluation_runs r "
                "WHERE r.agent_version_id=%s AND r.agent_hash=%s "
                "AND r.payload->>'purpose' IS NULL AND "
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
                connection,
                run.id,
                -1,
                "runtime.routing_evaluation_requested",
                run.actor_id,
                run.trace_id,
                run.created_at,
            )

    def session_offers(self, turn_ids: Sequence[UUID]) -> dict[UUID, frozenset[UUID]]:
        """Capabilities and 问数 models each session turn actually offered the model; one read.
        Turns whose run predates the record are absent."""
        if not turn_ids:
            return {}
        with platform_connection(self._dsn) as connection:
            if connection.execute(
                "SELECT to_regclass('platform_conversation.session_runs')"
            ).fetchone() == (None,):
                return {}
            rows = connection.execute(
                "SELECT turn_id,payload->'offered_publication_ids',"
                "payload->'offered_data_qa_model_ids' "
                "FROM platform_conversation.session_runs "
                "WHERE turn_id=ANY(%s) AND payload ? 'offered_publication_ids'",
                (list(turn_ids),),
            ).fetchall()
        return {
            UUID(str(row[0])): frozenset(
                UUID(str(item)) for item in [*(row[1] or []), *(row[2] or [])]
            )
            for row in rows
        }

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

    def add_conversation_link(
        self, run: AgentRoutingEvaluationRun, index: int, conversation: UUID
    ) -> None:
        """Trusted worker linkage that marks a conversation as an evaluation case conversation."""
        created = datetime.now(UTC)
        digest = snapshot_hash(
            {"conversation_id": str(conversation), "run_id": str(run.id), "case_index": index}
        )
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_agent.routing_evaluation_conversations "
                "(conversation_id,run_id,run_hash,case_index,actor_id,created_at,integrity_hash) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (conversation_id) DO NOTHING",
                (conversation, run.id, run.integrity_hash, index, run.actor_id, created, digest),
            )

    def conversation_link(self, conversation: UUID) -> tuple[UUID, int] | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT run_id,case_index FROM platform_agent.routing_evaluation_conversations "
                "WHERE conversation_id=%s",
                (conversation,),
            ).fetchone()
        return None if row is None else (UUID(str(row[0])), int(row[1]))

    def add_result(self, result: AgentRoutingEvaluationResult) -> None:
        result = AgentRoutingEvaluationResult.model_validate(result.model_dump(mode="json"))
        self._verify(result, result.integrity_hash)
        session = result.tool_call_id is not None or result.follow_up_tool_call_id is not None
        with platform_connection(self._dsn) as connection:
            run = self.run(result.run_id)
            connection.execute(
                "INSERT INTO platform_agent.routing_evaluation_results "
                "(id,run_id,run_hash,case_index,conversation_id,turn_id,response_id,"
                "response_hash,verdict,actor_id,trace_id,created_at,integrity_hash,payload,"
                "follow_up_turn_id,follow_up_response_id,follow_up_response_hash"
                + (",tool_call_id,follow_up_tool_call_id" if session else "")
                + ") VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s"
                + (",%s,%s" if session else "")
                + ")",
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
                    result.follow_up_turn_id,
                    result.follow_up_response_id,
                    result.follow_up_response_hash,
                    *((result.tool_call_id, result.follow_up_tool_call_id) if session else ()),
                ),
            )
            self._event(
                connection,
                run.id,
                result.case_index,
                "runtime.routing_evaluation_case_recorded",
                result.actor_id,
                result.trace_id,
                result.created_at,
            )
            row = connection.execute(
                "SELECT count(*) FROM platform_agent.routing_evaluation_results WHERE run_id=%s",
                (run.id,),
            ).fetchone()
            if row and row[0] == len(run.cases):
                self._event(
                    connection,
                    run.id,
                    -1,
                    "runtime.routing_evaluation_completed",
                    result.actor_id,
                    result.trace_id,
                    result.created_at,
                )

    def overrides(self, run_id: UUID) -> tuple[AgentRoutingEvaluationOverride, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT payload,integrity_hash FROM platform_agent.routing_evaluation_overrides "
                "WHERE run_id=%s ORDER BY created_at,id",
                (run_id,),
            ).fetchall()
        items = []
        for row in rows:
            item = AgentRoutingEvaluationOverride.model_validate(row[0])
            self._verify(item, row[1])
            items.append(item)
        return tuple(items)

    def existing_override(
        self, run_id: UUID, actor_id: UUID, key: str
    ) -> AgentRoutingEvaluationOverride | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload,integrity_hash FROM platform_agent.routing_evaluation_overrides "
                "WHERE run_id=%s AND actor_id=%s AND key=%s",
                (run_id, actor_id, key),
            ).fetchone()
        if row is None:
            return None
        item = AgentRoutingEvaluationOverride.model_validate(row[0])
        self._verify(item, row[1])
        return item

    def add_override(self, override: AgentRoutingEvaluationOverride) -> None:
        override = AgentRoutingEvaluationOverride.model_validate(override.model_dump(mode="json"))
        self._verify(override, override.integrity_hash)
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_agent.routing_evaluation_overrides "
                "(id,run_id,run_hash,case_index,action,reason,key,actor_id,trace_id,created_at,"
                "integrity_hash,payload) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    override.id,
                    override.run_id,
                    override.run_hash,
                    override.case_index,
                    override.action,
                    override.reason,
                    override.idempotency_key,
                    override.actor_id,
                    override.trace_id,
                    override.created_at,
                    override.integrity_hash,
                    Jsonb(override.model_dump(mode="json")),
                ),
            )
            self._event(
                connection,
                override.run_id,
                override.case_index,
                "runtime.routing_evaluation_override_recorded",
                override.actor_id,
                override.trace_id,
                override.created_at,
            )

    def add_follow_up(self, item: AgentRoutingEvaluationFollowUp) -> None:
        item = AgentRoutingEvaluationFollowUp.model_validate(item.model_dump(mode="json"))
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_agent.routing_evaluation_follow_ups "
                "(id,run_id,case_index,conversation_id,round,turn_id,kind,text,created_at,"
                "integrity_hash) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    item.id,
                    item.run_id,
                    item.case_index,
                    item.conversation_id,
                    item.round,
                    item.turn_id,
                    item.kind,
                    item.text,
                    item.created_at,
                    item.integrity_hash,
                ),
            )

    def follow_ups(self, run_id: UUID) -> tuple[AgentRoutingEvaluationFollowUp, ...]:
        with platform_connection(self._dsn) as connection:
            exists = connection.execute(
                "SELECT to_regclass('platform_agent.routing_evaluation_follow_ups')"
            ).fetchone()
            if not exists or exists[0] is None:
                return ()
            rows = connection.execute(
                "SELECT id,run_id,case_index,conversation_id,round,turn_id,kind,text,created_at,"
                "integrity_hash FROM platform_agent.routing_evaluation_follow_ups "
                "WHERE run_id=%s ORDER BY case_index,round",
                (run_id,),
            ).fetchall()
        return tuple(
            AgentRoutingEvaluationFollowUp(
                id=row[0],
                run_id=row[1],
                case_index=row[2],
                conversation_id=row[3],
                round=row[4],
                turn_id=row[5],
                kind=row[6],
                text=row[7],
                created_at=row[8],
                integrity_hash=row[9],
            )
            for row in rows
        )

    def chat_turns(
        self, run_id: UUID, case_index: int
    ) -> tuple[AgentRoutingEvaluationChatTurn, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT id,run_id,case_index,conversation_id,turn_id,actor_id,trace_id,created_at "
                "FROM platform_agent.routing_evaluation_chat_turns "
                "WHERE run_id=%s AND case_index=%s ORDER BY created_at,id",
                (run_id, case_index),
            ).fetchall()
        return tuple(self._chat(row) for row in rows)

    @staticmethod
    def _chat(row: tuple) -> AgentRoutingEvaluationChatTurn:  # type: ignore[type-arg]
        return AgentRoutingEvaluationChatTurn(
            id=row[0],
            run_id=row[1],
            case_index=row[2],
            conversation_id=row[3],
            turn_id=row[4],
            actor_id=row[5],
            trace_id=row[6],
            created_at=row[7],
        )

    def add_chat_turn(self, link: AgentRoutingEvaluationChatTurn) -> None:
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_agent.routing_evaluation_chat_turns "
                "(id,run_id,case_index,conversation_id,turn_id,actor_id,trace_id,created_at) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    link.id,
                    link.run_id,
                    link.case_index,
                    link.conversation_id,
                    link.turn_id,
                    link.actor_id,
                    link.trace_id,
                    link.created_at,
                ),
            )
            self._event(
                connection,
                link.run_id,
                link.case_index,
                "runtime.routing_evaluation_chat_turn_added",
                link.actor_id,
                link.trace_id,
                link.created_at,
            )

    def pending_chat_turns(self) -> tuple[AgentRoutingEvaluationChatTurn, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT l.id,l.run_id,l.case_index,l.conversation_id,l.turn_id,l.actor_id,"
                "l.trace_id,l.created_at FROM platform_agent.routing_evaluation_chat_turns l "
                "JOIN platform_conversation.turns t ON t.id=l.turn_id "
                "WHERE t.status='accepted' ORDER BY l.created_at"
            ).fetchall()
        return tuple(self._chat(row) for row in rows)
