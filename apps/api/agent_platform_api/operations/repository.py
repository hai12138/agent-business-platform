import hashlib
from datetime import UTC, datetime
from typing import Any, Literal

from psycopg import sql
from psycopg.rows import dict_row

from agent_platform_api.persistence.connection import platform_connection

from .models import Observation, ObservationPage, ObservationQuery, decode_cursor, encode_cursor

# The projection intentionally selects metadata, never raw payloads, prompts, contact data or keys.
AUDIT_SQL = """
SELECT id,'integration'::text source,(payload->>'occurred_at')::timestamptz occurred_at,
 (payload->>'actor_id')::uuid actor_id,payload->>'operation' action,
 'data_source'::text resource_type,
 (payload->>'source_id')::uuid resource_id,'recorded'::text outcome,payload->>'trace_id' trace_id,
 NULL::uuid business_id,NULL::uuid instance_id,NULL::uuid command_id,NULL::uuid agent_id,
 NULL::text error_code FROM platform_integration.outbox
UNION ALL
SELECT id,'capability',(payload->>'occurred_at')::timestamptz,
 (payload->>'actor_id')::uuid,payload->>'operation','enterprise_capability',capability_id,
 'recorded',payload->>'trace_id',NULL,NULL,NULL,NULL,NULL FROM platform_capability.outbox
UNION ALL
SELECT id, 'access'::text source, timestamp occurred_at, subject_id actor_id, action,
 resource_type, resource_id, decision outcome, trace_id, NULL::uuid business_id,
 NULL::uuid instance_id, NULL::uuid command_id, NULL::uuid agent_id,
 CASE WHEN decision='deny' THEN decision_code END error_code
 FROM platform_access.decision_audit
UNION ALL
SELECT id, 'identity', occurred_at, actor_id, operation, aggregate_type, aggregate_id,
 'recorded', trace_id::text, NULL,NULL,NULL,NULL,NULL FROM platform_fact.outbox
UNION ALL
SELECT id, 'role', occurred_at, NULL, event_type, aggregate_type, aggregate_id,
 status, NULL,NULL,NULL,NULL,NULL,NULL FROM platform_role.outbox
UNION ALL
SELECT id, 'business', occurred_at, NULL, event_type, 'business_event', NULL,
 'recorded', NULL,NULL,NULL,NULL,NULL,NULL FROM platform_business.outbox
UNION ALL
SELECT id, 'agent', (payload->>'occurred_at')::timestamptz, actor_id,
 payload->>'operation', 'agent', aggregate_id, 'recorded', payload->>'trace_id',
 NULL,NULL,NULL,aggregate_id,NULL FROM platform_agent.outbox
UNION ALL
SELECT o.id, 'release', (r.payload->>'recorded_at')::timestamptz,
 r.actor_id,r.operation,'release',r.resource_id,'recorded',
 r.payload->>'trace_id',NULL,NULL,NULL,NULL,NULL
 FROM platform_release.outbox o JOIN platform_release.receipt r ON r.id=o.receipt_id
UNION ALL
SELECT id,'runtime',occurred_at,actor_id,event_type,
 CASE WHEN instance_id IS NULL THEN 'workflow_event' ELSE 'business_instance' END,
 COALESCE(instance_id,aggregate_id),COALESCE(outcome,'recorded'),trace_id::text,
 business_id,instance_id,command_id,NULL,error_code FROM platform_runtime.events
"""

