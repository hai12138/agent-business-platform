import json
from datetime import datetime
from typing import Annotated, Literal, Protocol
from uuid import NAMESPACE_URL, UUID, uuid5

from pydantic import Field

from .domain import (
    Blueprint,
    BusinessStatus,
    CapabilityDeclaration,
    CapabilityDeclarationV4,
    DataField,
    Definition,
    Metadata,
    OperatingConfiguration,
    PluginRuntimeConfiguration,
    Requirement,
    ResourceKind,
    Rule,
    RuntimeDefinition,
    StatusTransition,
    UiField,
    Workflow,
)


class SetMetadata(Definition):
    kind: Literal["set_metadata"] = "set_metadata"
    value: Metadata


class SetWorkflow(Definition):
    kind: Literal["set_workflow"] = "set_workflow"
    value: Workflow


class SetRuntimeDefinition(Definition):
    kind: Literal["set_runtime_definition"] = "set_runtime_definition"
    value: RuntimeDefinition


class ResourceNeed(Definition):
    kind: ResourceKind
    description: str = Field(min_length=1, max_length=1000)
    mandatory: bool = True


class DetectNeed(Definition):
    kind: Literal["detect_need"] = "detect_need"
    value: ResourceNeed


class SetDataSchema(Definition):
    kind: Literal["set_data_schema"] = "set_data_schema"
    fields: tuple[DataField, ...] = Field(max_length=200)
    ui_fields: tuple[UiField, ...] = Field(max_length=200)


class SetStatusModel(Definition):
    kind: Literal["set_status_model"] = "set_status_model"
    statuses: tuple[BusinessStatus, ...] = Field(max_length=100)
    transitions: tuple[StatusTransition, ...] = Field(max_length=300)


class SetRules(Definition):
    kind: Literal["set_rules"] = "set_rules"
    value: tuple[Rule, ...] = Field(max_length=200)


class SetCapabilities(Definition):
    kind: Literal["set_capabilities"] = "set_capabilities"
    value: tuple[CapabilityDeclaration | CapabilityDeclarationV4, ...] = Field(max_length=100)


class SetConfiguration(Definition):
    kind: Literal["set_configuration"] = "set_configuration"
    value: OperatingConfiguration


class SetPluginRuntime(Definition):
    kind: Literal["set_plugin_runtime"] = "set_plugin_runtime"
    value: PluginRuntimeConfiguration


Operation = Annotated[
    SetMetadata
    | SetWorkflow
    | SetRuntimeDefinition
    | DetectNeed
    | SetDataSchema
    | SetStatusModel
    | SetRules
    | SetConfiguration
    | SetPluginRuntime
    | SetCapabilities,
    Field(discriminator="kind"),
]


class Interview(Definition):
    statement: str = Field(min_length=1, max_length=8000)
    operations: tuple[Operation, ...] = Field(min_length=1, max_length=50)


class SectionDiff(Definition):
    section: str
    before: str
    after: str


class Proposal(Definition):
    id: UUID
    business_id: UUID
    base_revision: int
    interview: Interview
    proposed: Blueprint
    diff: tuple[SectionDiff, ...]
    actor_id: UUID
    created_at: datetime
    trace_id: UUID
    status: Literal["pending", "confirmed", "rejected"] = "pending"
    provider: Literal["deterministic"] = "deterministic"


class ProposalProvider(Protocol):
    def propose(self, blueprint: Blueprint, interview: Interview) -> Blueprint: ...


class DeterministicProposalProvider:
    """Structured interview facts only; no natural-language understanding or runtime claim."""

    def propose(self, blueprint: Blueprint, interview: Interview) -> Blueprint:
        result = blueprint.model_dump(mode="json")
        interview_needs = []
        for operation in interview.operations:
            if isinstance(operation, DetectNeed):
                interview_needs.append(operation.value)
            elif isinstance(operation, (SetDataSchema, SetStatusModel)):
                result.update(operation.model_dump(mode="json", exclude={"kind"}))
            elif isinstance(operation, SetRules):
                result["rules"] = [rule.model_dump(mode="json") for rule in operation.value]
            elif isinstance(operation, SetCapabilities):
                result["capabilities"] = [item.model_dump(mode="json") for item in operation.value]
            elif isinstance(operation, SetPluginRuntime):
                result["schema_version"] = "5"
                result["plugin_runtime"] = operation.value.model_dump(mode="json")
            else:
                result[operation.kind.removeprefix("set_")] = operation.value.model_dump(
                    mode="json"
                )
        workflow = Workflow.model_validate(result["workflow"]) if result["workflow"] else None
        requirements = [r for r in blueprint.requirements if r.origin == "business_interview"]
        previous = {r.id: r for r in blueprint.requirements}
        for need in interview_needs:
            identifier = uuid5(NAMESPACE_URL, f"interview:{need.kind}:{need.description}")
            if identifier not in {r.id for r in requirements}:
                requirements.append(
                    Requirement(
                        id=identifier,
                        kind=need.kind,
                        description=need.description,
                        mandatory=need.mandatory,
                        origin="business_interview",
                    )
                )
        # Business Roles are retired for people (Stage B5): a task handled by the applicant or
        # by people / departments / leaders (scope subjects) needs no Role binding.
        runtime = result.get("runtime_definition") or {}
        subject_handled = {
            task["node_id"]
            for task in runtime.get("human_tasks", ())
            if (task.get("assignment") or {}).get("applicant")
            or ((task.get("assignment") or {}).get("scope") or {}).get("subjects")
        }
        if workflow:
            for node in workflow.nodes:
                needs = [(ResourceKind.KNOWLEDGE, need) for need in node.knowledge_needs]
                if node.role_need and node.id not in subject_handled:
                    needs.append((ResourceKind.ROLE, node.role_need))
                if node.capability_need:
                    needs.append((ResourceKind.CAPABILITY, node.capability_need))
                for kind, description in needs:
                    identifier = uuid5(
                        NAMESPACE_URL, f"{workflow.id}:{node.id}:{kind}:{description}"
                    )
                    requirements.append(
                        previous.get(identifier)
                        or Requirement(
                            id=identifier,
                            kind=kind,
                            description=description,
                            source_node_id=node.id,
                        )
                    )
        result["requirements"] = [r.model_dump(mode="json") for r in requirements]
        identifiers = {r.id for r in requirements}
        result["bindings"] = [
            b.model_dump(mode="json") for b in blueprint.bindings if b.requirement_id in identifiers
        ]
        return Blueprint.model_validate(result)


def diff(before: Blueprint, after: Blueprint) -> tuple[SectionDiff, ...]:
    previous, current = before.model_dump(mode="json"), after.model_dump(mode="json")
    return tuple(
        SectionDiff(
            section=section,
            before=json.dumps(previous.get(section), ensure_ascii=False, sort_keys=True),
            after=json.dumps(value, ensure_ascii=False, sort_keys=True),
        )
        for section, value in current.items()
        if previous.get(section) != value
    )
