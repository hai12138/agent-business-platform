from dataclasses import dataclass
from typing import Any, Literal, Protocol
from uuid import UUID
from xml.etree import ElementTree

from agent_platform_api.dataqa.domain import relation_problems
from agent_platform_api.datasets.domain import DatasetDefinition
from agent_platform_api.datasets.relations import TargetSync

from .domain import (
    Blueprint,
    CapabilityDeclarationV4,
    Definition,
    PluginRuntimeReference,
    ResourceKind,
    ResourceReference,
    Workflow,
)
from .executable import draft_problem
from .plugin_qualification import PluginQualificationPort
from .resources import ResourceResolver


class ReadinessFact(Definition):
    key: str
    state: Literal[
        "Confirmed", "NeedsConfirmation", "MissingDependency", "Conflict", "NotApplicable", "Ready"
    ]
    detail: str
    mandatory: bool = True
    requirement_state: (
        Literal[
            "detected",
            "needs_confirmation",
            "confirmed",
            "missing_dependency",
            "bound",
            "validated",
        ]
        | None
    ) = None


class Dependency(Definition):
    kind: str
    resource_id: UUID
    version: str
    path: str


class DependencyImpact(Definition):
    business_id: UUID
    revision: int
    version_ids: tuple[UUID, ...] = ()


class Readiness(Definition):
    facts: tuple[ReadinessFact, ...]
    design_ready: bool
    test_ready: bool
    production_ready: bool = False
    evidence_origin: Literal["authoritative", "synthetic"] = "authoritative"


SUBJECT_PERSON = "subject_person"
SUBJECT_UNIT = "subject_unit"


def references(blueprint: Blueprint) -> tuple[Dependency, ...]:
    result: list[Dependency] = []
    if blueprint.kind == "data_qa":
        return ()
    requirements = {r.id: r for r in blueprint.requirements}

    def add(kind: str, ref: ResourceReference, path: str) -> None:
        result.append(
            Dependency(kind=kind, resource_id=ref.resource_id, version=ref.version, path=path)
        )

    for binding in blueprint.bindings:
        add(
            requirements[binding.requirement_id].kind,
            binding.reference,
            f"requirements/{binding.requirement_id}",
        )
    if blueprint.workflow:
        result.append(
            Dependency(
                kind="workflow",
                resource_id=blueprint.workflow.id,
                version=str(blueprint.workflow.revision),
                path="workflow",
            )
        )
        for node in blueprint.workflow.nodes:
            if node.permission_policy:
                add(ResourceKind.POLICY, node.permission_policy, f"workflow/{node.id}/permission")
    for field in blueprint.fields:
        if field.source.source:
            add(ResourceKind.DATA_SOURCE, field.source.source, f"fields/{field.id}/source")
        if field.egress_policy:
            add(ResourceKind.EGRESS, field.egress_policy, f"fields/{field.id}/egress")
    for ref in blueprint.permission_policies:
        add(ResourceKind.POLICY, ref, "permission_policies")
    for plugin in blueprint.configuration.plugins:
        add(ResourceKind.PLUGIN, plugin.plugin, "configuration/plugins")
        if plugin.credential:
            add(ResourceKind.CREDENTIAL, plugin.credential, "configuration/credentials")
    for sla in blueprint.configuration.sla:
        if sla.calendar:
            add(ResourceKind.PLUGIN, sla.calendar, f"configuration/sla/{sla.node_id}")
    for notification in blueprint.configuration.notifications:
        add(ResourceKind.CHANNEL, notification.channel, "configuration/notifications")
    for plugin_binding in blueprint.plugin_runtime.bindings if blueprint.plugin_runtime else ():
        prefix = f"plugin_runtime/{plugin_binding.id}"
        add(ResourceKind.PLUGIN, plugin_binding.manifest, prefix + "/manifest")
        add(ResourceKind.SERVICE, plugin_binding.service_identity, prefix + "/service_identity")
        if plugin_binding.calendar:
            add(ResourceKind.PLUGIN, plugin_binding.calendar, prefix + "/calendar")
        if plugin_binding.channel:
            add(ResourceKind.CHANNEL, plugin_binding.channel, prefix + "/channel")
        for parameter in plugin_binding.parameters:
            if isinstance(parameter.value, PluginRuntimeReference):
                assert parameter.resource_kind is not None
                add(
                    parameter.resource_kind,
                    parameter.value,
                    prefix + "/parameters/" + parameter.name,
                )
    subject_scopes: list[tuple[str, Any]] = [
        (f"workflow/{task.node_id}/subjects", task.assignment.scope.subjects)
        for task in (
            blueprint.runtime_definition.human_tasks if blueprint.runtime_definition else ()
        )
        if task.assignment.scope is not None
    ]
    subject_scopes += [
        (f"capabilities/{c.id}/subjects", c.authorization_requirement.any_of_subjects)
        for c in blueprint.capabilities
        if isinstance(c, CapabilityDeclarationV4)
    ]
    for path, subjects in subject_scopes:
        for subject in subjects:
            if subject.kind == "person":
                for user_id in subject.user_ids:
                    result.append(
                        Dependency(kind=SUBJECT_PERSON, resource_id=user_id, version="1", path=path)
                    )
            elif subject.kind == "org_unit":
                for unit_id in subject.unit_ids:
                    result.append(
                        Dependency(kind=SUBJECT_UNIT, resource_id=unit_id, version="1", path=path)
                    )
    for capability in blueprint.capabilities:
        if isinstance(capability, CapabilityDeclarationV4):
            for role in capability.authorization_requirement.any_of_roles:
                add(
                    ResourceKind.ROLE,
                    role,
                    f"capabilities/{capability.id}/roles/{role.resource_id}",
                )
        else:
            add(
                ResourceKind.POLICY,
                capability.authorization,
                f"capabilities/{capability.id}/permission",
            )
    return tuple(result)


