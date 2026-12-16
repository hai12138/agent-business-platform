from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb

from agent_platform_api.agent.domain import (
    Agent,
    AgentConfiguration,
    AgentEvent,
    AgentRevision,
    AgentUsage,
    AgentVersion,
)
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.authorization.tenancy import creation_tenant, view_ids
from agent_platform_api.business.version import snapshot_hash

from .connection import platform_connection


class PostgresAgentRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self._dsn):
            yield

    def create(self, config: AgentConfiguration, actor_id: UUID, trace_id: UUID) -> Agent:
        now = datetime.now(UTC)
        agent = Agent(
            id=uuid4(),
            revision=1,
            configuration=config,
            created_by=actor_id,
            created_at=now,
            updated_at=now,
        )
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_agent.agents "
                "(id,revision,created_by,created_at,updated_at,payload,tenant_id) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (
                    agent.id,
                    agent.revision,
                    actor_id,
                    now,
                    now,
                    Jsonb(agent.model_dump(mode="json")),
                    creation_tenant(),
                ),
            )
            self._revision(agent, actor_id, trace_id)
            self._event(agent.id, "agent.created", actor_id, trace_id)
        return agent

    def get(self, agent_id: UUID) -> Agent:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload FROM platform_agent.agents WHERE id=%s", (agent_id,)
            ).fetchone()
        if row is None:
            raise AgentError("agent_not_found")
        return Agent.model_validate(row[0])

    def list_agents(self, limit: int, offset: int) -> tuple[Agent, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT payload FROM platform_agent.agents "
                "WHERE (%s::uuid[] IS NULL OR tenant_id = ANY(%s::uuid[])) "
                "AND NOT EXISTS (SELECT 1 FROM platform_agent.deletions d "
                "WHERE d.agent_id = agents.id) "
                "ORDER BY id LIMIT %s OFFSET %s",
                (view_ids(), view_ids(), limit, offset),
            ).fetchall()
        return tuple(Agent.model_validate(row[0]) for row in rows)

    def deleted(self, agent_id: UUID) -> bool:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT 1 FROM platform_agent.deletions WHERE agent_id=%s", (agent_id,)
            ).fetchone()
        return row is not None

    def delete(self, agent_id: UUID, actor_id: UUID, trace_id: UUID) -> None:
        with platform_connection(self._dsn) as connection:
            self.get(agent_id)
            connection.execute(
                "INSERT INTO platform_agent.deletions (agent_id,actor_id,trace_id) "
                "VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
                (agent_id, actor_id, trace_id),
            )
            self._event(agent_id, "agent.deleted", actor_id, trace_id)

    def usages(self, agent_id: UUID) -> tuple[AgentUsage, ...]:
        """Everything that still routes people or messages to this agent."""
        found: list[AgentUsage] = []
        with platform_connection(self._dsn) as connection:
            for environment, state in connection.execute(
                "SELECT environment,state FROM platform_release.deployment "
                "WHERE agent_id=%s AND state IN ('active','paused') ORDER BY environment",
                (agent_id,),
            ).fetchall():
                found.append(
                    AgentUsage(
                        kind="release_deployment",
                        label=f"发布与运行：{environment} 部署（{state}）",
                    )
                )
            for kind, environment in connection.execute(
                "SELECT c.kind,c.environment FROM platform_release.channel c "
                "JOIN platform_release.deployment d ON d.id=c.deployment_id "
                "WHERE c.agent_id=%s AND d.state IN ('active','paused') ORDER BY c.kind",
                (agent_id,),
            ).fetchall():
                found.append(
                    AgentUsage(kind="release_channel", label=f"发布渠道：{kind}（{environment}）")
                )
            if connection.execute(
                "SELECT 1 FROM platform_agent.runtime_availability "
                "WHERE agent_id=%s AND enabled LIMIT 1",
                (agent_id,),
            ).fetchone():
                found.append(AgentUsage(kind="runtime_availability", label="测试运行：已启用"))
            row = connection.execute(
                "SELECT count(*) FROM platform_channel_wechat.bindings "
                "WHERE current_agent_id=%s AND state='active'",
                (agent_id,),
            ).fetchone()
            if row and row[0]:
                found.append(
                    AgentUsage(
                        kind="wechat_binding", label=f"微信 ClawBot：{row[0]} 个绑定正在使用"
                    )
                )
            row = connection.execute(
                "SELECT count(*) FROM platform_channel_wechat.enrollment_links "
                "WHERE agent_id=%s AND revoked_at IS NULL AND expires_at>now()",
                (agent_id,),
            ).fetchone()
            if row and row[0]:
                found.append(
                    AgentUsage(
                        kind="wechat_enrollment", label=f"微信 ClawBot 开通码：{row[0]} 个有效"
                    )
                )
        return tuple(found)

    def update(
        self,
        agent_id: UUID,
        expected: int,
        config: AgentConfiguration,
        actor_id: UUID,
        trace_id: UUID,
    ) -> Agent:
        with platform_connection(self._dsn) as connection:
            current = self.get(agent_id)
            if current.revision != expected:
                raise AgentError("agent_revision_conflict")
            agent = current.model_copy(
                update={
                    "revision": expected + 1,
                    "configuration": config,
                    "updated_at": datetime.now(UTC),
                }
            )
            changed = connection.execute(
                "UPDATE platform_agent.agents SET revision=%s,updated_at=%s,payload=%s "
                "WHERE id=%s AND revision=%s",
                (
                    agent.revision,
                    agent.updated_at,
                    Jsonb(agent.model_dump(mode="json")),
                    agent_id,
                    expected,
                ),
            )
            if changed.rowcount != 1:
                raise AgentError("agent_revision_conflict")
            self._revision(agent, actor_id, trace_id)
            self._event(agent.id, "agent.updated", actor_id, trace_id)
        return agent

    def _revision(self, agent: Agent, actor_id: UUID, trace_id: UUID) -> None:
        revision = AgentRevision(
            agent_id=agent.id,
            revision=agent.revision,
            configuration=agent.configuration,
            actor_id=actor_id,
            trace_id=trace_id,
            created_at=agent.updated_at,
        )
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_agent.revisions (agent_id,revision,actor_id,payload) "
                "VALUES (%s,%s,%s,%s)",
                (agent.id, agent.revision, actor_id, Jsonb(revision.model_dump(mode="json"))),
            )

    def history(self, agent_id: UUID) -> tuple[AgentRevision, ...]:
        with platform_connection(self._dsn) as connection:
            self.get(agent_id)
            rows = connection.execute(
                "SELECT payload FROM platform_agent.revisions WHERE agent_id=%s ORDER BY revision",
                (agent_id,),
            ).fetchall()
        return tuple(AgentRevision.model_validate(row[0]) for row in rows)

    def versions(self, agent_id: UUID) -> tuple[AgentVersion, ...]:
        with platform_connection(self._dsn) as connection:
            self.get(agent_id)
            rows = connection.execute(
                "SELECT payload,hash FROM platform_agent.versions "
                "WHERE agent_id=%s ORDER BY revision",
                (agent_id,),
            ).fetchall()
        return tuple(self._version(row[0], row[1]) for row in rows)

    def version(self, agent_id: UUID, version_id: UUID) -> AgentVersion:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload,hash FROM platform_agent.versions WHERE agent_id=%s AND id=%s",
                (agent_id, version_id),
            ).fetchone()
        if row is None:
            raise AgentError("agent_version_not_found")
        return self._version(row[0], row[1])

    @staticmethod
    def _version(payload: dict[str, object], integrity_hash: str) -> AgentVersion:
        if (
            payload.get("integrity_hash") != integrity_hash
            or snapshot_hash(payload) != integrity_hash
        ):
            raise AgentError("agent_version_integrity_conflict")
        return AgentVersion.model_validate(payload)

    def store_version(self, version: AgentVersion) -> None:
        payload = version.model_dump(mode="json")
        self._version(payload, version.integrity_hash)
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_agent.versions (id,agent_id,revision,hash,actor_id,payload) "
                "VALUES (%s,%s,%s,%s,%s,%s)",
                (
                    version.id,
                    version.agent_id,
                    version.revision,
                    version.integrity_hash,
                    version.actor_id,
                    Jsonb(payload),
                ),
            )
            for position, capability in enumerate(version.capabilities):
                connection.execute(
                    "INSERT INTO platform_agent.version_capabilities "
                    "(version_id,position,publication_id,candidate_id,digest,business_id,"
                    "business_version_id,business_hash,capability_id,capability_version,payload) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (
                        version.id,
                        position,
                        capability.publication_id,
                        capability.candidate_id,
                        capability.digest,
                        capability.business_id,
                        capability.business_version_id,
                        capability.business_hash,
                        capability.capability_id,
                        capability.capability_version,
                        Jsonb(capability.model_dump(mode="json")),
                    ),
                )
            self._event(version.agent_id, "version.frozen", version.actor_id, version.trace_id)

    def _event(self, agent_id: UUID, operation: str, actor_id: UUID, trace_id: UUID) -> None:
        event = AgentEvent(
            id=uuid4(),
            aggregate_id=agent_id,
            operation=operation,
            actor_id=actor_id,
            trace_id=trace_id,
            occurred_at=datetime.now(UTC),
        )
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_agent.outbox (id,aggregate_id,actor_id,payload) "
                "VALUES (%s,%s,%s,%s)",
                (event.id, agent_id, actor_id, Jsonb(event.model_dump(mode="json"))),
            )

    def events(self, agent_id: UUID) -> tuple[AgentEvent, ...]:
        with platform_connection(self._dsn) as connection:
            self.get(agent_id)
            rows = connection.execute(
                "SELECT payload FROM platform_agent.outbox WHERE aggregate_id=%s ORDER BY sequence",
                (agent_id,),
            ).fetchall()
        return tuple(AgentEvent.model_validate(row[0]) for row in rows)