RUNTIME_SQL = """
SELECT c.id,'command'::text source,c.updated_at occurred_at,c.actor_id,
 c.kind action,'runtime_command'::text resource_type,c.id resource_id,
 c.state outcome,c.trace_id::text,c.business_id,
 CASE WHEN c.kind='start' THEN c.target_id WHEN c.kind='task' THEN t.instance_id END instance_id,
 c.id command_id, av.agent_id,c.error_code, t.id task_id
 FROM platform_runtime.commands c
 LEFT JOIN platform_runtime.human_tasks t ON c.kind='task' AND t.id=c.target_id
 LEFT JOIN platform_agent.action_executions ax ON ax.command_id=c.id
 LEFT JOIN platform_agent.action_confirmations ac ON ac.id=ax.invocation_id
 LEFT JOIN platform_agent.versions av ON av.id=(ac.payload->>'agent_version_id')::uuid
UNION ALL
SELECT e.id,'runtime',e.occurred_at,e.actor_id,e.event_type,
 CASE WHEN e.instance_id IS NULL THEN 'workflow_event' ELSE 'business_instance' END,
 COALESCE(e.instance_id,e.aggregate_id),COALESCE(e.outcome,'recorded'),e.trace_id::text,
 e.business_id,COALESCE(e.instance_id,t.instance_id,
 CASE WHEN c.kind='start' THEN c.target_id END),e.command_id,av.agent_id,e.error_code,t.id
 FROM platform_runtime.events e
 LEFT JOIN platform_runtime.commands c ON c.id=e.command_id
 LEFT JOIN platform_runtime.human_tasks t ON c.kind='task' AND t.id=c.target_id
 LEFT JOIN platform_agent.action_executions ax ON ax.command_id=c.id
 LEFT JOIN platform_agent.action_confirmations ac ON ac.id=ax.invocation_id
 LEFT JOIN platform_agent.versions av ON av.id=(ac.payload->>'agent_version_id')::uuid
UNION ALL
SELECT i.id,'instance',i.updated_at,i.applicant_id,'instance_state','business_instance',
 i.id,i.workflow_state,NULL,i.business_id,i.id,NULL,NULL,NULL,NULL
 FROM platform_runtime.instances i
UNION ALL
SELECT t.id,'task',t.updated_at,NULL,t.node_id,'human_task',t.id,t.state,NULL,
 i.business_id,t.instance_id,t.pending_command_id,NULL,t.error_code,t.id
 FROM platform_runtime.human_tasks t JOIN platform_runtime.instances i ON i.id=t.instance_id
UNION ALL
SELECT inv.id,'invocation',inv.created_at,inv.owner_id,inv.mode,'agent_invocation',
 inv.id,'recorded',inv.trace_id::text,inv.business_id,inv.target_instance_id,NULL,
 v.agent_id,NULL,inv.target_task_id
 FROM platform_agent.invocations inv JOIN platform_agent.versions v ON v.id=inv.agent_version_id
UNION ALL
SELECT c.id,'model',COALESCE(f.completed_at,c.created_at),c.owner_id,c.source,'model_call',
 c.id,COALESCE(f.status,'pending'),c.trace_id::text,c.business_id,NULL,NULL,
 av.agent_id,f.payload->>'diagnostic_code',NULL
 FROM platform_provider_execution.claim c
 JOIN platform_provider_execution.admission a ON a.id=c.admission_id
 LEFT JOIN platform_provider_execution.completion f ON f.claim_id=c.id
 LEFT JOIN platform_conversation.routing_claims rc
 ON c.source='agent_intent' AND rc.id=c.source_id
 LEFT JOIN platform_agent.versions av ON av.id=rc.agent_version_id
"""


def predicate(query: ObservationQuery, as_of: datetime) -> tuple[sql.Composed, list[Any]]:
    parts: list[sql.Composable] = [sql.SQL("occurred_at <= %s")]
    values: list[Any] = [as_of]
    for name in ("source", "outcome", "business_id", "instance_id", "actor_id", "trace_id"):
        value = getattr(query, name)
        if value is not None:
            parts.append(sql.SQL("{} = %s").format(sql.Identifier(name)))
            values.append(str(value) if name == "trace_id" else value)
    if query.exceptions:
        parts.append(
            sql.SQL(
                "(error_code IS NOT NULL OR outcome IN "
                "('failed','outcome_unknown','intervention_required','unknown','blocked'))"
            )
        )
    if query.from_time:
        parts.append(sql.SQL("occurred_at >= %s"))
        values.append(query.from_time)
    if query.query.strip():
        parts.append(
            sql.SQL(
                "strpos(lower(concat_ws(' ',id,action,resource_type,resource_id,"
                "trace_id,business_id,instance_id,command_id,task_id,agent_id,error_code)),%s)>0"
            )
        )
        values.append(query.query.strip().lower())
    return sql.SQL(" AND ").join(parts), values


