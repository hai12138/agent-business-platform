"""Deterministic, idempotent proposal rewrites that never invent Roles, users or routes."""

from collections.abc import Callable
from uuid import UUID
from xml.etree import ElementTree as ET

from .domain import Blueprint, HumanTaskDefinition, Workflow
from .executable import NS
from .proposals import Interview, SetRuntimeDefinition, SetWorkflow

_OWNED_CHILDREN = {NS + "incoming", NS + "outgoing", NS + "timerEventDefinition"}
_OWNED_ATTRIBUTES = {"id", "name", "sourceRef", "targetRef"}
_COMPLETION = ("complete", "submit", "approve", "reject", "return")


def owned_bpmn(xml: str, timers: dict[str, int] | None = None) -> str:
    """Drop engine configuration the platform compiler owns and pin Timer literals.

    Removes sequenceFlow children (conditions), foreign attributes, unowned children and
    incoming/outgoing references that do not match a declared flow. A Timer node's
    definition is rewritten from its explicit semantic duration.
    """
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        return xml
    timers = timers or {}
    changed = False
    for process in root.findall(NS + "process"):
        flows = {
            e.get("id"): (e.get("sourceRef"), e.get("targetRef"))
            for e in process
            if e.tag == NS + "sequenceFlow"
        }
        for element in process:
            identifier = element.get("id")
            for key in [k for k in element.attrib if k not in _OWNED_ATTRIBUTES]:
                del element.attrib[key]
                changed = True
            seen: set[tuple[str, str]] = set()
            for child in list(element):
                ref = (child.text or "").strip()
                flow = flows.get(ref)
                direction = child.tag.removeprefix(NS)
                keep = (
                    element.tag != NS + "sequenceFlow"
                    and child.tag in _OWNED_CHILDREN
                    and (
                        child.tag == NS + "timerEventDefinition"
                        or (
                            flow is not None
                            and flow[1 if direction == "incoming" else 0] == identifier
                            and not child.attrib
                            and not list(child)
                            and (direction, ref) not in seen
                        )
                    )
                )
                if child.tag == NS + "timerEventDefinition" and identifier not in timers:
                    keep = False
                if keep and child.tag != NS + "timerEventDefinition":
                    seen.add((direction, ref))
                if not keep:
                    element.remove(child)
                    changed = True
            if identifier in timers:
                literal = f"PT{timers[identifier]}S"
                definitions = element.findall(NS + "timerEventDefinition")
                current = definitions[0] if len(definitions) == 1 else None
                durations = list(current) if current is not None else []
                if (
                    current is None
                    or set(current.attrib) - {"id"}
                    or len(durations) != 1
                    or durations[0].tag != NS + "timeDuration"
                    or durations[0].attrib
                    or list(durations[0])
                    or (durations[0].text or "").strip() != literal
                ):
                    for definition in definitions:
                        element.remove(definition)
                    definition = ET.SubElement(element, NS + "timerEventDefinition")
                    ET.SubElement(definition, NS + "timeDuration").text = literal
                    changed = True
    return ET.tostring(root, encoding="unicode") if changed else xml


def _flows(root: ET.Element) -> list[tuple[str, str, str]]:
    return [
        (element.get("id") or "", element.get("sourceRef") or "", element.get("targetRef") or "")
        for process in root.findall(NS + "process")
        for element in process
        if element.tag == NS + "sequenceFlow"
    ]


def _outgoing(flows: list[tuple[str, str, str]], source: str) -> list[tuple[str, str]]:
    return [(flow_id, target) for flow_id, src, target in flows if src == source]


def drop_unmapped_routes(
    workflow: Workflow, tasks: dict[str, HumanTaskDefinition]
) -> tuple[Workflow, dict[str, HumanTaskDefinition]]:
    """Remove completion exits the actions do not select, and nodes that then have no path.

    Transfer, withdraw and cancel stay on the task. No sequence flow is added.
    """
    try:
        root = ET.fromstring(workflow.bpmn_xml)
    except ET.ParseError:
        return workflow, tasks
    kinds = {node.id: node.kind for node in workflow.nodes}
    flows = _flows(root)
    original = {flow_id for flow_id, _, _ in flows if flow_id}
    drop: set[str] = set()
    for node_id, task in tasks.items():
        direct = _outgoing(flows, node_id)
        routed = direct
        if len(direct) == 1 and kinds.get(direct[0][1]) == "gateway":
            routed = _outgoing(flows, direct[0][1])
        if len(routed) <= 1:
            continue
        targets = {target for _, target in routed}
        mapped = {
            action.target_node_id
            for action in task.actions
            if action.action in _COMPLETION and action.target_node_id in targets
        }
        if not mapped or mapped == targets:
            continue
        drop.update(flow_id for flow_id, target in routed if target not in mapped)
    if not drop:
        return workflow, tasks
    flows = [item for item in flows if item[0] not in drop]
    start = next((node.id for node in workflow.nodes if node.kind == "start"), None)
    if start is None:
        return workflow, tasks
    forward = {start}
    growing = True
    while growing:
        growing = False
        for _, source, target in flows:
            if source in forward and target not in forward:
                forward.add(target)
                growing = True
    ends = {node.id for node in workflow.nodes if node.kind == "end" and node.id in forward}
    if not ends:
        return workflow, tasks
    backward = set(ends)
    growing = True
    while growing:
        growing = False
        for _, source, target in flows:
            if target in backward and source not in backward:
                backward.add(source)
                growing = True
    keep = forward & backward
    if start not in keep:
        return workflow, tasks
    drop.update(
        flow_id
        for flow_id, source, target in flows
        if source not in keep or target not in keep
    )
    for process in root.findall(NS + "process"):
        for element in list(process):
            identifier = element.get("id")
            if element.tag == NS + "sequenceFlow" and identifier in drop:
                process.remove(element)
                continue
            if element.tag != NS + "sequenceFlow" and identifier and identifier not in keep:
                process.remove(element)
                continue
            for child in list(element):
                reference = (child.text or "").strip()
                if child.tag in (NS + "incoming", NS + "outgoing") and reference in drop:
                    element.remove(child)
    xml = ET.tostring(root, encoding="unicode")
    try:
        retained = {flow_id for flow_id, _, _ in _flows(ET.fromstring(xml))}
    except ET.ParseError:
        return workflow, tasks
    if not retained <= original:
        return workflow, tasks
    nodes = tuple(node for node in workflow.nodes if node.id in keep)
    if {node.id for node in nodes} != keep:
        return workflow, tasks
    kept_tasks = {node_id: task for node_id, task in tasks.items() if node_id in keep}
    return workflow.model_copy(update={"bpmn_xml": xml, "nodes": nodes}), kept_tasks


