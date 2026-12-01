from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from uuid import UUID, uuid4

import psycopg
from psycopg.types.json import Jsonb

from agent_platform_api.authorization.tenancy import view_ids
from agent_platform_api.capability.egress import EgressPolicy
from agent_platform_api.capability.errors import CapabilityConflict

from .connection import platform_connection


class PostgresEgressRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self._dsn):
            yield

    def policies(self) -> tuple[EgressPolicy, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT payload FROM platform_egress.policies ORDER BY id"
            ).fetchall()
        return tuple(EgressPolicy.model_validate(row[0]) for row in rows)

    def visible_policies(self) -> tuple[EgressPolicy, ...]:
        """List view: the current tenant view plus platform-scoped rules (never used to decide)."""
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT payload FROM platform_egress.policies "
                "WHERE (%s::uuid[] IS NULL OR tenant_id = ANY(%s::uuid[]) "
                "OR payload->>'scope' = 'platform') ORDER BY id",
                (view_ids(), view_ids()),
            ).fetchall()
        return tuple(EgressPolicy.model_validate(row[0]) for row in rows)

    def save(
        self,
        policy: EgressPolicy,
        *,
        expected: int | None,
        actor_id: UUID,
        trace_id: UUID,
    ) -> EgressPolicy:
        policy = EgressPolicy.model_validate(policy.model_dump(mode="json"))
        if policy.revision != (1 if expected is None else expected + 1):
            raise CapabilityConflict("policy_revision_conflict")
        try:
            with platform_connection(self._dsn) as connection:
                if expected is None:
                    connection.execute(
                        """INSERT INTO platform_egress.policies (id,revision,payload)
                        VALUES (%s,%s,%s)""",
                        (policy.id, policy.revision, Jsonb(policy.model_dump(mode="json"))),
                    )
                else:
                    row = connection.execute(
                        """UPDATE platform_egress.policies SET revision=%s,payload=%s
                        WHERE id=%s AND revision=%s RETURNING id""",
                        (
                            policy.revision,
                            Jsonb(policy.model_dump(mode="json")),
                            policy.id,
                            expected,
                        ),
                    ).fetchone()
                    if row is None:
                        raise CapabilityConflict("policy_revision_conflict")
                event = {
                    "id": str(uuid4()),
                    "policy_id": str(policy.id),
                    "revision": policy.revision,
                    "operation": "egress.policy_changed",
                    "actor_id": str(actor_id),
                    "trace_id": str(trace_id),
                    "occurred_at": datetime.now(UTC).isoformat(),
                    "policy": policy.model_dump(mode="json"),
                }
                connection.execute(
                    "INSERT INTO platform_egress.outbox (id,policy_id,payload) VALUES (%s,%s,%s)",
                    (event["id"], policy.id, Jsonb(event)),
                )
        except psycopg.errors.UniqueViolation:
            raise CapabilityConflict("policy_revision_conflict") from None
        except psycopg.DatabaseError as error:
            if error.sqlstate == "P1004":
                raise CapabilityConflict("policy_boundary_immutable") from None
            raise
        return policy

    def events(self) -> tuple[dict[str, object], ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT payload FROM platform_egress.outbox ORDER BY sequence"
            ).fetchall()
        return tuple(row[0] for row in rows)
