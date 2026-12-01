from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb

from agent_platform_api.authorization.tenancy import view_ids
from agent_platform_api.capability.domain import Capability, CapabilityEvent
from agent_platform_api.capability.errors import CapabilityConflict, CapabilityNotFound

from .connection import platform_connection


class PostgresCapabilityRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def save(
        self, capability: Capability, event: CapabilityEvent, expected_revision: int | None
    ) -> Capability:
        capability = Capability.model_validate(capability.model_dump(mode="json"))
        if (event.capability_id, event.version) != (capability.id, capability.version):
            raise CapabilityConflict("event_identity_mismatch")
        try:
            with platform_connection(self._dsn) as connection:
                data = Jsonb(capability.model_dump(mode="json"))
                if expected_revision is None:
                    if capability.revision != 1:
                        raise CapabilityConflict("revision_conflict")
                    connection.execute(
                        """INSERT INTO platform_capability.catalog
                           (id, version, revision, state, published_at, payload)
                           VALUES (%s, %s, %s, %s, %s, %s)""",
                        (
                            capability.id,
                            capability.version,
                            capability.revision,
                            capability.state.value,
                            capability.published_at,
                            data,
                        ),
                    )
                else:
                    changed = connection.execute(
                        """UPDATE platform_capability.catalog
                           SET revision=%s, state=%s, published_at=%s, payload=%s
                           WHERE id=%s AND version=%s AND revision=%s RETURNING id""",
                        (
                            capability.revision,
                            capability.state.value,
                            capability.published_at,
                            data,
                            capability.id,
                            capability.version,
                            expected_revision,
                        ),
                    ).fetchone()
                    if changed is None:
                        raise CapabilityConflict("revision_conflict")
                connection.execute(
                    """INSERT INTO platform_capability.outbox (id, capability_id, version, payload)
                       VALUES (%s, %s, %s, %s)""",
                    (
                        event.id,
                        event.capability_id,
                        event.version,
                        Jsonb(event.model_dump(mode="json")),
                    ),
                )
        except psycopg.errors.UniqueViolation:
            raise CapabilityConflict("revision_conflict") from None
        except psycopg.DatabaseError as error:
            if error.sqlstate == "P1004":
                raise CapabilityConflict("published_history_immutable") from None
            raise
        return capability

    def get(self, capability_id: UUID, version: int = 1) -> Capability:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload FROM platform_capability.catalog WHERE id=%s AND version=%s",
                (capability_id, version),
            ).fetchone()
        if row is None:
            raise CapabilityNotFound("capability_not_found")
        return Capability.model_validate(row[0])

    def list(self) -> tuple[Capability, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT payload FROM platform_capability.catalog "
                "WHERE (%s::uuid[] IS NULL OR tenant_id = ANY(%s::uuid[])) ORDER BY id, version",
                (view_ids(), view_ids()),
            ).fetchall()
        return tuple(Capability.model_validate(row[0]) for row in rows)

    def events(self, capability_id: UUID) -> tuple[CapabilityEvent, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                """SELECT payload FROM platform_capability.outbox WHERE capability_id=%s
                   ORDER BY sequence""",
                (capability_id,),
            ).fetchall()
        return tuple(CapabilityEvent.model_validate(row[0]) for row in rows)
