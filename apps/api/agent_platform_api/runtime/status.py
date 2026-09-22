"""Resolve a business conclusion only from its pinned, explicit event mappings."""

from collections.abc import Mapping
from dataclasses import dataclass
from uuid import UUID

from agent_platform_api.business.domain import Blueprint

from .domain import FieldValue
from .rules import evaluate_rule


@dataclass(frozen=True)
class StatusResolution:
    status_id: UUID
    error_code: str | None = None


def resolve_business_status(
    blueprint: Blueprint,
    current_status_id: UUID,
    event_type: str,
    node_id: str | None,
    outcome: str | None,
    fields: Mapping[str, FieldValue],
) -> StatusResolution:
    definition = blueprint.runtime_definition
    if definition is None:
        return StatusResolution(current_status_id)
    current = next((item for item in blueprint.statuses if item.id == current_status_id), None)
    if current is None:
        return StatusResolution(current_status_id, "unknown_business_status")
    matches = []
    unresolved = False
    for mapping in definition.status_mappings:
        if mapping.from_id != current_status_id or mapping.event != event_type:
            continue
        if mapping.workflow_node_id is not None and mapping.workflow_node_id != node_id:
            continue
        if mapping.outcome is not None and mapping.outcome != outcome:
            continue
        if mapping.rule_id is not None:
            rule = next((item for item in blueprint.rules if item.id == mapping.rule_id), None)
            decision = evaluate_rule(rule, fields) if rule is not None else None
            if decision is None:
                unresolved = True
            if decision is not True:
                continue
        matches.append(mapping)
    if unresolved:
        return StatusResolution(current_status_id, "status_rule_unresolved")
    if len(matches) > 1:
        return StatusResolution(current_status_id, "ambiguous_status_mapping")
    if not matches:
        return StatusResolution(current_status_id)
    target = matches[0].to_id
    if current.terminal and target != current_status_id:
        return StatusResolution(current_status_id, "terminal_business_status")
    return StatusResolution(target)
