"""Caller-scoped SQL for process data: one implementation shared by process analytics and 问数.

Instance rows: participants only (unless the data-access rules widen them); form fields: only
those of nodes the caller handled (unless widened) read as values, the rest as NULL; administrators
see everything. Moved verbatim from `execution.py`; do not fork the permission logic."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .scope import ProcessScope
from .views import HEADER, NODE_FACT_COLUMNS, node_fact_view, participant_view, view_name

if TYPE_CHECKING:
    from .execution import BusinessCatalog


def start_fields(catalog: BusinessCatalog) -> frozenset[str]:
    owned = {f for fields in catalog.node_fields.values() for f in fields}
    return frozenset(f.field_id for f in catalog.fields if f.field_id not in owned)


def visible_fields(
    scope: ProcessScope,
    catalog: BusinessCatalog,
    handled_nodes: frozenset[str],
    applicant: bool,
) -> frozenset[str]:
    ids = frozenset(f.field_id for f in catalog.fields)
    if scope.administrator or scope.sees_all_fields:
        return ids
    own = {f for node in handled_nodes for f in catalog.node_fields.get(node, ())}
    if applicant:
        own |= start_fields(catalog)
    return frozenset(own) & ids


def _instance_predicate(scope: ProcessScope, alias: str, participants: str, caller: str) -> str:
    parts = []
    for version in scope.versions:
        if version.instances == "none":
            continue
        inside = (
            "TRUE"
            if version.instances == "all"
            else f"{alias}.instance_id IN (SELECT instance_id FROM analytics_views.{participants}"
            f" WHERE user_id = '{caller}')"
        )
        parts.append(f"({alias}.version_id = '{version.version_id}' AND {inside})")
    return "(" + " OR ".join(parts) + ")" if parts else "FALSE"


def process_subquery(scope: ProcessScope, catalog: BusinessCatalog, visible: frozenset[str]) -> str:
    caller = str(scope.subject_id)
    pa = participant_view(scope.business_id)
    wide = [str(v.version_id) for v in scope.versions if v.fields == "all_nodes"]
    columns = list(HEADER)
    selected = [f"p.{c}" for c in columns]
    if catalog.process_limit:
        selected += ["p.time_limit_seconds", "p.overdue"]
    owner_nodes = {f: n for n, fields in catalog.node_fields.items() for f in fields}
    starters = start_fields(catalog)
    for item in catalog.fields:
        if item.field_id not in visible:
            continue
        if scope.administrator or (len(wide) == len(scope.versions) and wide):
            selected.append(f"p.{item.column}")
            continue
        nodes = [n for n, fields in catalog.node_fields.items() if item.field_id in fields]
        handled = (
            "pa.handled_nodes && ARRAY["
            + ", ".join("'" + n.replace("'", "''") + "'" for n in nodes)
            + "]::text[]"
            if nodes
            else "FALSE"
        )
        if item.field_id in starters and item.field_id not in owner_nodes:
            handled = "pa.is_applicant"
        versions = ", ".join(f"'{v}'" for v in wide) or "NULL"
        selected.append(
            f"CASE WHEN p.version_id IN ({versions}) OR EXISTS (SELECT 1 FROM"
            f" analytics_views.{pa} pa WHERE pa.instance_id = p.instance_id AND"
            f" pa.user_id = '{caller}' AND {handled}) THEN p.{item.column} END AS {item.column}"
        )
    predicate = _instance_predicate(scope, "p", pa, caller)
    return (
        f"SELECT {', '.join(selected)} FROM analytics_views.{view_name(scope.business_id)} p"
        f" WHERE {predicate}"
    )


def node_subquery(scope: ProcessScope, catalog: BusinessCatalog | None = None) -> str:
    caller = str(scope.subject_id)
    pa = participant_view(scope.business_id)
    wide = [str(v.version_id) for v in scope.versions if v.fields == "all_nodes"]
    versions = ", ".join(f"'{v}'" for v in wide) or "NULL"
    names = [
        *NODE_FACT_COLUMNS,
        *(["time_limit_seconds"] if catalog and catalog.node_limits else []),
    ]
    columns = ", ".join(f"n.{c}" for c in names)
    predicate = _instance_predicate(scope, "n", pa, caller)
    return (
        f"SELECT {columns} FROM analytics_views.{node_fact_view(scope.business_id)} n"
        f" WHERE {predicate} AND (n.version_id IN ({versions}) OR n.handler_id = '{caller}')"
    )
