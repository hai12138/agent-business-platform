# ruff: noqa: E501
"""Ledger of 问数 queries (structure only)."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

import psycopg
from psycopg.types.json import Jsonb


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
        execution_path: str | None = None,
        fetched_rows: dict[str, int] | None = None,
        source_ms: int | None = None,
        explore_kind: str | None = None,
        detail_rows: int | None = None,
        process_sources: list[dict[str, Any]] | None = None,
    ) -> UUID:
        entry = uuid4()
        with psycopg.connect(self._dsn) as c:
            kind = "explore" if explore_kind else "query"
            if kind == "query" and conversation_id is not None:
                marked = c.execute(
                    "SELECT to_regclass('platform_agent.routing_evaluation_conversations') IS NOT NULL"
                ).fetchone()
                if (
                    marked
                    and marked[0]
                    and c.execute(
                        "SELECT 1 FROM platform_agent.routing_evaluation_conversations"
                        " WHERE conversation_id = %s",
                        (conversation_id,),
                    ).fetchone()
                ):
                    kind = "routing_evaluation"
            c.execute(
                "INSERT INTO platform_dataqa.query_ledger (id, business_id, version_id, preview,"
                " caller_id, metrics, group_by, filter_fields, row_count, duration_ms, data_as_of,"
                " row_rules_applied, error_code, conversation_id, execution_path, fetched_rows, source_ms,"
                " query_kind, explore_kind, detail_rows, process_sources)"
                " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (entry, business_id, version_id, preview, caller, metrics, group_by, filter_fields,
                 row_count, duration_ms, data_as_of, row_rules_applied, error_code,
                 conversation_id, execution_path, Jsonb(fetched_rows) if fetched_rows is not None else None, source_ms,
                 kind, explore_kind, detail_rows,
                 Jsonb(process_sources) if process_sources else None),
            )  # fmt: skip
        return entry
