"""The read plan of a REST dataset: method, paging mode and where each parameter goes."""

from __future__ import annotations

from typing import Any

from agent_platform_api.integrations.rest_rows import RestPlan

from .domain import DatasetDefinition


def rest_plan(definition: DatasetDefinition, locator: dict[str, Any]) -> RestPlan:
    rest = definition.rest
    params = {p.purpose: p.name for p in rest.params} if rest else {}
    mode = rest.pagination if rest else "page_number"
    if mode == "page_number" and "page" not in params and "page_size" not in params:
        mode = "none"
    return RestPlan(
        method=str(locator.get("method", "GET")),
        pagination=mode,
        page_param=params.get("page"),
        page_size_param=params.get("page_size"),
        offset_param=params.get("offset"),
        limit_param=params.get("limit") or params.get("page_size"),
        cursor_param=params.get("cursor"),
        cursor_path=rest.cursor_path if rest else None,
        total_path=rest.total_path if rest else None,
        body_params=frozenset(p.name for p in rest.params if p.location == "body")
        if rest
        else frozenset(),
        body_template=dict(rest.body or {}) if rest and rest.body else {},
    )