class OperationsRepository:
    def __init__(self, dsn: str) -> None:
        self.dsn = dsn

    def observations(
        self, kind: Literal["audit", "runtime"], query: ObservationQuery
    ) -> ObservationPage:
        as_of = min(query.as_of or datetime.now(UTC), datetime.now(UTC))
        condition, values = predicate(query, as_of)
        base = sql.SQL("WITH observations AS ({}) ").format(
            sql.SQL(
                "SELECT a.*,NULL::uuid task_id FROM (" + AUDIT_SQL + ") a"
                if kind == "audit"
                else RUNTIME_SQL
            )
        )
        with platform_connection(self.dsn, row_factory=dict_row) as connection:
            count = connection.execute(
                base + sql.SQL("SELECT count(*) total FROM observations WHERE ") + condition, values
            ).fetchone()
            if query.cursor:
                condition += sql.SQL(" AND (occurred_at,source,id)<(%s,%s,%s)")
                values += list(decode_cursor(query.cursor))
            rows = connection.execute(
                base
                + sql.SQL("SELECT * FROM observations WHERE ")
                + condition
                + sql.SQL(" ORDER BY occurred_at DESC,source DESC,id DESC LIMIT %s"),
                [*values, query.limit + 1],
            ).fetchall()
        items = tuple(Observation.model_validate(row) for row in rows[: query.limit])
        page = ObservationPage(
            items=items,
            total=count["total"] if count else 0,
            as_of=as_of,
            next_cursor=encode_cursor(items[-1]) if len(rows) > query.limit else None,
        )
        return page.model_copy(
            update={"digest": hashlib.sha256(page.model_dump_json().encode()).hexdigest()}
        )

    def summary(self, environment: str) -> dict[str, int]:
        with platform_connection(self.dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                """WITH instances AS (
                SELECT i.* FROM platform_runtime.instances i JOIN platform_runtime.deployments d
                ON d.id=i.deployment_id WHERE d.environment=%(environment)s
              ), tasks AS (
                SELECT t.* FROM platform_runtime.human_tasks t
                JOIN instances i ON i.id=t.instance_id
              ), commands AS (
                SELECT c.* FROM platform_runtime.commands c WHERE EXISTS (
                  SELECT 1 FROM platform_runtime.deployments d
                  WHERE d.version_id=c.version_id AND d.environment=%(environment)s)
              ) SELECT
              (SELECT count(*) FROM instances) instances,
              (SELECT count(*) FROM instances
                WHERE workflow_state NOT IN ('completed','cancelled')) active_instances,
              (SELECT count(*) FROM tasks
                WHERE state NOT IN ('completed','cancelled')) active_tasks,
              (SELECT count(*) FROM commands
                WHERE state IN ('failed','outcome_unknown')) command_exceptions,
              (SELECT count(*) FROM instances
                WHERE workflow_state='intervention_required') intervention_instances,
              (SELECT count(*) FROM platform_release.deployment
                WHERE state='active' AND environment=%(environment)s) active_releases,
              (SELECT count(*) FROM platform_release.channel
                WHERE deployment_id IS NOT NULL AND environment=%(environment)s) bound_channels,
              (SELECT count(DISTINCT agent_id) FROM platform_release.deployment
                WHERE state='active' AND environment=%(environment)s) published_agents
            """,
                {"environment": environment},
            ).fetchone()
            return dict(row) if row else {}
