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
    root = ET.Element(NS + "definitions", {"targetNamespace": "urn:platform:runtime"})
    process = ET.SubElement(root, NS + "process", {"id": process_key, "isExecutable": "true"})
    for element in processes[0]:
        ET.SubElement(process, element.tag, dict(element.attrib))
    return CompiledWorkflow(ET.tostring(root, encoding="unicode"), process_key)
