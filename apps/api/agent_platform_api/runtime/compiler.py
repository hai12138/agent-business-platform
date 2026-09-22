"""Compile a bounded executable artifact; never deploy user XML verbatim."""

import re
from dataclasses import dataclass
from xml.etree import ElementTree as ET

from agent_platform_api.business.domain import Blueprint

NS = "{http://www.omg.org/spec/BPMN/20100524/MODEL}"


class DeploymentNotReady(ValueError):
    """Immutable definition lacks an unambiguous, supported TEST execution contract."""


@dataclass(frozen=True)
class CompiledWorkflow:
    xml: str
    process_key: str


def compile_workflow(blueprint: Blueprint, process_key: str) -> CompiledWorkflow:
    workflow, config = blueprint.workflow, blueprint.runtime_definition
    if blueprint.schema_version != "2" or workflow is None or config is None:
        raise DeploymentNotReady("explicit runtime definition required")
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,159}", process_key):
        raise DeploymentNotReady("invalid platform process key")
    source = ET.fromstring(workflow.bpmn_xml)
    processes = source.findall(NS + "process")
    if len(processes) != 1:
        raise DeploymentNotReady("exactly one workflow process required")
    supported = {"startEvent": "start", "endEvent": "end", "userTask": "human_task"}
    nodes: dict[str, str] = {}
    edges: list[tuple[str, str, str]] = []
    for element in processes[0]:
        tag = element.tag.removeprefix(NS)
        if tag not in (*supported, "sequenceFlow"):
            raise DeploymentNotReady("unsupported executable node")
        allowed = {"id", "name"} | ({"sourceRef", "targetRef"} if tag == "sequenceFlow" else set())
        if list(element) or set(element.attrib) - allowed:
            raise DeploymentNotReady("unowned execution configuration")
        if any("${" in value or "#{" in value for value in element.attrib.values()):
            raise DeploymentNotReady("arbitrary expressions prohibited")
        identifier = element.get("id", "")
        if not identifier:
            raise DeploymentNotReady("missing node or flow identity")
        if tag == "sequenceFlow":
            edges.append((identifier, element.get("sourceRef", ""), element.get("targetRef", "")))
        else:
            nodes[identifier] = supported[tag]
    if nodes != {node.id: node.kind for node in workflow.nodes}:
        raise DeploymentNotReady("semantic nodes must match executable graph")
    starts = {key for key, kind in nodes.items() if kind == "start"}
    ends = {key for key, kind in nodes.items() if kind == "end"}
    if len(starts) != 1 or not ends:
        raise DeploymentNotReady("one start and at least one end required")
    if any(a not in nodes or b not in nodes for _, a, b in edges):
        raise DeploymentNotReady("dangling sequence flow")
    for key, kind in nodes.items():
        outgoing = [b for _, a, b in edges if a == key]
        if (kind == "end" and outgoing) or (kind != "end" and len(outgoing) != 1):
            raise DeploymentNotReady("ambiguous workflow path")
    reachable = set(starts)
    for _ in nodes:
        reachable.update(b for _, a, b in edges if a in reachable)
    ending = set(ends)
    for _ in nodes:
        ending.update(a for _, a, b in edges if b in ending)
    if set(nodes) != reachable or set(nodes) != ending:
        raise DeploymentNotReady("unreachable or non-terminating workflow")
    for task in config.human_tasks:
        completion = [
            action
            for action in task.actions
            if action.action in ("complete", "submit", "approve", "reject", "return")
        ]
        actor = "participant" if task.assignment.mode in ("multi_person", "any_one") else "assignee"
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
            if action.target_node_id and not any(
                source == task.node_id and target == action.target_node_id
                for _, source, target in edges
            ):
                raise DeploymentNotReady("action target must match declared workflow path")
    root = ET.Element(NS + "definitions", {"targetNamespace": "urn:platform:runtime"})
    process = ET.SubElement(root, NS + "process", {"id": process_key, "isExecutable": "true"})
    for element in processes[0]:
        ET.SubElement(process, element.tag, dict(element.attrib))
    return CompiledWorkflow(ET.tostring(root, encoding="unicode"), process_key)