def _connected_workflow(workflow: Workflow | None) -> bool:
    if workflow is None:
        return False
    root = ElementTree.fromstring(workflow.bpmn_xml)
    namespace = "{http://www.omg.org/spec/BPMN/20100524/MODEL}"
    processes = root.findall(namespace + "process")
    if len(processes) != 1:
        return False
    types = {
        "startEvent": "start",
        "endEvent": "end",
        "userTask": "human_task",
        "manualTask": "human_task",
        "serviceTask": "capability",
        "sendTask": "capability",
        "receiveTask": "capability",
        "exclusiveGateway": "gateway",
        "parallelGateway": "gateway",
        "inclusiveGateway": "gateway",
        "intermediateCatchEvent": "timer",
    }
    nodes = {
        e.attrib.get("id"): types[e.tag.removeprefix(namespace)]
        for e in processes[0]
        if e.tag.removeprefix(namespace) in types
    }
    if nodes != {n.id: n.kind for n in workflow.nodes}:
        return False
    starts = {identifier for identifier, kind in nodes.items() if kind == "start"}
    ends = {identifier for identifier, kind in nodes.items() if kind == "end"}
    if not starts or not ends or None in nodes:
        return False
    edges = [
        (e.attrib.get("sourceRef"), e.attrib.get("targetRef"))
        for e in processes[0].findall(namespace + "sequenceFlow")
    ]
    if any(source not in nodes or target not in nodes for source, target in edges):
        return False

    def reachable(initial: set[str | None], reverse: bool) -> set[str | None]:
        seen = set(initial)
        pending = list(initial)
        while pending:
            current = pending.pop()
            for source, target in edges:
                source, target = (target, source) if reverse else (source, target)
                if source == current and target not in seen:
                    seen.add(target)
                    pending.append(target)
        return seen

    return set(nodes) <= reachable(starts, False) & reachable(ends, True)


@dataclass(frozen=True)
class DatasetState:
    """What a 问数 model needs to know about one referenced dataset revision."""

    confirmed: bool
    synced_type: bool
    definition: DatasetDefinition | None
    sync: TargetSync | None
    live: bool = False


class DataQaFacts(Protocol):
    def dataset(self, dataset_id: UUID, revision: int) -> DatasetState | None: ...


