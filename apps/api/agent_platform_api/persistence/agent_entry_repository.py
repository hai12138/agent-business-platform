from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb

from agent_platform_api.agent.entry_domain import (
    AgentRuntimeConfiguration,
    AgentRuntimeEvent,
    HumanEntrySelector,
    SubjectEntrySelector,
)
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.business.version import snapshot_hash

from .connection import platform_connection


class PostgresAgentEntryRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self._dsn):
            yield

    @staticmethod
    def _configuration(payload: dict[str, object], digest: str) -> AgentRuntimeConfiguration:
        configuration = AgentRuntimeConfiguration.model_validate(payload)
        if (
            configuration.digest != digest
            or snapshot_hash(configuration.model_dump(mode="json", exclude={"digest"})) != digest
        ):
            raise AgentError("agent_runtime_integrity_conflict")
        return configuration

    def get(self, identifier: UUID) -> AgentRuntimeConfiguration:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload,digest FROM platform_agent.runtime_configurations WHERE id=%s",
                (identifier,),
            ).fetchone()
        if row is None:
            raise AgentError("agent_runtime_not_found")
        return self._configuration(row[0], row[1])

    def find(self, version_id: UUID) -> AgentRuntimeConfiguration | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload,digest FROM platform_agent.runtime_configurations "
                "WHERE agent_version_id=%s",
                (version_id,),
            ).fetchone()
        return self._configuration(row[0], row[1]) if row else None

    def list_configurations(self, limit: int, offset: int) -> tuple[AgentRuntimeConfiguration, ...]:
        if not 1 <= limit <= 100 or offset < 0:
            raise AgentError("invalid_page")
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT payload,digest FROM platform_agent.runtime_configurations "
                "ORDER BY id LIMIT %s OFFSET %s", (limit, offset)
            ).fetchall()
        return tuple(self._configuration(row[0], row[1]) for row in rows)

    def save(self, config: AgentRuntimeConfiguration, expected: int) -> None:
        payload = config.model_dump(mode="json")
        self._configuration(payload, config.digest)
        if expected < 0 or config.revision != expected + 1:
            raise AgentError("agent_runtime_revision_conflict")
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT payload,digest FROM platform_agent.runtime_configurations "
                "WHERE id=%s OR agent_version_id=%s",
                (config.id, config.agent_version_id),
            ).fetchall()
            if expected == 0:
                if rows:
                    raise AgentError("agent_runtime_revision_conflict")
                connection.execute(
                    "INSERT INTO platform_agent.runtime_configurations "
                    "(id,agent_id,agent_version_id,agent_hash,revision,digest,payload) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                    (
                        config.id,
                        config.agent_id,
                        config.agent_version_id,
                        config.agent_hash,
                        config.revision,
                        config.digest,
                        Jsonb(payload),
                    ),
                )
            else:
                if len(rows) != 1:
                    raise AgentError("agent_runtime_revision_conflict")
                previous = self._configuration(rows[0][0], rows[0][1])
                if (
                    previous.id,
                    previous.agent_id,
                    previous.agent_version_id,
                    previous.agent_hash,
                    previous.revision,
                ) != (
                    config.id,
                    config.agent_id,
                    config.agent_version_id,
                    config.agent_hash,
                    expected,
                ):
                    raise AgentError("agent_runtime_revision_conflict")
                changed = connection.execute(
                    "UPDATE platform_agent.runtime_configurations "
                    "SET revision=%s,digest=%s,payload=%s "
                    "WHERE id=%s AND revision=%s",
                    (config.revision, config.digest, Jsonb(payload), config.id, expected),
                )
                if changed.rowcount != 1:
                    raise AgentError("agent_runtime_revision_conflict")
            connection.execute(
                "INSERT INTO platform_agent.runtime_configuration_revisions "
                "(configuration_id,revision,digest,actor_id,payload) VALUES (%s,%s,%s,%s,%s)",
                (config.id, config.revision, config.digest, config.actor_id, Jsonb(payload)),
            )
            access: tuple[tuple[str, int, UUID | None, UUID | None], ...]
            if isinstance(config.policy.access, HumanEntrySelector):
                access = tuple(
                    ("access_user", position, user_id, None)
                    for position, user_id in enumerate(config.policy.access.user_ids)
                )
            elif isinstance(config.policy.access, SubjectEntrySelector):
                access = ()
            else:
                access = tuple(
                    ("access_role", position, None, role_id)
                    for position, role_id in enumerate(config.policy.access.role_ids)
                )
            audience = tuple(
                ("audience_user", position, user_id, None)
                for position, user_id in enumerate(config.policy.test_audience_user_ids)
            )
            for selector, position, user_id, role_id in (*access, *audience):
                connection.execute(
                    "INSERT INTO platform_agent.runtime_entry_subjects "
                    "(configuration_id,revision,selector,position,user_id,role_id) "
                    "VALUES (%s,%s,%s,%s,%s,%s)",
                    (config.id, config.revision, selector, position, user_id, role_id),
                )
            event = AgentRuntimeEvent(
                id=uuid4(),
                configuration_id=config.id,
                revision=config.revision,
                actor_id=config.actor_id,
                trace_id=config.trace_id,
                occurred_at=datetime.now(UTC),
            )
            connection.execute(
                "INSERT INTO platform_agent.runtime_configuration_outbox "
                "(id,configuration_id,revision,actor_id,payload) VALUES (%s,%s,%s,%s,%s)",
                (
                    event.id,
                    config.id,
                    config.revision,
                    config.actor_id,
                    Jsonb(event.model_dump(mode="json")),
                ),
            )

    def history(self, identifier: UUID) -> tuple[AgentRuntimeConfiguration, ...]:
        with platform_connection(self._dsn) as connection:
            self.get(identifier)
            rows = connection.execute(
                "SELECT payload,digest FROM platform_agent.runtime_configuration_revisions "
                "WHERE configuration_id=%s ORDER BY revision",
                (identifier,),
            ).fetchall()
        return tuple(self._configuration(row[0], row[1]) for row in rows)

    def events(self, identifier: UUID) -> tuple[AgentRuntimeEvent, ...]:
        with platform_connection(self._dsn) as connection:
            self.get(identifier)
            rows = connection.execute(
                "SELECT payload FROM platform_agent.runtime_configuration_outbox "
                "WHERE configuration_id=%s ORDER BY sequence",
                (identifier,),
            ).fetchall()
        return tuple(AgentRuntimeEvent.model_validate(row[0]) for row in rows)
