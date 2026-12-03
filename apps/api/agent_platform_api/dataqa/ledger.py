"""Ledger of 问数 queries (structure only)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

import psycopg


class QueryLedger:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def record(
        self,
        *,
        business_id: UUID,
        version_id: UUID | None,
        preview: bool,
        caller: UUID,
        metrics: list[str],
        group_by: list[str],
        filter_fields: list[str],
        row_count: int = 0,
        duration_ms: int = 0,
        data_as_of: datetime | None = None,
        row_rules_applied: bool = False,
        error_code: str | None = None,
        conversation_id: UUID | None = None,
    ) -> UUID:
        entry = uuid4()
        with psycopg.connect(self._dsn) as c:
            c.execute(
                "INSERT INTO platform_dataqa.query_ledger (id, business_id, version_id, preview,"
                " caller_id, metrics, group_by, filter_fields, row_count, duration_ms, data_as_of,"
                " row_rules_applied, error_code, conversation_id)"
                " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (entry, business_id, version_id, preview, caller, metrics, group_by, filter_fields,
                 row_count, duration_ms, data_as_of, row_rules_applied, error_code,
                 conversation_id),
            )  # fmt: skip
        return entry
