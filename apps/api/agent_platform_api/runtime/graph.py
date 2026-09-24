"""Validate a bounded BPMN graph and compile only platform-owned routing expressions."""

import hashlib
from xml.etree import ElementTree as ET

from agent_platform_api.business.domain import Blueprint

NS = "{http://www.omg.org/spec/BPMN/20100524/MODEL}"


class DeploymentNotReady(ValueError):
    """Immutable definition lacks an unambiguous, supported TEST execution contract."""


class ControlledGraph:
    def __init__(self, blueprint: Blueprint) -> None:
        workflow, config = blueprint.workflow, blueprint.runtime_definition
        if workflow is None or config is None:
            raise DeploymentNotReady("explicit runtime graph required")
        processes = ET.fromstring(workflow.bpmn_xml).findall(NS + "process")
        if len(processes) != 1:
            raise DeploymentNotReady("exactly one workflow process required")
        self.elements = tuple(processes[0])
        supported = {
            "startEvent": "start",
            "endEvent": "end",
            "userTask": "human_task",
            "exclusiveGateway": "gateway",
            "intermediateCatchEvent": "timer",
        }
        if blueprint.schema_version in ("3", "4"):
            supported.update(
                {"serviceTask": "capability", "sendTask": "capability", "receiveTask": "capability"}
            )
        self.nodes: dict[str, str] = {}
        self.edges: list[tuple[str, str, str]] = []
        self.timers = {n.id: n.timer_duration_seconds for n in workflow.nodes if n.kind == "timer"}
        for element in self.elements:
            tag = element.tag.removeprefix(NS)
            if element.tag != NS + tag or tag not in (*supported, "sequenceFlow"):
                raise DeploymentNotReady("unsupported executable node")
            allowed = {"id", "name"} | (
                {"sourceRef", "targetRef"} if tag == "sequenceFlow" else set()
            )
            if set(element.attrib) - allowed:
                raise DeploymentNotReady("unowned execution configuration")
            if any("${" in value or "#{" in value for value in element.attrib.values()):
                raise DeploymentNotReady("arbitrary expressions prohibited")
            identifier = element.get("id", "")
            if not identifier:
                raise DeploymentNotReady("missing node or flow identity")
            if tag == "sequenceFlow":
                if list(element):
                    raise DeploymentNotReady("source execution expressions prohibited")
                self.edges.append(
                    (identifier, element.get("sourceRef", ""), element.get("targetRef", ""))
                )
            else:
                self.nodes[identifier] = supported[tag]
        if self.nodes != {n.id: n.kind for n in workflow.nodes}:
            raise DeploymentNotReady("semantic nodes must match executable graph")
        if any(a not in self.nodes or b not in self.nodes for _, a, b in self.edges):
            raise DeploymentNotReady("dangling sequence flow")
        for element in self.elements:
            self._children(element)
        starts = {key for key, kind in self.nodes.items() if kind == "start"}
        ends = {key for key, kind in self.nodes.items() if kind == "end"}
        if len(starts) != 1 or not ends:
            raise DeploymentNotReady("one start and at least one end required")
        for key, kind in self.nodes.items():
            outgoing = self.outgoing(key)
            if kind == "start" and any(b == key for _, _, b in self.edges):
                raise DeploymentNotReady("start cannot have incoming flow")
            if (kind == "end" and outgoing) or (kind != "end" and not outgoing):
                raise DeploymentNotReady("missing or invalid workflow path")
            if kind not in ("end", "human_task", "gateway") and len(outgoing) != 1:
                raise DeploymentNotReady("ambiguous workflow path")
        reachable, ending = set(starts), set(ends)
        for _ in self.nodes:
            reachable.update(b for _, a, b in self.edges if a in reachable)
            ending.update(a for _, a, b in self.edges if b in ending)
        if set(self.nodes) != reachable or set(self.nodes) != ending:
            raise DeploymentNotReady("unreachable or non-terminating workflow")
        self.conditions: dict[str, str] = {}
        tasks = {t.node_id: t for t in config.human_tasks}
        for node_id, kind in self.nodes.items():
            outgoing = self.outgoing(node_id)
            if len(outgoing) <= 1:
                continue
            source = node_id
            if kind == "gateway":
                incoming = [a for _, a, b in self.edges if b == node_id]
                if (
                    len(incoming) != 1
                    or incoming[0] not in tasks
                    or len(self.outgoing(incoming[0])) != 1
                ):
                    raise DeploymentNotReady("outcome gateway needs one immediate Human source")
                source = incoming[0]
            if source not in tasks:
                raise DeploymentNotReady("explicit outcome routing required")
            targets = [target for _, target in outgoing]
            if len(targets) != len(set(targets)):
                raise DeploymentNotReady("duplicate outgoing target")
            routing: dict[str, str] = {}
            for action in tasks[source].actions:
                if action.action not in ("complete", "submit", "approve", "reject", "return"):
                    continue
                if action.outcome is None or action.target_node_id not in targets:
                    raise DeploymentNotReady("every completion requires a declared route")
                if action.outcome in routing and routing[action.outcome] != action.target_node_id:
                    raise DeploymentNotReady("ambiguous outcome route")
                routing[action.outcome] = action.target_node_id
            if set(routing.values()) != set(targets):
                raise DeploymentNotReady("unmapped outgoing route")
            for flow_id, target in outgoing:
                digests = sorted(
                    hashlib.sha256(outcome.encode()).hexdigest()
                    for outcome, dest in routing.items()
                    if dest == target
                )
                self.conditions[flow_id] = (
                    "${"
                    + " || ".join("platform_route == '" + digest + "'" for digest in digests)
                    + "}"
                )

    def outgoing(self, node_id: str) -> list[tuple[str, str]]:
        return [(flow_id, target) for flow_id, source, target in self.edges if source == node_id]

    def action_targets(self, node_id: str) -> set[str]:
        targets = {target for _, target in self.outgoing(node_id)}
        if len(targets) == 1:
            target = next(iter(targets))
            if self.nodes[target] == "gateway":
                return {node for _, node in self.outgoing(target)}
        return targets

    def _children(self, element: ET.Element) -> None:
        identifier = element.get("id", "")
        timer_count = 0
        references: set[tuple[str, str]] = set()
        for child in element:
            if child.tag in (NS + "incoming", NS + "outgoing"):
                ref = (child.text or "").strip()
                direction = child.tag.removeprefix(NS)
                edge = next((e for e in self.edges if e[0] == ref), None)
                if (
                    list(child)
                    or child.attrib
                    or edge is None
                    or edge[2 if direction == "incoming" else 1] != identifier
                    or (direction, ref) in references
                ):
                    raise DeploymentNotReady("invalid BPMN connectivity reference")
                references.add((direction, ref))
            elif child.tag == NS + "timerEventDefinition" and self.nodes.get(identifier) == "timer":
                timer_count += 1
                duration = list(child)
                if (
                    set(child.attrib) - {"id"}
                    or len(duration) != 1
                    or duration[0].tag != NS + "timeDuration"
                    or duration[0].attrib
                    or list(duration[0])
                    or (duration[0].text or "").strip() != f"PT{self.timers[identifier]}S"
                ):
                    raise DeploymentNotReady("Timer must match explicit literal duration")
            else:
                raise DeploymentNotReady("unowned execution configuration")
        if self.nodes.get(identifier) == "timer" and timer_count != 1:
            raise DeploymentNotReady("exactly one Timer definition required")

    def compile(self, process_key: str) -> str:
        root = ET.Element(
            NS + "definitions",
            {
                "targetNamespace": "urn:platform:runtime",
                "xmlns:bpmn": NS[1:-1],
            },
        )
        process = ET.SubElement(root, NS + "process", {"id": process_key, "isExecutable": "true"})
        for element in self.elements:
            identifier = element.get("id", "")
            tag = NS + "receiveTask" if self.nodes.get(identifier) == "capability" else element.tag
            output = ET.SubElement(process, tag, dict(element.attrib))
            if identifier in self.timers:
                timer = ET.SubElement(output, NS + "timerEventDefinition")
                ET.SubElement(timer, NS + "timeDuration").text = f"PT{self.timers[identifier]}S"
            if identifier in self.conditions:
                expression = ET.SubElement(
                    output,
                    NS + "conditionExpression",
                    {
                        "{http://www.w3.org/2001/XMLSchema-instance}type": "bpmn:tFormalExpression",
                    },
                )
                expression.text = self.conditions[identifier]
        return ET.tostring(root, encoding="unicode")
