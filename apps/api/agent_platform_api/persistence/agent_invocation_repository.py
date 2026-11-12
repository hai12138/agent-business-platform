from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb

from agent_platform_api.agent.delivery_domain import DeliveryRegistration
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.invocation_domain import (
    AgentInvocation,
    AgentInvocationReceipt,
    SessionToolCall,
    TargetedQueryInvocationRequest,
)
from agent_platform_api.business.version import snapshot_hash

from .connection import platform_connection


class PostgresAgentInvocationRepository:
    def __init__(self, dsn: str, delivery: DeliveryRegistration | None = None) -> None:
        self._dsn = dsn
        self._delivery = delivery

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self._dsn):
            yield

    @staticmethod
    def _invocation(
        payload: dict[str, object], integrity_hash: str, request_hash: str
    ) -> AgentInvocation:
        invocation = AgentInvocation.model_validate(payload)
        expected = snapshot_hash(
            {
                "turn_id": str(invocation.turn_id),
                "response_hash": invocation.response_hash,
                "request": invocation.request.model_dump(mode="json"),
            }
            if invocation.tool_call_id is None
            else {
                "turn_id": str(invocation.turn_id),
                "tool_call_id": str(invocation.tool_call_id),
                "request": invocation.request.model_dump(mode="json"),
            }
        )
        if (
            invocation.integrity_hash != integrity_hash
            or snapshot_hash(invocation.model_dump(mode="json")) != integrity_hash
            or invocation.request_hash != request_hash
            or expected != request_hash
            or invocation.request.publication_id != invocation.capability.publication_id
        ):
            raise AgentError("agent_invocation_integrity_conflict")
        return invocation

    def get(self, identifier: UUID) -> AgentInvocation:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload,integrity_hash,request_hash FROM platform_agent.invocations "
                "WHERE id=%s",
                (identifier,),
            ).fetchone()
        if row is None:
            raise AgentError("agent_invocation_not_found")
        return self._invocation(row[0], row[1], row[2])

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

    def existing(self, conversation_id: UUID, key: str) -> AgentInvocation | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload,integrity_hash,request_hash FROM platform_agent.invocations "
                "WHERE conversation_id=%s AND key=%s",
                (conversation_id, key),
            ).fetchone()
        return self._invocation(row[0], row[1], row[2]) if row else None

    def save(self, invocation: AgentInvocation) -> None:
        invocation = self._invocation(
            invocation.model_dump(mode="json"), invocation.integrity_hash, invocation.request_hash
        )
        reference = invocation.capability
        with platform_connection(self._dsn) as connection:
            if isinstance(invocation.request, TargetedQueryInvocationRequest):
                installed = connection.execute(
                    "SELECT to_regprocedure(%s) IS NOT NULL",
                    ("platform_agent.invocation_target_guard()",),
                ).fetchone()
                if not installed or not installed[0]:
                    raise AgentError("targeted_invocation_migration_required")
            if self.existing(invocation.conversation_id, invocation.request.idempotency_key):
                raise AgentError("agent_invocation_idempotency_conflict")
            if connection.execute(
                "SELECT id FROM platform_agent.invocations WHERE id=%s OR execution_id=%s",
                (invocation.id, invocation.execution_id),
            ).fetchone():
                raise AgentError("agent_invocation_idempotency_conflict")
            session = invocation.tool_call_id is not None
            connection.execute(
                "INSERT INTO platform_agent.invocations "
                "(id,conversation_id,turn_id,response_id,response_hash,"
                + ("source_kind,tool_call_id," if session else "")
                + "owner_id,agent_version_id,"
                "agent_hash,publication_id,candidate_id,digest,business_id,business_version_id,"
                "business_hash,capability_id,capability_version,mode,key,request_hash,execution_id,"
                "request_id,trace_id,created_at,integrity_hash,payload) "
                "VALUES (%s,%s,%s,%s,%s,"
                + ("%s,%s," if session else "")
                + "%s,%s,%s,%s,%s,%s,%s,%s,"
                "%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    invocation.id,
                    invocation.conversation_id,
                    invocation.turn_id,
                    invocation.response_id,
                    invocation.response_hash,
                    *(("agent_session", invocation.tool_call_id) if session else ()),
                    invocation.owner_id,
                    invocation.agent_version_id,
                    invocation.agent_hash,
                    reference.publication_id,
                    reference.candidate_id,
                    reference.digest,
                    reference.business_id,
                    reference.business_version_id,
                    reference.business_hash,
                    reference.capability_id,
                    reference.capability_version,
                    invocation.mode,
                    invocation.request.idempotency_key,
                    invocation.request_hash,
                    invocation.execution_id,
                    invocation.request_id,
                    invocation.trace_id,
                    invocation.created_at,
                    invocation.integrity_hash,
                    Jsonb(invocation.model_dump(mode="json")),
                ),
            )
            self._event(invocation, "agent_invocation.prepared")
            if self._delivery is not None:
                self._delivery.register(invocation)

    @staticmethod
    def _correlate(receipt: AgentInvocationReceipt, invocation: AgentInvocation) -> None:
        if (receipt.invocation_ref, receipt.execution_id, receipt.trace_id, receipt.mode) != (
            invocation.id,
            invocation.execution_id,
            invocation.trace_id,
            invocation.mode,
        ):
            raise AgentError("agent_invocation_receipt_conflict")

    def receipt(self, identifier: UUID) -> AgentInvocationReceipt | None:
        with platform_connection(self._dsn) as connection:
            invocation = self.get(identifier)
            row = connection.execute(
                "SELECT payload,integrity_hash FROM platform_agent.query_receipts "
                "WHERE invocation_id=%s",
                (identifier,),
            ).fetchone()
            if row is None:
                return None
            receipt = AgentInvocationReceipt.model_validate(row[0])
            if snapshot_hash(receipt.model_dump(mode="json")) != row[1]:
                raise AgentError("agent_invocation_integrity_conflict")
            self._correlate(receipt, invocation)
            return receipt

    def save_receipt(self, receipt: AgentInvocationReceipt) -> None:
        receipt = AgentInvocationReceipt.model_validate(receipt.model_dump(mode="json"))
        with platform_connection(self._dsn) as connection:
            invocation = self.get(receipt.invocation_ref)
            self._correlate(receipt, invocation)
            previous = self.receipt(invocation.id)
            if previous is not None:
                if previous != receipt:
                    raise AgentError("agent_invocation_receipt_conflict")
                return
            connection.execute(
                "INSERT INTO platform_agent.query_receipts "
                "(invocation_id,result_ref,execution_id,trace_id,integrity_hash,payload) "
                "VALUES (%s,%s,%s,%s,%s,%s)",
                (
                    invocation.id,
                    receipt.result_ref,
                    receipt.execution_id,
                    receipt.trace_id,
                    snapshot_hash(receipt.model_dump(mode="json")),
                    Jsonb(receipt.model_dump(mode="json")),
                ),
            )
            self._event(invocation, "agent_invocation.receipted", receipt.result_ref)

    def _event(
        self,
        invocation: AgentInvocation,
        operation: Literal["agent_invocation.prepared", "agent_invocation.receipted"],
        result_ref: UUID | None = None,
    ) -> None:
        identifier = uuid4()
        payload = {
            "id": str(identifier),
            "invocation_id": str(invocation.id),
            "operation": operation,
            "actor_id": str(invocation.owner_id),
            "trace_id": str(invocation.trace_id),
            "result_ref": str(result_ref) if result_ref else None,
            "occurred_at": datetime.now(UTC).isoformat(),
        }
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_agent.invocation_outbox "
                "(id,invocation_id,operation,actor_id,result_ref,payload) "
                "VALUES (%s,%s,%s,%s,%s,%s)",
                (
                    identifier,
                    invocation.id,
                    operation,
                    invocation.owner_id,
                    result_ref,
                    Jsonb(payload),
                ),
            )
