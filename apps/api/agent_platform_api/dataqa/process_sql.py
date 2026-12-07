"""The caller-scoped process side of a 问数 query: the audited process analytics subquery,
narrowed to the columns the model pinned. No second permission model lives here."""

from __future__ import annotations

from agent_platform_api.analytics.execution import BusinessCatalog
from agent_platform_api.analytics.scope import ProcessScope
from agent_platform_api.analytics.scope_sql import node_subquery, process_subquery, visible_fields

from .domain import ProcessSource, process_column_types
from .engine import QaError
from .validation import check_process_structure


def scoped_process_sql(
    source: ProcessSource,
    scope: ProcessScope,
    catalog: BusinessCatalog,
    handled_nodes: frozenset[str],
    applicant: bool,
    columns: list[dict[str, str]],
) -> str:
    """`SELECT <pinned columns> FROM (<scoped process subquery>) AS <alias>` for an instance-grain
    source. The pinned fields must still match the process view (`columns` is its catalog);
    participants, own-node masking, widening and administrators come from the shared helper."""
    if source.grain == "node":
        # one row per task: the shared node subquery (participant instances; only the caller's
        # own tasks unless the data-access rules widen fields to all nodes); no form fields
        if source.fields:
            raise QaError("process_node_fields", "节点办理数据不能固定表单字段，请改用流程实例")
        inner_node = node_subquery(scope, catalog)
        chosen = ", ".join(f"s.{name}" for name in process_column_types(source))
        return f"SELECT {chosen} FROM ({inner_node}) AS s"
    check_process_structure(source, columns)
    visible = visible_fields(scope, catalog, handled_nodes, applicant)
    inner = process_subquery(scope, catalog, visible)
    shown = {item.column for item in catalog.fields if item.field_id in visible}
    pinned = {f.column for f in source.fields}
    # the shared subquery leaves out fields the caller may not see: they read as NULL here
    selected = ", ".join(
        f"NULL AS {name}" if name in pinned and name not in shown else f"s.{name}"
        for name in process_column_types(source)
    )
    return f"SELECT {selected} FROM ({inner}) AS s"
