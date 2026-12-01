from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb

from agent_platform_api.authorization.tenancy import creation_tenant, view_ids
from agent_platform_api.capability.errors import CapabilityConflict, CapabilityNotFound
from agent_platform_api.integrations.domain import (
    BindingConfiguration,
    DataSource,
    IntegrationEvent,
    binding_adapter,
)

from .connection import platform_connection


class PostgresIntegrationRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self._dsn):
            yield

    def save_source(
        self, source: DataSource, event: IntegrationEvent, expected: int | None
    ) -> DataSource:
        source = DataSource.model_validate(source.model_dump(mode="json"))
        if (event.source_id, event.revision) != (source.id, source.revision):
            raise CapabilityConflict("event_identity_mismatch")
        try:
            with platform_connection(self._dsn) as connection:
                if expected is None:
                    if source.revision != 1:
                        raise CapabilityConflict("revision_conflict")
                    connection.execute(
                        "INSERT INTO platform_integration.sources "
                        "(id, revision, payload, tenant_id) VALUES (%s,%s,%s,%s)",
                        (
                            source.id,
                            source.revision,
                            Jsonb(source.model_dump(mode="json")),
                            creation_tenant(),
                        ),
                    )
                else:
                    changed = connection.execute(
                        """UPDATE platform_integration.sources SET revision=%s, payload=%s
                        WHERE id=%s AND revision=%s RETURNING id""",
                        (
                            source.revision,
                            Jsonb(source.model_dump(mode="json")),
                            source.id,
                            expected,
                        ),
                    ).fetchone()
                    if changed is None:
                        raise CapabilityConflict("revision_conflict")
                self._append(event)
        except psycopg.errors.UniqueViolation:
            raise CapabilityConflict("revision_conflict") from None
        except psycopg.DatabaseError as error:
            if error.sqlstate == "P1004":
                raise CapabilityConflict("source_history_immutable") from None
            raise
        return source

    def source(self, source_id: UUID) -> DataSource:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload FROM platform_integration.sources WHERE id=%s FOR UPDATE",
                (source_id,),
            ).fetchone()
        if row is None:
            raise CapabilityNotFound("source_not_found")
        return DataSource.model_validate(row[0])

    def sources(self) -> tuple[DataSource, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT payload FROM platform_integration.sources "
                "WHERE (%s::uuid[] IS NULL OR tenant_id = ANY(%s::uuid[])) ORDER BY id",
                (view_ids(), view_ids()),
            ).fetchall()
        return tuple(DataSource.model_validate(row[0]) for row in rows)

    def store_binding(
        self, binding: BindingConfiguration, event: IntegrationEvent
    ) -> BindingConfiguration:
        binding = binding_adapter.validate_python(binding.model_dump(mode="json"))
        try:
            with platform_connection(self._dsn) as connection:
                self.source(binding.source_id)
                previous = connection.execute(
                    """SELECT source_id, environment, revision FROM platform_integration.bindings
                    WHERE id=%s ORDER BY revision DESC LIMIT 1""",
                    (binding.id,),
                ).fetchone()
                if (previous is None and binding.revision != 1) or (
                    previous is not None
                    and (previous[0], previous[1], previous[2] + 1)
                    != (binding.source_id, binding.environment, binding.revision)
                ):
                    raise CapabilityConflict("binding_revision_conflict")
                if (event.source_id, event.binding_id, event.revision) != (
                    binding.source_id,
                    binding.id,
                    binding.revision,
                ):
                    raise CapabilityConflict("event_identity_mismatch")
                connection.execute(
                    "INSERT INTO platform_integration.bindings VALUES (%s,%s,%s,%s,%s)",
                    (
                        binding.id,
                        binding.revision,
                        binding.source_id,
                        binding.environment,
                        Jsonb(binding.model_dump(mode="json")),
                    ),
                )
                self._append(event)
        except psycopg.errors.UniqueViolation:
            raise CapabilityConflict("binding_revision_conflict") from None
        return binding

    def binding(self, binding_id: UUID, revision: int) -> BindingConfiguration:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload FROM platform_integration.bindings WHERE id=%s AND revision=%s",
                (binding_id, revision),
            ).fetchone()
        if row is None:
            raise CapabilityNotFound("binding_not_found")
        return binding_adapter.validate_python(row[0])

    def bindings(self, source_id: UUID) -> tuple[BindingConfiguration, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                """SELECT payload FROM platform_integration.bindings
                WHERE source_id=%s ORDER BY id, revision""",
                (source_id,),
            ).fetchall()
        return tuple(binding_adapter.validate_python(row[0]) for row in rows)

    def _append(self, event: IntegrationEvent) -> None:
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_integration.outbox (id,source_id,payload) VALUES (%s,%s,%s)",
                (event.id, event.source_id, Jsonb(event.model_dump(mode="json"))),
            )

    def events(self, source_id: UUID) -> tuple[IntegrationEvent, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                """SELECT payload FROM platform_integration.outbox
                WHERE source_id=%s ORDER BY sequence""",
                (source_id,),
            ).fetchall()
        return tuple(IntegrationEvent.model_validate(row[0]) for row in rows)
