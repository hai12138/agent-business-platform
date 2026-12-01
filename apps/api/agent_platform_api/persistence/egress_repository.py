from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import psycopg
from psycopg.types.json import Jsonb

from agent_platform_api.authorization.tenancy import creation_tenant, view_ids
from agent_platform_api.capability.egress import EgressPolicy
from agent_platform_api.capability.errors import CapabilityConflict
from agent_platform_api.tenancy_references import require_same_tenant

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

    @staticmethod
    def _require_destinations(
        connection: psycopg.Connection[Any], tenant: UUID, policy: EgressPolicy
    ) -> None:
        """Destinations are data sources and must belong to the policy's tenant."""
        if not policy.destinations:
            return
        # The egress schema does not require the data-source registry; without it nothing can
        # be a data-source destination.
        registry = connection.execute("SELECT to_regclass('platform_integration.sources')")
        if registry.fetchone() == (None,):
            return
        rows = connection.execute(
            "SELECT id, tenant_id FROM platform_integration.sources WHERE id = ANY(%s)",
            (list(policy.destinations),),
        ).fetchall()
        require_same_tenant(tenant, {row[0]: row[1] for row in rows})

    @staticmethod
    def _creation_tenant(connection: psycopg.Connection[Any], policy: EgressPolicy) -> UUID:
        """Business- and deployment-scoped rules belong to the business's tenant; platform-scope
        rules to the creating tenant."""
        if policy.business_id is not None:
            row = connection.execute(
                "SELECT tenant_id FROM platform_business.businesses WHERE id = %s",
                (policy.business_id,),
            ).fetchone()
            if row is None:
                raise CapabilityConflict("egress_business_not_found")
            tenant: UUID = row[0]
            return tenant
        return creation_tenant()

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
                    tenant = self._creation_tenant(connection, policy)
                    self._require_destinations(connection, tenant, policy)
                    connection.execute(
                        """INSERT INTO platform_egress.policies (id,revision,payload,tenant_id)
                        VALUES (%s,%s,%s,%s)""",
                        (
                            policy.id,
                            policy.revision,
                            Jsonb(policy.model_dump(mode="json")),
                            tenant,
                        ),
                    )
                else:
                    owner = connection.execute(
                        "SELECT tenant_id FROM platform_egress.policies WHERE id=%s", (policy.id,)
                    ).fetchone()
                    if owner is not None:
                        self._require_destinations(connection, owner[0], policy)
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
