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

CAPABILITY_NAME_SQL = (
    "(SELECT x.payload->'declaration'->>'name' FROM platform_publication.candidates x "
    "WHERE x.id=(c.payload->'capability'->>'candidate_id')::uuid) "
)
PENDING_TURNS_BASE = (
    "SELECT turn.id FROM platform_conversation.turns turn "
    "JOIN platform_conversation.heads conversation ON conversation.id=turn.conversation_id "
    "JOIN platform_conversation.turn_outbox event ON event.turn_id=turn.id AND event.revision=1 "
    "WHERE conversation.mode IN ('runtime','candidate_test') AND conversation.status='active' "
    "AND turn.status='accepted' "
    "AND NOT EXISTS (SELECT 1 FROM platform_conversation.routing_claims claim "
    "WHERE claim.turn_id=turn.id) "
    "AND NOT EXISTS (SELECT 1 FROM platform_conversation.session_runs run "
    "WHERE run.turn_id=turn.id) "
    "AND (conversation.mode='runtime' OR ("
    "NOT EXISTS (SELECT 1 FROM platform_agent.runtime_test_attempts attempt "
    "WHERE attempt.conversation_id=conversation.id) "
    "AND NOT EXISTS (SELECT 1 FROM platform_agent.routing_evaluation_conversations link "
    "WHERE link.conversation_id=conversation.id)))"
)
BROWSER_SETTLING_GATE = (
    " AND NOT EXISTS (SELECT 1 FROM platform_browser.pending_action settling "
    "WHERE settling.conversation_id=conversation.id "
    "AND settling.state IN ('confirmed','answered') "
    "AND settling.decided_at > now() - interval '2 minutes') "
    "AND NOT EXISTS (SELECT 1 FROM platform_browser.takeover_input waiting "
    "JOIN platform_browser.takeover takeover ON takeover.id=waiting.takeover_id "
    "WHERE takeover.conversation_id=conversation.id AND waiting.consumed_at IS NULL "
    "AND waiting.created_at > now() - interval '2 minutes')"
)
PENDING_TURNS_CORE = PENDING_TURNS_BASE + BROWSER_SETTLING_GATE
PENDING_TURNS_TAIL = (
    " AND (%s::uuid IS NULL OR event.sequence > ("
    "SELECT cursor.sequence FROM platform_conversation.turn_outbox cursor "
    "WHERE cursor.turn_id=%s AND cursor.revision=1)) "
    "ORDER BY event.sequence LIMIT %s"
)
PENDING_TURNS_SQL = PENDING_TURNS_CORE + PENDING_TURNS_TAIL
ACTION_REPLAY_MESSAGE = "已生成待确认的操作，需用户在页面确认后才会执行。"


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

    def add_attachment_call(self, call: dict[str, Any]) -> None:
        call = sealed(call)
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_conversation.session_attachment_calls (id,run_id,turn_id,"
                "conversation_id,owner_id,tool_name,input,status,result,error_code,created_at,"
                "integrity_hash) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    call["id"],
                    call["run_id"],
                    call["turn_id"],
                    call["conversation_id"],
                    call["owner_id"],
                    call["tool_name"],
                    Jsonb(call["input"]),
                    call["status"],
                    None if call["result"] is None else Jsonb(call["result"]),
                    call["error_code"],
                    call["created_at"],
                    call["integrity_hash"],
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

    def is_runtime_test_conversation(self, conversation_id: UUID) -> bool:
        """Trusted linkage: the conversation was created for a runtime-test attempt."""
        with platform_connection(self._dsn) as connection:
            present = connection.execute(
                "SELECT to_regclass('platform_agent.runtime_test_attempts') IS NOT NULL"
            ).fetchone()
            if not present or not present[0]:
                return False
            row = connection.execute(
                "SELECT 1 FROM platform_agent.runtime_test_attempts WHERE conversation_id=%s",
                (conversation_id,),
            ).fetchone()
        return row is not None

    def pending_turns(self, limit: int, after: UUID | None = None) -> tuple[UUID, ...]:
        """Accepted turns of active runtime or candidate-test conversations for the session loop.

        Conversations driven directly by the runtime-test or evaluation workers are excluded.
        """
        if type(limit) is not int or not 1 <= limit <= 100:
            raise AgentError("invalid_runtime_turn_batch")
        with platform_connection(self._dsn) as connection:
            gated = connection.execute(
                "SELECT to_regclass('platform_browser.pending_action') IS NOT NULL "
                "AND to_regclass('platform_browser.takeover_input') IS NOT NULL"
            ).fetchone()
            statement = (
                PENDING_TURNS_SQL if gated and gated[0] else PENDING_TURNS_BASE + PENDING_TURNS_TAIL
            )
            rows = connection.execute(statement, (after, after, limit)).fetchall()
        return tuple(UUID(str(row[0])) for row in rows)

    def view(self, turn_id: UUID) -> dict[str, Any] | None:
        """Ordered read model of one session turn; None for a turn without a session run."""
        with platform_connection(self._dsn) as connection:
            present = connection.execute(
                "SELECT to_regclass('platform_conversation.session_runs') IS NOT NULL"
            ).fetchone()
            if not present or not present[0]:
                return None
            run = connection.execute(
                "SELECT r.id,e.status,e.error_code FROM platform_conversation.session_runs r "
                "LEFT JOIN platform_conversation.session_run_endings e ON e.run_id=r.id "
                "WHERE r.turn_id=%s",
                (turn_id,),
            ).fetchone()
            if run is None:
                return None
            offers_present = connection.execute(
                "SELECT to_regclass('platform_agent.action_offers') IS NOT NULL "
                "AND to_regclass('platform_agent.action_confirmations') IS NOT NULL"
            ).fetchone()
            with_offers = bool(offers_present and offers_present[0])
            offer_state = (
                "CASE WHEN o.id IS NULL THEN NULL WHEN k.id IS NULL "
                "THEN 'pending_confirmation' ELSE 'confirmed' END"
                if with_offers
                else "NULL::text"
            )
            offer_joins = (
                "LEFT JOIN platform_agent.action_offers o ON o.id=r.offer_id "
                "LEFT JOIN platform_agent.action_confirmations k ON k.offer_id=o.id "
                if with_offers
                else ""
            )
            rows = connection.execute(
                "SELECT m.seq,'text',m.text,NULL::text,NULL::text,NULL::text,NULL::text,"
                "NULL::jsonb,NULL::text,NULL::uuid,NULL::text,NULL::text,m.created_at "
                "FROM platform_conversation.session_messages m WHERE m.run_id=%s "
                "UNION ALL SELECT c.seq,'tool',NULL,c.tool_name,c.kind,"
                "c.payload->'capability'->>'capability_id',r.status,r.result,r.error_code,"
                "r.offer_id,"
                + offer_state
                + ","
                + CAPABILITY_NAME_SQL
                + ", c.created_at FROM platform_conversation.session_tool_calls c "
                "LEFT JOIN platform_conversation.session_tool_results r ON r.tool_call_id=c.id "
                + offer_joins
                + "WHERE c.run_id=%s ORDER BY 1",
                (run[0], run[0]),
            ).fetchall()
        items: list[dict[str, Any]] = []
        stamps: list[Any] = []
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
            capability_name,
            created,
        ) in rows:
            stamps.append(created)
            if kind == "text":
                items.append({"kind": "text", "text": text})
                continue
            items.append(
                {
                    "kind": "tool",
                    "tool_name": name,
                    "tool_kind": tool_kind,
                    "capability_id": capability,
                    "capability_name": capability_name,
                    "status": status or "pending",
                    "result": result,
                    "error_code": code,
                    "offer_id": None if offer is None else str(offer),
                    "offer_state": state,
                }
            )
        with platform_connection(self._dsn) as connection:
            present = connection.execute(
                "SELECT to_regclass('platform_conversation.session_attachment_calls')"
            ).fetchone()
            analytics = (
                []
                if not present or present[0] is None
                else connection.execute(
                    "SELECT tool_name, status, result, error_code, created_at"
                    " FROM platform_conversation.session_attachment_calls"
                    " WHERE run_id=%s AND (tool_name IN ('query_process_metrics','show_chart',"
                    " 'data_table_query','data_table_propose_rows','data_table_propose_table')"
                    " OR tool_name ~ '^query_data_[0-9a-f]{8}$')"
                    " ORDER BY created_at, id",
                    (run[0],),
                ).fetchall()
            )
        for name, status, result, code, created in analytics:
            # merge at its turn position: after every item recorded at or before it
            position = sum(1 for stamp in stamps if stamp <= created)
            stamps.insert(position, created)
            items.insert(
                position,
                {
                    "kind": "tool",
                    "tool_name": name,
                    "tool_kind": "Query",
                    "capability_id": None,
                    "capability_name": "问数"
                    if name.startswith("query_data_")
                    else "资料库"
                    if name.startswith("data_table_")
                    else "流程数据分析",
                    "status": status or "pending",
                    "result": result,
                    "error_code": code,
                    "offer_id": None,
                    "offer_state": None,
                },
            )
        with platform_connection(self._dsn) as connection:
            has_steps = connection.execute("SELECT to_regclass('platform_browser.step')").fetchone()
            steps = (
                []
                if not has_steps or has_steps[0] is None
                else connection.execute(
                    "SELECT id, tool_name, url, page_title, action, screenshot_id IS NOT NULL,"
                    " outcome, error_code, created_at FROM platform_browser.step"
                    " WHERE run_id=%s ORDER BY created_at, id",
                    (run[0],),
                ).fetchall()
            )
        for step, name, url, title, action, has_shot, outcome, code, created in steps:
            position = sum(1 for stamp in stamps if stamp <= created)
            stamps.insert(position, created)
            items.insert(
                position,
                {
                    "kind": "tool",
                    "tool_name": name,
                    "tool_kind": "Query",
                    "capability_id": None,
                    "capability_name": "浏览器操作",
                    "status": "ok" if outcome == "ok" else "error",
                    "result": {
                        "step_id": str(step),
                        "url": url,
                        "title": title,
                        "action": action,
                        "has_screenshot": bool(has_shot),
                    },
                    "error_code": code,
                    "offer_id": None,
                    "offer_state": None,
                },
            )
        with platform_connection(self._dsn) as connection:
            has_pending = connection.execute(
                "SELECT to_regclass('platform_browser.pending_action')"
            ).fetchone()
            pending = (
                []
                if not has_pending or has_pending[0] is None
                else connection.execute(
                    "SELECT id, kind, state, created_at FROM platform_browser.pending_action"
                    " WHERE run_id=%s ORDER BY created_at, id",
                    (run[0],),
                ).fetchall()
            )
        with platform_connection(self._dsn) as connection:
            has_takeover = connection.execute(
                "SELECT to_regclass('platform_browser.takeover')"
            ).fetchone()
            takeovers = (
                []
                if not has_takeover or has_takeover[0] is None
                else connection.execute(
                    "SELECT id, state, created_at FROM platform_browser.takeover"
                    " WHERE run_id=%s ORDER BY created_at, id",
                    (run[0],),
                ).fetchall()
            )
        for identity, state, created in takeovers:
            position = sum(1 for stamp in stamps if stamp <= created)
            stamps.insert(position, created)
            items.insert(
                position,
                {
                    "kind": "tool",
                    "tool_name": "browser_handoff",
                    "tool_kind": "Action",
                    "capability_id": None,
                    "capability_name": "浏览器操作",
                    "status": "ok",
                    "result": {"takeover_id": str(identity), "state": state, "takeover": True},
                    "error_code": None,
                    "offer_id": None,
                    "offer_state": None,
                },
            )
        for identity, kind, state, created in pending:
            position = sum(1 for stamp in stamps if stamp <= created)
            stamps.insert(position, created)
            items.insert(
                position,
                {
                    "kind": "tool",
                    "tool_name": "browser_act" if kind == "act" else "browser_ask_user",
                    "tool_kind": "Action",
                    "capability_id": None,
                    "capability_name": "浏览器操作",
                    "status": "ok",
                    "result": {"pending_id": str(identity), "state": state, "pending": True},
                    "error_code": None,
                    "offer_id": None,
                    "offer_state": None,
                },
            )
        with platform_connection(self._dsn) as connection:
            has_grant = connection.execute(
                "SELECT to_regclass('platform_browser.task_grant')"
            ).fetchone()
            plans = (
                []
                if not has_grant or has_grant[0] is None
                else connection.execute(
                    "SELECT id, state, created_at FROM platform_browser.task_grant"
                    " WHERE run_id=%s ORDER BY created_at, id",
                    (run[0],),
                ).fetchall()
            )
        for identity, state, created in plans:
            position = sum(1 for stamp in stamps if stamp <= created)
            stamps.insert(position, created)
            items.insert(
                position,
                {
                    "kind": "tool",
                    "tool_name": "browser_plan",
                    "tool_kind": "Action",
                    "capability_id": None,
                    "capability_name": "浏览器操作",
                    "status": "ok",
                    "result": {"plan_id": str(identity), "state": state, "plan": True},
                    "error_code": None,
                    "offer_id": None,
                    "offer_state": None,
                },
            )
        with platform_connection(self._dsn) as connection:
            has_schedules = connection.execute(
                "SELECT to_regclass('platform_agent.scheduled_tasks')"
            ).fetchone()
            proposals = (
                []
                if not has_schedules or has_schedules[0] is None
                else connection.execute(
                    "SELECT id, state, title, created_at FROM platform_agent.scheduled_tasks"
                    " WHERE source_run_id=%s ORDER BY created_at, id",
                    (run[0],),
                ).fetchall()
            )
        for identity, state, title, created in proposals:
            position = sum(1 for stamp in stamps if stamp <= created)
            stamps.insert(position, created)
            items.insert(
                position,
                {
                    "kind": "tool",
                    "tool_name": "schedule_task_propose",
                    "tool_kind": "Action",
                    "capability_id": None,
                    "capability_name": "定时任务",
                    "status": "ok",
                    "result": {"proposal_id": str(identity), "state": state, "title": title},
                    "error_code": None,
                    "offer_id": None,
                    "offer_state": None,
                },
            )
        return {
            "is_session": True,
            "run_status": run[1] or "running",
            "error_code": run[2],
            "items": items,
        }

    def agent_model_policy(self, agent_version_id: UUID) -> dict[str, Any] | None:
        """Model policy reference recorded in the frozen agent version."""
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload->'configuration'->'model_policy' FROM platform_agent.versions "
                "WHERE id=%s",
                (agent_version_id,),
            ).fetchone()
        return None if row is None else row[0]

    def turn_reply_text(self, turn_id: UUID) -> str:
        """The agent's visible reply text of one session turn, in order."""
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT m.text FROM platform_conversation.session_messages m "
                "JOIN platform_conversation.session_runs r ON r.id=m.run_id "
                "WHERE r.turn_id=%s ORDER BY m.seq",
                (turn_id,),
            ).fetchall()
        return "\n".join(str(row[0]) for row in rows)

    def turn_evidence(self, turn_id: UUID) -> dict[str, Any] | None:
        """Ending status and ordered tool calls (with result and invocation) of one session turn."""
        with platform_connection(self._dsn) as connection:
            run = connection.execute(
                "SELECT r.id,e.status FROM platform_conversation.session_runs r "
                "LEFT JOIN platform_conversation.session_run_endings e ON e.run_id=r.id "
                "WHERE r.turn_id=%s",
                (turn_id,),
            ).fetchone()
            if run is None:
                return None
            rows = connection.execute(
                "SELECT c.id,c.kind,c.payload->'capability',c.target_id,r.status,r.invocation_id,"
                + CAPABILITY_NAME_SQL
                + "FROM platform_conversation.session_tool_calls c "
                "LEFT JOIN platform_conversation.session_tool_results r ON r.tool_call_id=c.id "
                "WHERE c.run_id=%s ORDER BY c.seq",
                (run[0],),
            ).fetchall()
            first = connection.execute(
                "SELECT min(created_at) FROM platform_conversation.session_tool_calls"
                " WHERE run_id=%s",
                (run[0],),
            ).fetchone()
            present = connection.execute(
                "SELECT to_regclass('platform_conversation.session_attachment_calls')"
            ).fetchone()
            data_qa = (
                []
                if not present or present[0] is None
                else connection.execute(
                    "SELECT id, tool_name, status, created_at"
                    " FROM platform_conversation.session_attachment_calls"
                    " WHERE run_id=%s AND tool_name ~ '^query_data_[0-9a-f]{8}$'"
                    " ORDER BY created_at, id",
                    (run[0],),
                ).fetchall()
            )
        return {
            "ending": run[1],
            "first_capability_call_at": first[0] if first else None,
            "data_qa_calls": [
                {"id": row[0], "tool_name": row[1], "status": row[2], "created_at": row[3]}
                for row in data_qa
            ],
            "calls": [
                {
                    "id": row[0],
                    "kind": row[1],
                    "capability": row[2],
                    "target_id": row[3],
                    "status": row[4],
                    "invocation_id": row[5],
                    "capability_name": row[6],
                }
                for row in rows
            ],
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
                present = connection.execute(
                    "SELECT to_regclass('platform_agent.action_executions') IS NOT NULL "
                    "AND to_regclass('platform_agent.action_offers') IS NOT NULL "
                    "AND to_regclass('platform_agent.action_confirmations') IS NOT NULL"
                ).fetchone()
                has_offers = bool(present and present[0])
                enterprise = connection.execute(
                    "SELECT to_regclass('platform_agent.enterprise_action_executions') IS NOT NULL"
                ).fetchone()
                has_enterprise = has_offers and bool(enterprise and enterprise[0])
                state = (
                    "CASE WHEN o.id IS NULL THEN NULL WHEN k.id IS NULL THEN 'pending' "
                    "WHEN e.id IS NULL "
                    + ("AND ee.id IS NULL " if has_enterprise else "")
                    + "THEN 'confirmed' ELSE 'executed' END"
                    if has_offers
                    else "NULL::text"
                )
                joins = (
                    "LEFT JOIN platform_agent.action_offers o ON o.id=r.offer_id "
                    "LEFT JOIN platform_agent.action_confirmations k ON k.offer_id=o.id "
                    "LEFT JOIN platform_agent.action_executions e ON e.invocation_id=k.id "
                    + (
                        "LEFT JOIN platform_agent.enterprise_action_executions ee "
                        "ON ee.invocation_id=k.id "
                        if has_enterprise
                        else ""
                    )
                    if has_offers
                    else ""
                )
                rows = connection.execute(
                    "SELECT m.seq,'m',m.text,NULL::text,NULL::text,NULL::jsonb,NULL::jsonb,"
                    "NULL::text,NULL::text,NULL::text,NULL::text "
                    "FROM platform_conversation.session_messages m WHERE m.run_id=%s "
                    "UNION ALL SELECT c.seq,'c',NULL,c.dsh_call_id,c.tool_name,c.input,r.result,"
                    "c.kind,r.error_code," + state + ",r.status "
                    "FROM platform_conversation.session_tool_calls c "
                    "LEFT JOIN platform_conversation.session_tool_results r ON r.tool_call_id=c.id "
                    + joins
                    + "WHERE c.run_id=%s ORDER BY 1",
                    (run_id, run_id),
                ).fetchall()
                for (
                    _seq,
                    kind,
                    text,
                    call_id,
                    name,
                    call_input,
                    call_result,
                    tool_kind,
                    error_code,
                    offer_state,
                    _status,
                ) in rows:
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
                    payload: Any = call_result
                    if tool_kind == "Action" and (
                        not isinstance(call_result, dict)
                        or "offer_id" in call_result
                        or error_code
                        or call_result is None
                    ):
                        payload = {
                            "message": ACTION_REPLAY_MESSAGE,
                            "offer_status": offer_state or ("error" if error_code else "none"),
                            **({"error_code": error_code} if error_code else {}),
                        }
                    entries.append(
                        {"kind": "tool_result", "call_id": call_id, "payload": payload or {}}
                    )
        return entries


def require(value: object, code: str) -> None:
    if not value:
        raise AgentError(code)
