"""Shared TEST-executable rules for a Draft; deploy-time compile remains authoritative."""

import hashlib
from xml.etree import ElementTree as ET

from .domain import Blueprint, ResourceKind
from .plugin_qualification import PluginQualificationPort, require_plugin_qualification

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
        if blueprint.schema_version in ("3", "4", "5"):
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


def require_executable(
    blueprint: Blueprint, plugin_qualification: PluginQualificationPort | None = None
) -> ControlledGraph:
    try:
        require_plugin_qualification(blueprint, plugin_qualification)
    except ValueError as error:
        raise DeploymentNotReady("plugin_runtime_qualification_required") from error
    workflow, config = blueprint.workflow, blueprint.runtime_definition
    if blueprint.schema_version not in ("2", "3", "4", "5") or workflow is None or config is None:
        raise DeploymentNotReady("explicit runtime definition required")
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
    for query in config.capability_queries or ():
        declaration = next(
            (c for c in blueprint.capabilities if c.id == query.declaration_id), None
        )
        exact = (str(query.capability.capability_id), str(query.capability.version))
        bound = {
            r.id
            for r in blueprint.requirements
            if r.kind == ResourceKind.CAPABILITY and r.confirmed
            for b in blueprint.bindings
            if b.requirement_id == r.id
            and (str(b.reference.resource_id), b.reference.version) == exact
        }
        if declaration is None or not bound & set(declaration.capability_requirement_ids):
            raise DeploymentNotReady("external query requires its exact confirmed binding")
        if query.contract.environment != "TEST":
            raise DeploymentNotReady("capability execution is TEST only")
    for write in config.capability_actions or ():
        action_declaration = next(
            (c for c in blueprint.capabilities if c.id == write.declaration_id), None
        )
        exact = (str(write.capability.capability_id), str(write.capability.version))
        bound = {
            r.id
            for r in blueprint.requirements
            if r.kind == ResourceKind.CAPABILITY and r.confirmed
            for b in blueprint.bindings
            if b.requirement_id == r.id
            and (str(b.reference.resource_id), b.reference.version) == exact
        }
        if action_declaration is None or not bound & set(
            action_declaration.capability_requirement_ids
        ):
            raise DeploymentNotReady("external action requires its exact confirmed binding")
        if write.contract.environment != "TEST":
            raise DeploymentNotReady("capability execution is TEST only")
    require_executable_tasks(blueprint, graph)
    return graph


def require_executable_tasks(blueprint: Blueprint, graph: ControlledGraph) -> None:
    config = blueprint.runtime_definition
    for task in config.human_tasks if config else ():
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


def draft_problem(blueprint: Blueprint) -> str | None:
    """Graph and Human-task rules a Draft can satisfy before bindings or plugin qualification."""
    if blueprint.workflow is None or blueprint.runtime_definition is None:
        return None
    try:
        require_executable_tasks(blueprint, ControlledGraph(blueprint))
    except (DeploymentNotReady, ET.ParseError) as error:
        return str(error) or type(error).__name__
    return None