def _role_need(task: HumanTaskDefinition, role_name: Callable[[UUID], str | None]) -> str | None:
    assignment = task.assignment
    if assignment.applicant:
        return "申请人（发起本业务的人）"
    if assignment.scope is not None and not assignment.scope.role_ids:
        return "由指定人员或部门处理"
    if assignment.scope is not None:
        names = [role_name(role_id) for role_id in assignment.scope.role_ids]
        need = "由业务角色「" + "、".join(n for n in names if n) + "」处理"
        if all(names) and len(need) <= 1000:
            return need
    return None


def normalize_interview(
    interview: Interview, draft: Blueprint, role_name: Callable[[UUID], str | None]
) -> Interview:
    operations = list(interview.operations)
    workflow_index, workflow = next(
        ((i, op.value) for i, op in enumerate(operations) if isinstance(op, SetWorkflow)),
        (None, draft.workflow),
    )
    runtime = next(
        (op.value for op in operations if isinstance(op, SetRuntimeDefinition)),
        draft.runtime_definition,
    )
    if workflow is None or (
        workflow_index is None
        and not any(isinstance(op, SetRuntimeDefinition) for op in operations)
    ):
        return interview
    original_tasks = runtime.human_tasks if runtime is not None else ()
    source_xml, source_nodes = workflow.bpmn_xml, workflow.nodes
    tasks = {t.node_id: t for t in original_tasks}
    workflow, tasks = drop_unmapped_routes(workflow, tasks)
    if runtime is not None:
        runtime = runtime.model_copy(
            update={"human_tasks": tuple(task for task in original_tasks if task.node_id in tasks)}
        )
    nodes = []
    for node in workflow.nodes:
        need = None
        if node.kind == "human_task" and node.role_need is None and node.id in tasks:
            need = _role_need(tasks[node.id], role_name)
        nodes.append(node if need is None else node.model_copy(update={"role_need": need}))
    xml = owned_bpmn(
        workflow.bpmn_xml,
        {
            n.id: n.timer_duration_seconds
            for n in workflow.nodes
            if n.kind == "timer" and n.timer_duration_seconds is not None
        },
    )
    task_changed = runtime is not None and runtime.human_tasks != original_tasks
    if xml == source_xml and nodes == list(source_nodes) and not task_changed:
        return interview
    value = Workflow.model_validate(
        workflow.model_dump() | {"bpmn_xml": xml, "nodes": [n.model_dump() for n in nodes]}
    )
    if workflow_index is None:
        operations.append(SetWorkflow(value=value))
    else:
        operations[workflow_index] = SetWorkflow(value=value)
    if task_changed and runtime is not None:
        replacement = SetRuntimeDefinition(value=runtime)
        runtime_index = next(
            (i for i, op in enumerate(operations) if isinstance(op, SetRuntimeDefinition)), None
        )
        if runtime_index is None:
            operations.append(replacement)
        else:
            operations[runtime_index] = replacement
    return interview.model_copy(update={"operations": tuple(operations)})


def next_artifact_revision(candidate: Blueprint, history: tuple[Blueprint, ...]) -> Blueprint:
    """Bump a reused workflow revision instead of rejecting a changed artifact."""
    workflow = candidate.workflow
    if workflow is None:
        return candidate
    same = [b for b in history if b.workflow is not None and b.workflow.id == workflow.id]
    reused = any(
        b.workflow is not None
        and b.workflow.revision == workflow.revision
        and (b.workflow != workflow or b.runtime_definition != candidate.runtime_definition)
        for b in same
    )
    if not reused:
        return candidate
    revision = max(b.workflow.revision for b in same if b.workflow is not None) + 1
    return Blueprint.model_validate(
        candidate.model_dump()
        | {"workflow": workflow.model_copy(update={"revision": revision}).model_dump()}
    )