def evaluate_data_qa(blueprint: Blueprint, port: DataQaFacts | None) -> Readiness:
    """Readiness of a 问数 model: no workflow, no TEST deployment."""
    model = blueprint.data_qa
    assert model is not None
    states = {
        d.alias: (port.dataset(d.dataset_id, d.revision) if port is not None else None)
        for d in model.datasets
    }
    facts: list[ReadinessFact] = []

    def add(key: str, ready: bool, detail: str, mandatory: bool = True) -> None:
        facts.append(
            ReadinessFact(
                key=key,
                state="Confirmed" if ready else "NeedsConfirmation",
                detail=detail,
                mandatory=mandatory,
            )
        )

    add(
        "data_qa/datasets",
        bool(states)
        and all(
            s is not None and s.confirmed and (s.synced_type or s.live) for s in states.values()
        ),
        "Referenced datasets have the pinned confirmed revision and are synced or live datasets",
    )
    add(
        "data_qa/sync",
        all(s is not None and s.sync is not None for s in states.values()),
        "Synced datasets have a completed sync with a key check; live ones a structure read",
    )
    add(
        "data_qa/keys",
        all(
            s is not None and s.sync is not None and s.sync.duplicates == 0 for s in states.values()
        ),
        "Latest sync of every referenced dataset has unique keys",
    )
    add("data_qa/metrics", bool(model.metrics), "At least one metric")
    definitions = {a: s.definition for a, s in states.items() if s is not None and s.definition}
    syncs = {a: (s.sync if s is not None else None) for a, s in states.items()}
    relations_ok = len(definitions) == len(states) and not relation_problems(
        model, definitions, syncs
    )
    add(
        "data_qa/relations",
        relations_ok,
        "Relations target primary keys that are unique and synced",
    )
    add(
        "data_qa/accuracy_evidence",
        False,
        "Accuracy evidence is produced in a later stage and does not block freezing yet",
        mandatory=False,
    )
    ready = all(f.state == "Confirmed" for f in facts if f.mandatory)
    return Readiness(facts=tuple(facts), design_ready=ready, test_ready=ready)


