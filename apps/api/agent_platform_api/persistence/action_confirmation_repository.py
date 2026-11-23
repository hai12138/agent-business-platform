from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb

from agent_platform_api.agent.action_confirmation_domain import (
    ActionConfirmationEvent,
    ActionOffer,
    ConfirmedActionInvocation,
    EnterpriseActionPreparation,
    TaskActionPreparation,
)
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.invocation_domain import SessionToolCall
from agent_platform_api.business.version import snapshot_hash

from .connection import platform_connection

_NEWEST_DEPLOYMENT = (
    "(SELECT id FROM platform_runtime.deployments WHERE business_id=%s AND version_id=%s "
    "AND environment='TEST' AND definition_id IS NOT NULL ORDER BY created_at DESC,id DESC LIMIT 1)"
)


class PostgresActionConfirmationRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self._dsn):
            yield

    @staticmethod
    def _offer(payload: dict[str, object], digest: str) -> ActionOffer:
        offer = ActionOffer.model_validate(payload)
        request_hash = snapshot_hash(
            {
                "turn_id": str(offer.turn_id),
                "response_hash": offer.response_hash,
                "request": offer.request.model_dump(mode="json"),
            }
            if offer.tool_call_id is None
            else {
                "turn_id": str(offer.turn_id),
                "tool_call_id": str(offer.tool_call_id),
                "request": offer.request.model_dump(mode="json"),
            }
        )
        if (
            offer.integrity_hash != digest
            or snapshot_hash(offer.model_dump(mode="json")) != digest
            or offer.request_hash != request_hash
            or offer.request.publication_id != offer.capability.publication_id
            or offer.request.expected_conversation_revision != offer.conversation_revision
        ):
            raise AgentError("action_offer_integrity_conflict")
        return offer

    @staticmethod
    def _invocation(payload: dict[str, object], digest: str) -> ConfirmedActionInvocation:
        invocation = ConfirmedActionInvocation.model_validate(payload)
        request_hash = snapshot_hash(
            {
                "offer_id": str(invocation.offer_id),
                "request": invocation.request.model_dump(mode="json"),
            }
        )
        if (
            invocation.integrity_hash != digest
            or snapshot_hash(invocation.model_dump(mode="json")) != digest
            or invocation.request_hash != request_hash
            or invocation.request.offer_hash != invocation.offer_hash
        ):
            raise AgentError("action_confirmation_integrity_conflict")
        return invocation

    def offer(self, identifier: UUID) -> ActionOffer:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload,integrity_hash FROM platform_agent.action_offers WHERE id=%s",
                (identifier,),
            ).fetchone()
        if row is None:
            raise AgentError("action_offer_not_found")
        return self._offer(row[0], row[1])

    def existing_offer(self, conversation_id: UUID, key: str) -> ActionOffer | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload,integrity_hash FROM platform_agent.action_offers "
                "WHERE conversation_id=%s AND key=%s",
                (conversation_id, key),
            ).fetchone()
        return self._offer(row[0], row[1]) if row else None

    def add_offer(self, offer: ActionOffer) -> None:
        offer = self._offer(offer.model_dump(mode="json"), offer.integrity_hash)
        session = offer.tool_call_id is not None
        enterprise = isinstance(offer.request, EnterpriseActionPreparation)
        with platform_connection(self._dsn) as connection:
            if self.existing_offer(offer.conversation_id, offer.request.idempotency_key):
                raise AgentError("action_offer_idempotency_conflict")
            if isinstance(offer.request, TaskActionPreparation):
                row = connection.execute(
                    "INSERT INTO platform_agent.action_offers "
                    "(id,conversation_id,conversation_revision,turn_id,response_id,response_hash,"
                    + ("source_kind,tool_call_id," if session else "")
                    + "owner_id,agent_version_id,agent_hash,publication_id,deployment_id,"
                    "task_id,key,"
                    "integrity_hash,payload) "
                    "SELECT %s,%s,%s,%s,%s,%s,"
                    + ("%s,%s," if session else "")
                    + "%s,%s,%s,%s,instance.deployment_id,task.id,%s,%s,%s "
                    "FROM platform_runtime.human_tasks task "
                    "JOIN platform_runtime.instances instance ON instance.id=task.instance_id "
                    "WHERE task.id=%s RETURNING id",
                    (
                        offer.id,
                        offer.conversation_id,
                        offer.conversation_revision,
                        offer.turn_id,
                        offer.response_id,
                        offer.response_hash,
                        *(("agent_session", offer.tool_call_id) if session else ()),
                        offer.owner_id,
                        offer.agent_version_id,
                        offer.agent_hash,
                        offer.capability.publication_id,
                        offer.request.idempotency_key,
                        offer.integrity_hash,
                        Jsonb(offer.model_dump(mode="json")),
                        offer.request.target.task_id,
                    ),
                ).fetchone()
                if row is None:
                    raise AgentError("action_offer_target_not_found")
                self._event(offer, "conversation_action.offered", trace_id=offer.trace_id)
                return
            connection.execute(
                "INSERT INTO platform_agent.action_offers "
                "(id,conversation_id,conversation_revision,turn_id,response_id,response_hash,"
                + ("source_kind,tool_call_id," if session else "")
                + "owner_id,agent_version_id,agent_hash,publication_id,deployment_id,key,"
                "integrity_hash,payload) VALUES (%s,%s,%s,%s,%s,%s,"
                + ("%s,%s," if session else "")
                + "%s,%s,%s,%s,"
                + (_NEWEST_DEPLOYMENT if enterprise else "%s")
                + ",%s,%s,%s)",
                (
                    offer.id,
                    offer.conversation_id,
                    offer.conversation_revision,
                    offer.turn_id,
                    offer.response_id,
                    offer.response_hash,
                    *(("agent_session", offer.tool_call_id) if session else ()),
                    offer.owner_id,
                    offer.agent_version_id,
                    offer.agent_hash,
                    offer.capability.publication_id,
                    *(
                        (offer.capability.business_id, offer.capability.business_version_id)
                        if isinstance(offer.request, EnterpriseActionPreparation)
                        else (offer.request.target.deployment_id,)
                    ),
                    offer.request.idempotency_key,
                    offer.integrity_hash,
                    Jsonb(offer.model_dump(mode="json")),
                ),
            )
            self._event(offer, "conversation_action.offered", trace_id=offer.trace_id)

    def session_tool_call(self, identifier: UUID) -> SessionToolCall | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload,integrity_hash FROM platform_conversation.session_tool_calls "
                "WHERE id=%s",
                (identifier,),
            ).fetchone()
        if row is None:
            return None
        call = SessionToolCall.model_validate(row[0])
        if call.integrity_hash != row[1] or call.id != identifier:
            raise AgentError("session_tool_call_integrity_conflict")
        return call

    def get(self, identifier: UUID) -> ConfirmedActionInvocation:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload,integrity_hash FROM platform_agent.action_confirmations "
                "WHERE id=%s",
                (identifier,),
            ).fetchone()
        if row is None:
            raise AgentError("action_confirmation_not_found")
        return self._invocation(row[0], row[1])

    def confirmation(self, offer_id: UUID) -> ConfirmedActionInvocation | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload,integrity_hash FROM platform_agent.action_confirmations "
                "WHERE offer_id=%s",
                (offer_id,),
            ).fetchone()
        return self._invocation(row[0], row[1]) if row else None

    def existing(self, conversation_id: UUID, key: str) -> ConfirmedActionInvocation | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload,integrity_hash FROM platform_agent.action_confirmations "
                "WHERE conversation_id=%s AND key=%s",
                (conversation_id, key),
            ).fetchone()
        return self._invocation(row[0], row[1]) if row else None

    def add_confirmation(self, invocation: ConfirmedActionInvocation) -> None:
        invocation = self._invocation(invocation.model_dump(mode="json"), invocation.integrity_hash)
        with platform_connection(self._dsn) as connection:
            if self.existing(invocation.conversation_id, invocation.request.idempotency_key):
                raise AgentError("action_confirmation_idempotency_conflict")
            offer = self.offer(invocation.offer_id)
            connection.execute(
                "INSERT INTO platform_agent.action_confirmations "
                "(id,offer_id,offer_hash,conversation_id,turn_id,owner_id,key,execution_id,"
                "integrity_hash,payload) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    invocation.id,
                    invocation.offer_id,
                    invocation.offer_hash,
                    invocation.conversation_id,
                    invocation.turn_id,
                    invocation.owner_id,
                    invocation.request.idempotency_key,
                    invocation.execution_id,
                    invocation.integrity_hash,
                    Jsonb(invocation.model_dump(mode="json")),
                ),
            )
            self._event(
                offer, "conversation_action.confirmed", invocation.id, trace_id=invocation.trace_id
            )

    def events(self, offer_id: UUID) -> tuple[ActionConfirmationEvent, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT payload FROM platform_agent.action_confirmation_outbox "
                "WHERE offer_id=%s ORDER BY sequence",
                (offer_id,),
            ).fetchall()
        return tuple(ActionConfirmationEvent.model_validate(row[0]) for row in rows)

    def _event(
        self,
        offer: ActionOffer,
        operation: Literal["conversation_action.offered", "conversation_action.confirmed"],
        invocation_id: UUID | None = None,
        *,
        trace_id: UUID,
    ) -> None:
        event = ActionConfirmationEvent(
            id=uuid4(),
            offer_id=offer.id,
            invocation_id=invocation_id,
            operation=operation,
            actor_id=offer.owner_id,
            trace_id=trace_id,
            occurred_at=datetime.now(UTC),
        )
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_agent.action_confirmation_outbox "
                "(id,offer_id,invocation_id,operation,actor_id,payload) VALUES (%s,%s,%s,%s,%s,%s)",
                (
                    event.id,
                    offer.id,
                    invocation_id,
                    operation,
                    event.actor_id,
                    Jsonb(event.model_dump(mode="json")),
                ),
            )
