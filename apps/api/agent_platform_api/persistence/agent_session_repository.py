"""Insert-only session records (migration 0089). The trusted worker is the only writer."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Any
from uuid import UUID

from psycopg.types.json import Jsonb

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.invocation_domain import SessionToolCall
from agent_platform_api.business.version import snapshot_hash

from .connection import platform_connection


def sealed(payload: dict[str, Any]) -> dict[str, Any]:
    body = {key: value for key, value in payload.items() if key != "integrity_hash"}
    return {**body, "integrity_hash": snapshot_hash(body)}


class PostgresAgentSessionRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self._dsn):
            yield

    def entry_configuration(self, conversation_id: UUID) -> tuple[UUID, int, str]:
        """Current entry configuration of the conversation's exact agent version."""
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT c.id,c.revision,c.digest FROM platform_agent.runtime_configurations c "
                "JOIN platform_conversation.heads h ON h.agent_version_id=c.agent_version_id "
                "AND h.agent_hash=c.agent_hash WHERE h.id=%s",
                (conversation_id,),
            ).fetchone()
        if row is None:
            raise AgentError("agent_session_entry_unavailable")
        return UUID(str(row[0])), int(row[1]), str(row[2])

    def add_run(self, run: dict[str, Any]) -> dict[str, Any]:
        run = sealed(run)
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_conversation.session_runs (id,turn_id,turn_revision,"
                "conversation_id,owner_id,agent_version_id,agent_hash,configuration_id,"
                "configuration_revision,configuration_digest,model_evidence_hash,tools_hash,"
                "trace_id,created_at,integrity_hash,payload) "
                "VALUES (%s,%s,2,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    run["id"],
                    run["turn_id"],
                    run["conversation_id"],
                    run["owner_id"],
                    run["agent_version_id"],
                    run["agent_hash"],
                    run["configuration_id"],
                    run["configuration_revision"],
                    run["configuration_digest"],
                    run["model_evidence_hash"],
                    run["tools_hash"],
                    run["trace_id"],
                    run["created_at"],
                    run["integrity_hash"],
                    Jsonb(run),
                ),
            )
        return run

    def add_step(self, step: dict[str, Any]) -> dict[str, Any]:
        step = sealed(step)
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_conversation.session_steps "
                "(id,run_id,step_index,created_at,integrity_hash,payload) "
                "VALUES (%s,%s,%s,%s,%s,%s)",
                (
                    step["id"],
                    step["run_id"],
                    step["step_index"],
                    step["created_at"],
                    step["integrity_hash"],
                    Jsonb(step),
                ),
            )
        return step

    def add_tool_call(self, call: SessionToolCall) -> None:
        payload = call.model_dump(mode="json")
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_conversation.session_tool_calls (id,run_id,turn_id,"
                "conversation_id,owner_id,call_index,seq,dsh_call_id,tool_name,publication_id,kind,"
                "target_id,input,created_at,integrity_hash,payload) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    call.id,
                    call.run_id,
                    call.turn_id,
                    call.conversation_id,
                    call.owner_id,
                    call.call_index,
                    call.seq,
                    call.dsh_call_id,
                    call.tool_name,
                    call.capability.publication_id,
                    call.kind,
                    call.target_id,
                    Jsonb(call.input),
                    call.created_at,
                    call.integrity_hash,
                    Jsonb(payload),
                ),
            )

    def add_tool_result(self, result: dict[str, Any]) -> None:
        result = sealed(result)
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_conversation.session_tool_results (tool_call_id,status,"
                "result,invocation_id,offer_id,error_code,created_at,integrity_hash,payload) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    result["tool_call_id"],
                    result["status"],
                    None if result.get("result") is None else Jsonb(result["result"]),
                    result.get("invocation_id"),
                    result.get("offer_id"),
                    result.get("error_code"),
                    result["created_at"],
                    result["integrity_hash"],
                    Jsonb(result),
                ),
            )

    def add_message(self, message: dict[str, Any]) -> None:
        message = sealed(message)
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_conversation.session_messages (id,run_id,step_index,seq,text,"
                "text_trust,created_at,integrity_hash) VALUES (%s,%s,%s,%s,%s,'untrusted',%s,%s)",
                (
                    message["id"],
                    message["run_id"],
                    message["step_index"],
                    message["seq"],
                    message["text"],
                    message["created_at"],
                    message["integrity_hash"],
                ),
            )

    def add_ending(self, ending: dict[str, Any]) -> None:
        ending = sealed(ending)
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_conversation.session_run_endings (run_id,status,error_code,"
                "created_at,integrity_hash,payload) VALUES (%s,%s,%s,%s,%s,%s)",
                (
                    ending["run_id"],
                    ending["status"],
                    ending.get("error_code"),
                    ending["created_at"],
                    ending["integrity_hash"],
                    Jsonb(ending),
                ),
            )

    def view(self, turn_id: UUID) -> dict[str, Any] | None:
        """Ordered read model of one session turn; None for a turn without a session run."""
        with platform_connection(self._dsn) as connection:
            run = connection.execute(
                "SELECT r.id,e.status,e.error_code FROM platform_conversation.session_runs r "
                "LEFT JOIN platform_conversation.session_run_endings e ON e.run_id=r.id "
                "WHERE r.turn_id=%s",
                (turn_id,),
            ).fetchone()
            if run is None:
                return None
            rows = connection.execute(
                "SELECT m.seq,'text',m.text,NULL::text,NULL::text,NULL::text,NULL::text,"
                "NULL::jsonb,NULL::text,NULL::uuid,NULL::text "
                "FROM platform_conversation.session_messages m WHERE m.run_id=%s "
                "UNION ALL SELECT c.seq,'tool',NULL,c.tool_name,c.kind,"
                "c.payload->'capability'->>'capability_id',r.status,r.result,r.error_code,"
                "r.offer_id,CASE WHEN o.id IS NULL THEN NULL WHEN k.id IS NULL "
                "THEN 'pending_confirmation' ELSE 'confirmed' END "
                "FROM platform_conversation.session_tool_calls c "
                "LEFT JOIN platform_conversation.session_tool_results r ON r.tool_call_id=c.id "
                "LEFT JOIN platform_agent.action_offers o ON o.id=r.offer_id "
                "LEFT JOIN platform_agent.action_confirmations k ON k.offer_id=o.id "
                "WHERE c.run_id=%s ORDER BY 1",
                (run[0], run[0]),
            ).fetchall()
        items: list[dict[str, Any]] = []
        for (
            _seq,
            kind,
            text,
            name,
            tool_kind,
            capability,
            status,
            result,
            code,
            offer,
            state,
        ) in rows:
            if kind == "text":
                items.append({"kind": "text", "text": text})
                continue
            items.append(
                {
                    "kind": "tool",
                    "tool_name": name,
                    "tool_kind": tool_kind,
                    "capability_id": capability,
                    "status": status or "pending",
                    "result": result,
                    "error_code": code,
                    "offer_id": None if offer is None else str(offer),
                    "offer_state": state,
                }
            )
        return {
            "is_session": True,
            "run_status": run[1] or "running",
            "error_code": run[2],
            "items": items,
        }

    def history(self, conversation_id: UUID, before: datetime) -> list[dict[str, Any]]:
        """Earlier turns of the conversation in order: user text, reply text or session records."""
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT t.id,t.created_at,m.payload->>'text',a.payload->>'text', r.id "
                "FROM platform_conversation.turns t "
                "JOIN platform_conversation.messages m ON m.turn_id=t.id "
                "LEFT JOIN platform_conversation.assistant_responses a ON a.turn_id=t.id "
                "LEFT JOIN platform_conversation.session_runs r ON r.turn_id=t.id "
                "WHERE t.conversation_id=%s AND t.created_at<%s AND t.status='completed' "
                "ORDER BY t.created_at,t.id",
                (conversation_id, before),
            ).fetchall()
            entries: list[dict[str, Any]] = []
            for _turn_id, _created, user_text, reply, run_id in rows:
                entries.append({"kind": "user", "text": user_text})
                if run_id is None:
                    if reply:
                        entries.append({"kind": "assistant", "text": reply})
                    continue
                rows = connection.execute(
                    "SELECT m.seq,'m',m.text,NULL::text,NULL::text,NULL::jsonb,NULL::jsonb "
                    "FROM platform_conversation.session_messages m WHERE m.run_id=%s "
                    "UNION ALL SELECT c.seq,'c',NULL,c.dsh_call_id,c.tool_name,c.input,r.result "
                    "FROM platform_conversation.session_tool_calls c "
                    "LEFT JOIN platform_conversation.session_tool_results r ON r.tool_call_id=c.id "
                    "WHERE c.run_id=%s ORDER BY 1",
                    (run_id, run_id),
                ).fetchall()
                for _seq, kind, text, call_id, name, call_input, call_result in rows:
                    if kind == "m":
                        entries.append({"kind": "assistant", "text": text})
                        continue
                    entries.append(
                        {
                            "kind": "tool_call",
                            "call_id": call_id,
                            "name": name,
                            "payload": call_input,
                        }
                    )
                    entries.append(
                        {"kind": "tool_result", "call_id": call_id, "payload": call_result or {}}
                    )
        return entries


def require(value: object, code: str) -> None:
    if not value:
        raise AgentError(code)
