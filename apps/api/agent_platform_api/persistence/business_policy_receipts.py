"""Trusted actor/parent/key read. A7 application must reauthorize before exposing it."""
from uuid import UUID

import psycopg
from psycopg.rows import dict_row
from pydantic import ValidationError

from agent_platform_api.business.policy_commands import PolicyReceipt, StoredPolicyReceipt
from agent_platform_api.business.policy_repository import PolicyReadUnavailable

from .connection import platform_connection


class PostgresBusinessPolicyReceipts:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def find(self, actor_id: UUID, business_id: UUID, key: UUID) -> StoredPolicyReceipt | None:
        try:
            with platform_connection(self._dsn, row_factory=dict_row) as c, c.transaction():
                row = c.execute("SELECT * FROM platform_business_policy.command_receipts "
                    "WHERE actor_id=%s AND business_id=%s AND idempotency_key=%s",
                    (actor_id, business_id, key)).fetchone()
                if row is None:
                    return None
                receipt = PolicyReceipt.model_validate(
                    {name: row[name] for name in PolicyReceipt.model_fields})
                return StoredPolicyReceipt(receipt=receipt, command_id=row["command_id"],
                    request_digest=row["request_digest"], expected_etag=row["expected_etag"],
                    success_status=row["success_status"])
        except (psycopg.Error, ValidationError, KeyError):
            raise PolicyReadUnavailable("policy_store_unavailable") from None
