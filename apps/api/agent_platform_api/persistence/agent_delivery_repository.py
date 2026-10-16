from uuid import uuid4

from agent_platform_api.agent.delivery_domain import DeliveryIntent, DeliverySource
from agent_platform_api.dsh.profile import DshGatewayProfile, forwarding_payload

from .connection import platform_connection


class PostgresDeliveryRegistration:
    """Opt-in intent registration inside the source transaction; it never sends or grants."""

    def __init__(self, dsn: str, profile: DshGatewayProfile) -> None:
        self._dsn = dsn
        self._payload = forwarding_payload(profile)

    def register(self, source: DeliverySource) -> None:
        with platform_connection(self._dsn) as connection:
            head = connection.execute(
                "SELECT mode FROM platform_conversation.heads WHERE id=%s",
                (source.conversation_id,),
            ).fetchone()
            if head != ("runtime",):
                return
            intent = DeliveryIntent(
                id=uuid4(),
                kind=source.mode,
                invocation_id=source.id,
                conversation_id=source.conversation_id,
                owner_id=source.owner_id,
                execution_id=source.execution_id,
                trace_id=source.trace_id,
                source_hash=source.integrity_hash,
                gateway_payload_sha256=self._payload,
                created_at=source.created_at,
            )
            connection.execute(
                "INSERT INTO platform_agent_delivery.intents "
                "(id,kind,invocation_id,conversation_id,owner_id,execution_id,trace_id,"
                "source_hash,gateway_payload_sha256,created_at) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    intent.id,
                    intent.kind,
                    intent.invocation_id,
                    intent.conversation_id,
                    intent.owner_id,
                    intent.execution_id,
                    intent.trace_id,
                    intent.source_hash,
                    intent.gateway_payload_sha256,
                    intent.created_at,
                ),
            )
            connection.execute(
                "INSERT INTO platform_agent_delivery.outbox "
                "(id,intent_id,object_id,event_kind,actor_id,trace_id,created_at) "
                "VALUES (%s,%s,%s,'registered',%s,%s,%s)",
                (
                    uuid4(),
                    intent.id,
                    intent.id,
                    intent.owner_id,
                    intent.trace_id,
                    intent.created_at,
                ),
            )
