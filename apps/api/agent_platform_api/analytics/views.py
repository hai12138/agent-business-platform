"""Per-business typed analytics views generated from frozen Business versions."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

HEADER = (
    "instance_id",
    "tenant_id",
    "business_id",
    "version_id",
    "applicant_id",
    "applicant_unit_id",
    "applicant_unit_name",
    "status_label",
    "workflow_state",
    "current_node_name",
    "source",
    "started_at",
    "completed_at",
    "duration_seconds",
)

_INT = r"'^-?[0-9]{1,18}$'"
_NUM = r"'^-?[0-9]+(\.[0-9]+)?$'"
_DATE = r"'^[0-9]{4}-[0-9]{2}-[0-9]{2}$'"
_DATETIME = r"'^[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9:.]+(Z|[+-][0-9:]+)?$'"


@dataclass(frozen=True)
class FieldColumn:
    column: str
    field_id: str
    field_type: str
    label: str
    deprecated: bool


def cast_expression(field_id: str, field_type: str) -> sql.Composable:
    """A safe typed projection of one jsonb field: malformed values become NULL, never an error."""
    raw = sql.SQL("(fields ->> {})").format(sql.Literal(field_id))
    patterns = {
        "integer": (_INT, "bigint"),
        "decimal": (_NUM, "numeric"),
        "date": (_DATE, "date"),
        "datetime": (_DATETIME, "timestamptz"),
    }
    if field_type in patterns:
        pattern, kind = patterns[field_type]
        return sql.SQL("CASE WHEN {raw} ~ {pattern} THEN {raw}::{kind} END").format(
            raw=raw,
            pattern=sql.SQL(pattern),
            kind=sql.SQL(kind),
        )
    if field_type == "boolean":
        return sql.SQL(
            "CASE WHEN lower({raw}) IN ('true', 'false') THEN lower({raw})::boolean END"
        ).format(raw=raw)
    return raw


def _slug(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9_]+", "_", value.lower()).strip("_")
    return cleaned or "x"


def node_fact_view(business_id: UUID) -> str:
    return f"nf_{business_id.hex}"


def participant_view(business_id: UUID) -> str:
    return f"pa_{business_id.hex}"


NODE_FACT_COLUMNS = (
    "task_id",
    "instance_id",
    "tenant_id",
    "business_id",
    "version_id",
    "node_id",
    "node_name",
    "state",
    "handler_id",
    "started_at",
    "completed_at",
    "duration_seconds",
    "overdue",
    "return_count",
    "transfer_count",
)
PARTICIPANT_COLUMNS = (
    "instance_id",
    "user_id",
    "tenant_id",
    "business_id",
    "is_applicant",
    "handled_nodes",
)


def has_node_limits(blueprints: list[dict[str, Any]]) -> bool:
    return any(
        task.get("time_limit")
        for blueprint in blueprints
        for task in (blueprint.get("runtime_definition") or {}).get("human_tasks", [])
    )


def has_process_limit(blueprints: list[dict[str, Any]]) -> bool:
    return any(
        (blueprint.get("runtime_definition") or {}).get("process_time_limit")
        for blueprint in blueprints
    )


# Overdue is judged when queried: a finished handling by its actual end, an open one by now.
NODE_OVERDUE = (
    "CASE WHEN time_limit_seconds IS NULL OR state = 'cancelled' THEN NULL"
    " ELSE coalesce(completed_at, now()) > started_at + make_interval(secs => time_limit_seconds)"
    " END"
)
PROCESS_OVERDUE = (
    "CASE WHEN time_limit_seconds IS NULL OR workflow_state = 'cancelled' THEN NULL"
    " ELSE coalesce(completed_at, now()) > started_at + make_interval(secs => time_limit_seconds)"
    " END"
)


def view_name(business_id: UUID, node_id: str | None = None) -> str:
    base = f"p_{business_id.hex}"
    if node_id is None:
        return base
    slug = _slug(node_id)[:24]
    digest = hashlib.sha256(node_id.encode()).hexdigest()[:6]
    return f"n_{business_id.hex[:20]}_{slug}_{digest}"[:63]


def field_columns(blueprints: list[dict[str, Any]]) -> list[FieldColumn]:
    """Merge fields by id across versions (oldest first); fields absent from the newest version
    stay and are flagged deprecated."""
    merged: dict[str, dict[str, Any]] = {}
    for blueprint in blueprints:
        for item in blueprint.get("fields", []):
            merged[item["id"]] = item
    latest = {item["id"] for item in blueprints[-1].get("fields", [])} if blueprints else set()
    used: set[str] = set()
    columns = []
    for field_id, item in merged.items():
        name = "f_" + _slug(str(item.get("code") or field_id[:8]))
        if name in used:
            name = f"{name}_{field_id[:8].replace('-', '')}"
        used.add(name)
        columns.append(
            FieldColumn(
                name,
                field_id,
                item.get("field_type", "text"),
                item.get("name", ""),
                field_id not in latest,
            )
        )
    return columns


def node_field_ids(blueprints: list[dict[str, Any]]) -> dict[str, set[str]]:
    nodes: dict[str, set[str]] = {}
    for blueprint in blueprints:
        for task in (blueprint.get("runtime_definition") or {}).get("human_tasks", []):
            nodes.setdefault(task["node_id"], set()).update(task.get("editable_field_ids", []))
    return nodes


class AnalyticsViews:
    """Regenerates a business's views whenever its set of frozen versions changes."""

    def __init__(self, source_dsn: str, writer_dsn: str) -> None:
        self._source, self._writer = source_dsn, writer_dsn

    def refresh(self) -> int:
        regenerated = 0
        self._static_views()
        with psycopg.connect(self._source) as source:
            source.read_only = True
            businesses = source.execute(
                "SELECT b.id, b.tenant_id FROM platform_business.businesses b"
                " WHERE EXISTS (SELECT 1 FROM platform_business.versions v"
                " WHERE v.business_id = b.id)"
            ).fetchall()
            for business_id, tenant_id in businesses:
                versions = source.execute(
                    "SELECT id, snapshot->'blueprint' FROM platform_business.versions"
                    " WHERE business_id = %s ORDER BY revision, id",
                    (business_id,),
                ).fetchall()
                if self._generate(business_id, tenant_id, versions):
                    regenerated += 1
        return regenerated

    def _static_views(self) -> None:
        with psycopg.connect(self._writer) as target:
            for name, query in (
                ("time_spine", "SELECT day AS ds FROM analytics.time_spine"),
                ("view_catalog", "SELECT * FROM analytics.view_catalog"),
                ("projection_state", "SELECT * FROM analytics.projection_state"),
                ("query_result", "SELECT * FROM analytics.query_result"),
            ):
                target.execute(
                    sql.SQL("CREATE OR REPLACE VIEW analytics_views.{} AS {}").format(
                        sql.Identifier(name),
                        sql.SQL(query),
                    )
                )
            target.commit()

    def _support_views(
        self, target: psycopg.Connection[Any], business_id: UUID, node_limits: bool = False
    ) -> None:
        for name, table, columns in (
            (node_fact_view(business_id), "node_fact", NODE_FACT_COLUMNS),
            (participant_view(business_id), "participant", PARTICIPANT_COLUMNS),
        ):
            selected: list[sql.Composable] = [sql.Identifier(c) for c in columns]
            if table == "node_fact" and node_limits:
                selected = [
                    sql.SQL(NODE_OVERDUE + " AS overdue") if c == "overdue" else sql.Identifier(c)
                    for c in columns
                ]
                selected.append(sql.Identifier("time_limit_seconds"))
            target.execute(
                sql.SQL(
                    "CREATE OR REPLACE VIEW analytics_views.{} AS SELECT {} FROM analytics.{}"
                    " WHERE business_id = {}"
                ).format(
                    sql.Identifier(name),
                    sql.SQL(", ").join(selected),
                    sql.Identifier(table),
                    sql.Literal(business_id),
                )
            )

    def _generate(
        self, business_id: UUID, tenant_id: UUID, versions: list[tuple[UUID, dict[str, Any]]]
    ) -> bool:
        ids = [v[0] for v in versions]
        with psycopg.connect(self._writer) as target:
            known = target.execute(
                "SELECT version_ids FROM analytics.view_catalog WHERE view_name = %s",
                (view_name(business_id),),
            ).fetchone()
            if known is not None and list(known[0]) == ids:
                return False
            blueprints = [v[1] or {} for v in versions]
            columns = field_columns(blueprints)
            nodes = node_field_ids(blueprints)
            self._support_views(target, business_id, has_node_limits(blueprints))
            self._create(
                target,
                business_id,
                tenant_id,
                ids,
                None,
                columns,
                None,
                has_process_limit(blueprints),
            )
            for node_id, editable in sorted(nodes.items()):
                own = [c for c in columns if c.field_id in editable]
                self._create(target, business_id, tenant_id, ids, node_id, own, node_id)
            target.commit()
        return True

    def _create(
        self,
        target: psycopg.Connection[Any],
        business_id: UUID,
        tenant_id: UUID,
        version_ids: list[UUID],
        node_id: str | None,
        columns: list[FieldColumn],
        node: str | None,
        process_limit: bool = False,
    ) -> None:
        name = view_name(business_id, node_id)
        limit_columns = (
            [
                sql.Identifier("time_limit_seconds"),
                sql.SQL(PROCESS_OVERDUE + " AS overdue"),
            ]
            if process_limit and node_id is None
            else []
        )
        selected = (
            [sql.Identifier(c) for c in HEADER]
            + limit_columns
            + [
                sql.SQL("{} AS {}").format(
                    cast_expression(f.field_id, f.field_type), sql.Identifier(f.column)
                )
                for f in columns
            ]
        )
        where = sql.SQL("business_id = {}").format(sql.Literal(business_id))
        if node is not None:
            where = sql.SQL(
                "{} AND EXISTS (SELECT 1 FROM analytics.node_fact nf"
                " WHERE nf.instance_id = i.instance_id AND nf.node_id = {})"
            ).format(where, sql.Literal(node))
        target.execute(
            sql.SQL("DROP VIEW IF EXISTS analytics_views.{}").format(sql.Identifier(name))
        )
        target.execute(
            sql.SQL(
                "CREATE VIEW analytics_views.{} AS SELECT {}"
                " FROM analytics.process_instance i WHERE {}"
            ).format(sql.Identifier(name), sql.SQL(", ").join(selected), where)
        )
        target.execute(
            """INSERT INTO analytics.view_catalog
               (view_name, tenant_id, business_id, kind, node_id, version_ids, columns,
                generated_at)
               VALUES (%s,%s,%s,%s,%s,%s,%s, now())
               ON CONFLICT (view_name) DO UPDATE SET version_ids = EXCLUDED.version_ids,
                 columns = EXCLUDED.columns, generated_at = now()""",
            (
                name,
                tenant_id,
                business_id,
                "process" if node_id is None else "node",
                node_id,
                version_ids,
                Jsonb(
                    [
                        {
                            "column": c.column,
                            "field_id": c.field_id,
                            "field_type": c.field_type,
                            "label": c.label,
                            "deprecated": c.deprecated,
                        }
                        for c in columns
                    ]
                ),
            ),
        )
