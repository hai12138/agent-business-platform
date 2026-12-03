"""Publication of frozen 问数 model versions — no workflow compile and no TEST deployment."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

import psycopg
from psycopg.rows import dict_row

from agent_platform_api.datasets.domain import DatasetError

S = "platform_dataqa"
COLUMNS = "id, business_id, version_id, kind, published_by, published_at, retired_at"


class DataQaPublications:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def _connect(self) -> psycopg.Connection[dict[str, Any]]:
        return psycopg.connect(self._dsn, row_factory=dict_row)

    def publish(self, business_id: UUID, version_id: UUID, actor: UUID) -> dict[str, Any]:
        """Publish a frozen data_qa version; an earlier active publication is retired."""
        with self._connect() as c:
            version = c.execute(
                "SELECT snapshot->'blueprint'->>'kind' AS kind FROM platform_business.versions"
                " WHERE id = %s AND business_id = %s",
                (version_id, business_id),
            ).fetchone()
            if version is None:
                raise DatasetError("version_not_found", 404)
            if version["kind"] != "data_qa":
                raise DatasetError("not_a_data_qa_version", 422)
            current = c.execute(
                f"SELECT {COLUMNS} FROM {S}.publication WHERE business_id = %s AND version_id = %s",
                (business_id, version_id),
            ).fetchone()
            if current is not None:
                if current["retired_at"] is not None:
                    raise DatasetError("version_retired", 409)
                return current
            c.execute(
                f"UPDATE {S}.publication SET retired_at = now() WHERE business_id = %s"
                " AND retired_at IS NULL",
                (business_id,),
            )
            row = c.execute(
                f"INSERT INTO {S}.publication (id, business_id, version_id, published_by)"
                " VALUES (%s,%s,%s,%s)"
                f" RETURNING {COLUMNS}",
                (uuid4(), business_id, version_id, actor),
            ).fetchone()
        assert row is not None
        return row

    def active(self, business_id: UUID) -> dict[str, Any] | None:
        with self._connect() as c:
            return c.execute(
                f"SELECT {COLUMNS}"
                f" FROM {S}.publication WHERE business_id = %s AND retired_at IS NULL",
                (business_id,),
            ).fetchone()
