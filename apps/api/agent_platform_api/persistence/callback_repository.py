from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from psycopg.types.json import Jsonb

from agent_platform_api.capability.callback_types import CallbackReceipt
from agent_platform_api.capability.errors import CapabilityNotFound

from .connection import platform_connection


class PostgresCallbackRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self._dsn):
            yield

    def find(self, source_id: UUID, event_id: UUID) -> CallbackReceipt | None:
        with platform_connection(self._dsn) as connection:
            # Serialize event identity even when the first receipt does not yet exist.
            connection.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                (str(source_id) + ":" + str(event_id),),
            )
            row = connection.execute(
                """SELECT payload FROM platform_capability_callback.receipts
                WHERE source_id=%s AND event_id=%s""",
                (source_id, event_id),
            ).fetchone()
        return CallbackReceipt.model_validate(row[0]) if row else None

    def get(self, receipt_id: UUID) -> CallbackReceipt:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload FROM platform_capability_callback.receipts WHERE id=%s",
                (receipt_id,),
            ).fetchone()
        if row is None:
            raise CapabilityNotFound("callback_receipt_not_found")
        return CallbackReceipt.model_validate(row[0])

    def save(self, receipt: CallbackReceipt) -> CallbackReceipt:
        receipt = CallbackReceipt.model_validate(receipt.model_dump(mode="json"))
        payload = Jsonb(receipt.model_dump(mode="json"))
        with platform_connection(self._dsn) as connection:
            connection.execute(
                """INSERT INTO platform_capability_callback.receipts
                (id,invocation_id,known_invocation_id,source_id,event_id,payload)
                VALUES (%s,%s,%s,%s,%s,%s)""",
                (
                    receipt.id,
                    receipt.invocation_id,
                    receipt.known_invocation_id,
                    receipt.source_id,
                    receipt.event_id,
                    payload,
                ),
            )
            connection.execute(
                """INSERT INTO platform_capability_callback.outbox
                (receipt_id,payload) VALUES (%s,%s)""",
                (receipt.id, payload),
            )
        return receipt

    def receipts(self, invocation_id: UUID) -> tuple[CallbackReceipt, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                """SELECT payload FROM platform_capability_callback.receipts
                WHERE invocation_id=%s ORDER BY sequence""",
                (invocation_id,),
            ).fetchall()
        return tuple(CallbackReceipt.model_validate(row[0]) for row in rows)

    def events(self, receipt_id: UUID) -> tuple[CallbackReceipt, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                """SELECT payload FROM platform_capability_callback.outbox
                WHERE receipt_id=%s ORDER BY sequence""",
                (receipt_id,),
            ).fetchall()
        return tuple(CallbackReceipt.model_validate(row[0]) for row in rows)
