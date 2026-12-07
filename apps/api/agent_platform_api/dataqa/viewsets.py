# ruff: noqa: E501
"""Generated view sets of 问数 model versions: created through the `qa_` definer function,
recorded in `platform_dataqa.view_set`, re-created when a referenced stored table evolves."""

from __future__ import annotations

import hashlib
import json
from typing import Any
from uuid import UUID

import psycopg
from psycopg.conninfo import conninfo_to_dict
from psycopg.types.json import Jsonb

from agent_platform_api.datasets.repository import PostgresDatasetRepository
from agent_platform_api.datasets.storage import ExternalStorage, TableInfo

from .domain import DataQaModel
from .engine import DatasetFacts, QaError, create_views, dataqa_schema, descendants
from .live import restricted_model


class ViewSets:
    def __init__(
        self,
        platform_dsn: str,
        writer_dsn: str,
        reader_dsn: str,
        datasets: PostgresDatasetRepository,
    ) -> None:
        self._platform, self._writer, self._datasets = platform_dsn, writer_dsn, datasets
        self._storage = ExternalStorage(writer_dsn)
        self._reader_role = str(conninfo_to_dict(reader_dsn).get("user", ""))

    def facts(self, model: DataQaModel) -> dict[str, DatasetFacts]:
        found: dict[str, DatasetFacts] = {}
        for item in model.datasets:
            revision = next(
                (
                    r
                    for r in self._datasets.revisions(item.dataset_id)
                    if r.revision == item.revision and r.state == "confirmed"
                ),
                None,
            )
            if revision is not None and revision.definition.fetch_mode == "live":
                found[item.alias] = DatasetFacts(
                    item.alias, revision.definition, TableInfo("", "", revision.revision, {})
                )
                continue
            table = self._storage.table(item.dataset_id)
            if revision is None or table is None:
                raise QaError("dataset_not_stored", "引用的数据集还没有落库数据")
            found[item.alias] = DatasetFacts(item.alias, revision.definition, table)
        return found

    @staticmethod
    def signature(facts: dict[str, DatasetFacts]) -> str:
        shape = {
            alias: [
                item.table.schema,
                item.table.table,
                sorted(
                    (k, v["column"]) for k, v in item.table.columns.items() if v.get("active", True)
                ),
            ]
            for alias, item in sorted(facts.items())
            if item.table.table
        }
        return hashlib.sha256(json.dumps(shape, sort_keys=True).encode()).hexdigest()

    def recorded(self, version_id: UUID) -> dict[str, Any] | None:
        with psycopg.connect(self._platform) as c:
            row = c.execute(
                "SELECT schema_name, columns FROM platform_dataqa.view_set WHERE version_id = %s",
                (version_id,),
            ).fetchone()
        return {"schema": row[0], **row[1]} if row else None

    def ensure(
        self, key: UUID, model: DataQaModel, *, record: bool = True
    ) -> tuple[str, dict[str, dict[str, str]]]:
        """(schema, column kinds per alias); (re)creates the views when missing or stale.
        `key` is the version id (published) or a stable preview id (draft preview, not recorded)."""
        facts = self.facts(model)
        signature = self.signature(facts)
        schema = dataqa_schema(key)
        if record:
            current = self.recorded(key)
            if current is not None and current.get("signature") == signature:
                return current["schema"], current["kinds"]
        below = descendants(model)
        stored = {
            a
            for a, item in facts.items()
            if item.table.table and all(b in facts and facts[b].table.table for b in below[a])
        }
        kinds: dict[str, dict[str, str]] = {}
        if stored:
            with psycopg.connect(self._writer, autocommit=True) as c:
                kinds = create_views(
                    c, schema, self._reader_role, restricted_model(model, stored), facts
                )
        if record:
            with psycopg.connect(self._platform) as c:
                c.execute(
                    "INSERT INTO platform_dataqa.view_set (version_id, schema_name, columns)"
                    " VALUES (%s,%s,%s) ON CONFLICT (version_id) DO UPDATE"
                    " SET columns = EXCLUDED.columns, created_at = now()",
                    (key, schema, Jsonb({"kinds": kinds, "signature": signature})),
                )
        return schema, kinds
