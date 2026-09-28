from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.runtime_action_test_domain import (
    AgentRuntimeActionConfirmation,
    AgentRuntimeActionDelivery,
    AgentRuntimeActionSelection,
    AgentRuntimeActionTestEvent,
    AgentRuntimeActionTestOperation,
)
from agent_platform_api.business.domain import Definition
from agent_platform_api.business.version import snapshot_hash

from .connection import platform_connection


class PostgresAgentRuntimeActionTestRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self._dsn):
            yield

    @staticmethod
    def _verify[T: Definition](value: T, digest: str) -> T:
        payload = value.model_dump(mode="json")
        if payload.get("integrity_hash") != digest or snapshot_hash(payload) != digest:
            raise AgentError("agent_action_test_integrity_conflict")
        if isinstance(value, AgentRuntimeActionDelivery) and (
            snapshot_hash(value.receipt.model_dump(mode="json")) != value.receipt_hash
        ):
            raise AgentError("agent_action_test_integrity_conflict")
        return value

    def selection(self, claim_id: UUID) -> AgentRuntimeActionSelection | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload,integrity_hash FROM platform_agent.runtime_action_test_selections "
                "WHERE claim_id=%s",
                (claim_id,),
            ).fetchone()
        return (
            self._verify(AgentRuntimeActionSelection.model_validate(row[0]), row[1])
            if row
            else None
        )

    def add_selection(self, selection: AgentRuntimeActionSelection) -> None:
        selection = self._verify(
            AgentRuntimeActionSelection.model_validate(selection.model_dump(mode="json")),
            selection.integrity_hash,
        )
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_agent.runtime_action_test_selections "
                "(claim_id,claim_hash,attempt_id,offer_id,offer_hash,actor_id,trace_id,created_at,"
                "integrity_hash,payload) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    selection.claim_id,
                    selection.claim_hash,
                    selection.attempt_id,
                    selection.offer_id,
                    selection.offer_hash,
                    selection.actor_id,
                    selection.trace_id,
                    selection.created_at,
                    selection.integrity_hash,
                    Jsonb(selection.model_dump(mode="json")),
                ),
            )
            self._event(
                selection.claim_id,
                "runtime.action_test_offered",
                selection.actor_id,
                selection.trace_id,
                selection.created_at,
            )

    def confirmation(self, claim_id: UUID) -> AgentRuntimeActionConfirmation | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload,integrity_hash "
                "FROM platform_agent.runtime_action_test_confirmations "
                "WHERE claim_id=%s",
                (claim_id,),
            ).fetchone()
        return (
            self._verify(AgentRuntimeActionConfirmation.model_validate(row[0]), row[1])
            if row
            else None
        )

    def add_confirmation(self, confirmation: AgentRuntimeActionConfirmation) -> None:
        confirmation = self._verify(
            AgentRuntimeActionConfirmation.model_validate(confirmation.model_dump(mode="json")),
            confirmation.integrity_hash,
        )
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_agent.runtime_action_test_confirmations "
                "(claim_id,selection_hash,invocation_id,invocation_hash,actor_id,trace_id,created_at,"
                "integrity_hash,payload) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    confirmation.claim_id,
                    confirmation.selection_hash,
                    confirmation.invocation_id,
                    confirmation.invocation_hash,
                    confirmation.actor_id,
                    confirmation.trace_id,
                    confirmation.created_at,
                    confirmation.integrity_hash,
                    Jsonb(confirmation.model_dump(mode="json")),
                ),
            )
            self._event(
                confirmation.claim_id,
                "runtime.action_test_confirmed",
                confirmation.actor_id,
                confirmation.trace_id,
                confirmation.created_at,
            )

    def delivery(self, claim_id: UUID) -> AgentRuntimeActionDelivery | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload,integrity_hash FROM platform_agent.runtime_action_test_deliveries "
                "WHERE claim_id=%s",
                (claim_id,),
            ).fetchone()
        return (
            self._verify(AgentRuntimeActionDelivery.model_validate(row[0]), row[1]) if row else None
        )

    def add_delivery(self, delivery: AgentRuntimeActionDelivery) -> None:
        delivery = self._verify(
            AgentRuntimeActionDelivery.model_validate(delivery.model_dump(mode="json")),
            delivery.integrity_hash,
        )
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_agent.runtime_action_test_deliveries "
                "(claim_id,attempt_id,confirmation_hash,invocation_id,invocation_hash,"
                "execution_link_id,execution_link_hash,command_id,actor_id,trace_id,created_at,"
                "integrity_hash,payload) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    delivery.claim_id,
                    delivery.attempt_id,
                    delivery.confirmation_hash,
                    delivery.invocation_id,
                    delivery.invocation_hash,
                    delivery.execution_link_id,
                    delivery.execution_link_hash,
                    delivery.receipt.result.command_ref,
                    delivery.actor_id,
                    delivery.trace_id,
                    delivery.created_at,
                    delivery.integrity_hash,
                    Jsonb(delivery.model_dump(mode="json")),
                ),
            )
            self._event(
                delivery.claim_id,
                "runtime.action_test_delivered",
                delivery.actor_id,
                delivery.trace_id,
                delivery.created_at,
            )

    def _event(
        self,
        claim_id: UUID,
        operation: AgentRuntimeActionTestOperation,
        actor_id: UUID,
        trace_id: UUID,
        occurred_at: datetime,
    ) -> None:
        event = AgentRuntimeActionTestEvent(
            id=uuid4(),
            claim_id=claim_id,
            operation=operation,
            actor_id=actor_id,
            trace_id=trace_id,
            occurred_at=occurred_at,
        )
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_agent.runtime_action_test_outbox "
                "(id,claim_id,operation,actor_id,trace_id,payload) VALUES (%s,%s,%s,%s,%s,%s)",
                (
                    event.id,
                    claim_id,
                    operation,
                    actor_id,
                    trace_id,
                    Jsonb(event.model_dump(mode="json")),
                ),
            )

    def events(self, claim_id: UUID) -> tuple[AgentRuntimeActionTestEvent, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT payload FROM platform_agent.runtime_action_test_outbox "
                "WHERE claim_id=%s ORDER BY sequence",
                (claim_id,),
            ).fetchall()
        return tuple(AgentRuntimeActionTestEvent.model_validate(row[0]) for row in rows)