def evaluate(
    blueprint: Blueprint,
    resolver: ResourceResolver,
    plugin_qualification: PluginQualificationPort | None = None,
) -> Readiness:
    if blueprint.kind == "data_qa":
        return evaluate_data_qa(blueprint, None)
    facts: list[ReadinessFact] = []
    origin: Literal["authoritative", "synthetic"] = "authoritative"

    def fact(key: str, ready: bool, detail: str) -> None:
        facts.append(
            ReadinessFact(
                key=key, state="Confirmed" if ready else "NeedsConfirmation", detail=detail
            )
        )

    fact("workflow", _connected_workflow(blueprint.workflow), "Connected, typed BPMN definition")
    if blueprint.workflow is not None and blueprint.runtime_definition is not None:
        problem = draft_problem(blueprint)
        facts.append(
            ReadinessFact(
                key="workflow/executable",
                state="Confirmed" if problem is None else "Conflict",
                detail=problem or "TEST execution rules satisfied",
            )
        )
    fact("data_schema", bool(blueprint.fields), "Stable dynamic fields")
    fact("status_model", bool(blueprint.statuses), "Independent Business Status")
    if blueprint.workflow:
        for node in blueprint.workflow.nodes:
            needs = [r for r in blueprint.requirements if r.source_node_id == node.id]
            if node.kind == "human_task":
                has_subjects = any(
                    task.node_id == node.id
                    and (
                        task.assignment.applicant is True
                        or bool(task.assignment.user_ids)
                        or (
                            task.assignment.scope is not None
                            and bool(task.assignment.scope.subjects)
                        )
                    )
                    for task in (
                        blueprint.runtime_definition.human_tasks
                        if blueprint.runtime_definition
                        else ()
                    )
                )
                fact(
                    f"node/{node.id}/role",
                    has_subjects or any(r.kind == ResourceKind.ROLE and r.confirmed for r in needs),
                    "Human task needs a Business Role requirement or an assignment subject",
                )
            if node.kind == "capability" or node.execution_mode in ("external", "hybrid"):
                fact(
                    f"node/{node.id}/capability",
                    any(r.kind == ResourceKind.CAPABILITY and r.confirmed for r in needs),
                    "Capability node needs a confirmed Enterprise Capability requirement",
                )
            for need in node.knowledge_needs:
                fact(
                    f"node/{node.id}/knowledge/{need}",
                    any(
                        r.kind == ResourceKind.KNOWLEDGE and r.description == need and r.confirmed
                        for r in needs
                    ),
                    "Knowledge need must pass analysis and human confirmation",
                )
    for field in blueprint.fields:
        if field.classification in ("Sensitive", "Restricted"):
            fact(
                f"field/{field.id}/egress",
                field.egress_policy is not None,
                "Classified data requires an explicit egress policy reference",
            )
    from agent_platform_api.runtime.fields import start_required_ids

    for field_id in sorted(start_required_ids(blueprint)):
        if any(str(f.id) == field_id and f.field_type == "file" for f in blueprint.fields):
            fact(
                f"field/{field_id}/file-start",
                False,
                "File field cannot be required at start; collect it in a human task",
            )
    for requirement in blueprint.requirements:
        if not requirement.confirmed:
            facts.append(
                ReadinessFact(
                    key=f"requirement/{requirement.id}",
                    state="NeedsConfirmation",
                    detail=requirement.description,
                    mandatory=requirement.mandatory,
                    requirement_state="needs_confirmation",
                )
            )
    design = all(f.state == "Confirmed" for f in facts if f.mandatory)
    bindings = {b.requirement_id: b for b in blueprint.bindings}
    for requirement in blueprint.requirements:
        binding = bindings.get(requirement.id)
        if not requirement.confirmed:
            continue
        resolved = (
            None
            if binding is None
            else resolver.confirm(
                requirement.kind,
                binding.reference.resource_id,
                binding.reference.version,
            ).resource
        )
        valid = resolved is not None
        existing = (
            resolver.existing(requirement.kind, binding.reference.resource_id).resource
            if binding and resolved is None
            else None
        )
        conflict = bool(existing and binding and existing.version != binding.reference.version)
        if existing and existing.evidence_origin == "synthetic":
            origin = "synthetic"
        if resolved:
            if resolved.evidence_origin == "synthetic":
                origin = "synthetic"
            if requirement.kind in (ResourceKind.KNOWLEDGE, ResourceKind.CAPABILITY):
                valid = (
                    resolved.published and resolved.validity_verified and resolved.access_verified
                )
            if requirement.kind == ResourceKind.KNOWLEDGE:
                valid = valid and requirement.description in resolved.coverage
        facts.append(
            ReadinessFact(
                key=f"requirement/{requirement.id}",
                state="Ready"
                if valid
                else (
                    "Conflict"
                    if conflict
                    else "MissingDependency"
                    if resolved is None
                    else "NeedsConfirmation"
                ),
                detail=requirement.description,
                mandatory=requirement.mandatory,
                requirement_state="validated"
                if valid
                else ("missing_dependency" if resolved is None else "bound"),
            )
        )
    for dep in references(blueprint):
        if dep.kind == "workflow" or dep.path.startswith("requirements/"):
            continue
        if dep.kind in (SUBJECT_PERSON, SUBJECT_UNIT):
            facts.append(
                ReadinessFact(
                    key=f"{dep.path}/{dep.resource_id}",
                    state="Ready",
                    detail="Subject reference (current people and units apply at run time)",
                )
            )
            continue
        resource = resolver.confirm(ResourceKind(dep.kind), dep.resource_id, dep.version).resource
        if resource and resource.evidence_origin == "synthetic":
            origin = "synthetic"
        facts.append(
            ReadinessFact(
                key=dep.path,
                state="Ready" if resource else "MissingDependency",
                detail=f"Exact {dep.kind} version reference",
            )
        )
    if not blueprint.requirements:
        facts.append(
            ReadinessFact(
                key="requirements",
                state="NotApplicable",
                detail="No modeled resource requirement",
                mandatory=False,
            )
        )
    test = design and all(
        f.state in ("Confirmed", "Ready", "NotApplicable") for f in facts if f.mandatory
    )
    if blueprint.schema_version in ("3", "4", "5") and blueprint.runtime_definition:
        for declaration in blueprint.runtime_definition.capability_nodes or ():
            resource = resolver.confirm(
                ResourceKind.CAPABILITY,
                declaration.capability.capability_id,
                str(declaration.capability.version),
            ).resource
            machine = resolver.existing(
                ResourceKind.SERVICE, declaration.service_identity_id
            ).resource
            valid = bool(
                resource
                and resource.published
                and resource.validity_verified
                and resource.access_verified
                and resource.contract_digest == declaration.contract.digest()
                and machine
                and machine.usable
                and machine.evidence_origin == "authoritative"
            )
            facts.append(
                ReadinessFact(
                    key=f"runtime/{declaration.node_id}/capability",
                    state="Ready" if valid else "MissingDependency",
                    detail="Exact tested published contract and current real Service Identity",
                )
            )
            test = test and valid
        for query in blueprint.runtime_definition.capability_queries or ():
            resource = resolver.confirm(
                ResourceKind.CAPABILITY,
                query.capability.capability_id,
                str(query.capability.version),
            ).resource
            machine = resolver.existing(ResourceKind.SERVICE, query.service_identity_id).resource
            declaration = next(
                (c for c in blueprint.capabilities if c.id == query.declaration_id), None
            )
            exact = (str(query.capability.capability_id), str(query.capability.version))
            bound = declaration is not None and any(
                b.requirement_id in declaration.capability_requirement_ids
                and (str(b.reference.resource_id), b.reference.version) == exact
                for b in blueprint.bindings
            )
            valid = bool(
                bound
                and resource
                and resource.published
                and resource.validity_verified
                and resource.access_verified
                and resource.contract_digest == query.contract.digest()
                and machine
                and machine.usable
                and machine.evidence_origin == "authoritative"
            )
            facts.append(
                ReadinessFact(
                    key=f"runtime/query/{query.declaration_id}/capability",
                    state="Ready" if valid else "MissingDependency",
                    detail="Exact tested published contract and current real Service Identity",
                )
            )
            test = test and valid
        for action in blueprint.runtime_definition.capability_actions or ():
            resource = resolver.confirm(
                ResourceKind.CAPABILITY,
                action.capability.capability_id,
                str(action.capability.version),
            ).resource
            machine = resolver.existing(ResourceKind.SERVICE, action.service_identity_id).resource
            action_declaration = next(
                (c for c in blueprint.capabilities if c.id == action.declaration_id), None
            )
            exact = (str(action.capability.capability_id), str(action.capability.version))
            bound_action = action_declaration is not None and any(
                b.requirement_id in action_declaration.capability_requirement_ids
                and (str(b.reference.resource_id), b.reference.version) == exact
                for b in blueprint.bindings
            )
            valid = bool(
                bound_action
                and resource
                and resource.published
                and resource.validity_verified
                and resource.access_verified
                and resource.contract_digest == action.contract.digest()
                and machine
                and machine.usable
                and machine.evidence_origin == "authoritative"
            )
            facts.append(
                ReadinessFact(
                    key=f"runtime/action/{action.declaration_id}/capability",
                    state="Ready" if valid else "MissingDependency",
                    detail="Exact tested published contract and current real Service Identity",
                )
            )
            test = test and valid
    if blueprint.schema_version == "5":
        qualification = (
            () if plugin_qualification is None else plugin_qualification.facts(blueprint)
        )
        qualified = bool(qualification) and all(f.qualified for f in qualification)
        facts.extend(
            ReadinessFact(
                key=f.key, state="Ready" if f.qualified else "MissingDependency", detail=f.detail
            )
            for f in qualification
        )
        facts.append(
            ReadinessFact(
                key="plugin_runtime/qualification",
                state="Ready" if qualified else "MissingDependency",
                detail="Installed exact plugin profile qualified"
                if qualified
                else "Required plugin mechanism or exact dependencies remain unqualified",
            )
        )
        test = test and qualified
    facts.append(
        ReadinessFact(
            key="production_evidence",
            state="NeedsConfirmation",
            detail="Testing and production approval are outside S2",
            mandatory=False,
        )
    )
    return Readiness(
        facts=tuple(facts), design_ready=design, test_ready=test, evidence_origin=origin
    )
