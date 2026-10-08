"""Compile a bounded executable artifact; never deploy user XML verbatim."""

import re
from dataclasses import dataclass

from agent_platform_api.business.domain import Blueprint, ResourceKind
from agent_platform_api.business.plugin_qualification import (
    PluginQualificationPort,
    require_plugin_qualification,
)

from .graph import ControlledGraph
from .graph import DeploymentNotReady as DeploymentNotReady


@dataclass(frozen=True)
class CompiledWorkflow:
    xml: str
    process_key: str


def compile_workflow(
    blueprint: Blueprint,
    process_key: str,
    plugin_qualification: PluginQualificationPort | None = None,
) -> CompiledWorkflow:
    try:
        require_plugin_qualification(blueprint, plugin_qualification)
    except ValueError as error:
        raise DeploymentNotReady("plugin_runtime_qualification_required") from error
    workflow, config = blueprint.workflow, blueprint.runtime_definition
    if blueprint.schema_version not in ("2", "3", "4", "5") or workflow is None or config is None:
        raise DeploymentNotReady("explicit runtime definition required")
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,159}", process_key):
        raise DeploymentNotReady("invalid platform process key")
    graph = ControlledGraph(blueprint)
    for declaration in config.capability_nodes or ():
        node = next(n for n in workflow.nodes if n.id == declaration.node_id)
        requirement = next(
            (r for r in blueprint.requirements if r.id == node.capability_requirement_id), None
        )
        binding = next(
            (b for b in blueprint.bindings if b.requirement_id == node.capability_requirement_id),
            None,
        )
        if (
            requirement is None
            or requirement.kind != ResourceKind.CAPABILITY
            or not requirement.confirmed
            or requirement.source_node_id != node.id
            or binding is None
            or binding.reference.resource_id != declaration.capability.capability_id
            or binding.reference.version != str(declaration.capability.version)
        ):
            raise DeploymentNotReady("capability node requires its exact confirmed binding")
        if declaration.contract.environment != "TEST":
            raise DeploymentNotReady("capability execution is TEST only")
    for task in config.human_tasks:
        completion = [
            action
            for action in task.actions
            if action.action in ("complete", "submit", "approve", "reject", "return")
        ]
        actor = (
            "applicant"
            if task.assignment.applicant
            else "participant"
            if task.assignment.mode in ("multi_person", "any_one")
            else "assignee"
        )
        if not any(actor in action.actors for action in completion):
            raise DeploymentNotReady("explicit handling completion required")
        if task.assignment.mode == "pool" and not any(
            action.action == "claim" and "candidate" in action.actors for action in task.actions
        ):
            raise DeploymentNotReady("pool requires explicit claim")
        if task.assignment.mode in ("multi_person", "any_one") or any(
            action.action == "add_participant" for action in task.actions
        ):
            positive = {
                action.outcome
                for action in completion
                if action.action in ("complete", "submit", "approve")
            }
            if len(positive) != 1:
                raise DeploymentNotReady("participant positive aggregation must be unambiguous")
        for action in task.actions:
            if (
                action.action in ("transfer", "delegate", "add_participant")
                and action.target_scope is None
            ):
                raise DeploymentNotReady("explicit target scope required")
            if action.action == "add_participant" and (
                action.placement is None or not any("participant" in c.actors for c in completion)
            ):
                raise DeploymentNotReady("explicit participant placement and completion required")
            if action.action == "delegate" and not any("delegate" in c.actors for c in completion):
                raise DeploymentNotReady("explicit delegated result action required")
            if action.action == "return" and not action.target_node_id:
                raise DeploymentNotReady("declared return path required")
            if (
                action.action == "return"
                and graph.nodes.get(action.target_node_id or "") != "human_task"
            ):
                raise DeploymentNotReady("return requires a declared Human supplement node")
            if action.target_node_id and action.target_node_id not in graph.action_targets(
                task.node_id
            ):
                raise DeploymentNotReady("action target must match declared workflow path")
    return CompiledWorkflow(graph.compile(process_key), process_key)
