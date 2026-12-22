from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal, Self
from uuid import UUID
from xml.etree import ElementTree

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints, model_validator

from agent_platform_api.authorization.domain import DataScope
from agent_platform_api.capability.contracts import CapabilityContract, CapabilityReference
from agent_platform_api.capability.mapping import MappingDefinition
from agent_platform_api.dataqa.domain import DataQaModel


class Definition(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, allow_inf_nan=False, str_strip_whitespace=True
    )


class ResourceKind(StrEnum):
    ROLE = "business_role"
    DATA_SOURCE = "data_source"
    CAPABILITY = "enterprise_capability"
    MODEL = "model"
    CREDENTIAL = "credential"
    SERVICE = "service_identity"
    KNOWLEDGE = "knowledge_asset"
    PLUGIN = "plugin"
    CHANNEL = "channel"
    POLICY = "business_permission_policy"
    EGRESS = "data_egress_policy"


class Requirement(Definition):
    id: UUID
    kind: ResourceKind
    description: str = Field(min_length=1, max_length=1000)
    source_node_id: str | None = None
    origin: Literal["blueprint_analysis", "business_interview"] = "blueprint_analysis"
    mandatory: bool = True
    confirmed: bool = False


class Metadata(Definition):
    name: str = Field(min_length=1, max_length=160)
    purpose: str = Field(min_length=1, max_length=4000)


class ResourceReference(Definition):
    resource_id: UUID
    version: str = Field(min_length=1, max_length=200)


class PluginRuntimeReference(ResourceReference):
    @model_validator(mode="after")
    def immutable_identity(self) -> Self:
        if self.version.casefold() in ("latest", "current", "default", "*"):
            raise ValueError("immutable_plugin_dependency_required")
        return self


class PluginManifestReference(PluginRuntimeReference):
    @model_validator(mode="after")
    def published_revision(self) -> Self:
        if (
            not self.version.isascii()
            or not self.version.isdecimal()
            or not 1 <= int(self.version) <= 1000000000
            or str(int(self.version)) != self.version
        ):
            raise ValueError("exact_published_manifest_revision_required")
        return self


class PluginRuntimeParameter(Definition):
    name: str = Field(pattern=r"^[a-z][a-z0-9_]{0,39}$")
    value: (
        StrictBool
        | Annotated[int, Field(strict=True, ge=0, le=31536000)]
        | Annotated[str, StringConstraints(strict=True, max_length=2000, strip_whitespace=False)]
        | PluginRuntimeReference
    )
    resource_kind: ResourceKind | None = None

    @model_validator(mode="after")
    def reference_secrets(self) -> Self:
        if not isinstance(self.value, PluginRuntimeReference) and any(
            word in self.name for word in ("password", "secret", "token", "api_key")
        ):
            raise ValueError("inline_plugin_secret_forbidden")
        if isinstance(self.value, PluginRuntimeReference) != (self.resource_kind is not None):
            raise ValueError("plugin_parameter_resource_kind_required_only_for_reference")
        return self


class PluginRuntimeBinding(Definition):
    id: UUID
    manifest: PluginManifestReference
    mechanism: Literal["sla", "calendar", "trigger", "notification"]
    service_identity: PluginRuntimeReference
    node_id: str | None = Field(default=None, min_length=1, max_length=160)
    calendar: PluginRuntimeReference | None = None
    channel: PluginRuntimeReference | None = None
    parameters: tuple[PluginRuntimeParameter, ...] = Field(default=(), max_length=50)

    @model_validator(mode="after")
    def unique_parameters(self) -> Self:
        if len({p.name for p in self.parameters}) != len(self.parameters):
            raise ValueError("duplicate_plugin_runtime_parameter")
        return self


class PluginRuntimeConfiguration(Definition):
    bindings: tuple[PluginRuntimeBinding, ...] = Field(default=(), max_length=50)

    @model_validator(mode="after")
    def unique_bindings(self) -> Self:
        if len({b.id for b in self.bindings}) != len(self.bindings):
            raise ValueError("duplicate_plugin_runtime_binding")
        return self


class ResourceBinding(Definition):
    requirement_id: UUID
    reference: ResourceReference
    confirmed_by: UUID
    confirmed_at: datetime


class SourceAuthority(Definition):
    kind: Literal["PlatformOwned", "ExternalReference", "Snapshot", "ControlledSync"]
    source: ResourceReference | None = None
    external_key: str | None = Field(default=None, max_length=300)
    sync_direction: Literal["inbound", "outbound"] | None = None

    @model_validator(mode="after")
    def one_authority(self) -> Self:
        if self.kind == "PlatformOwned":
            if self.source or self.external_key or self.sync_direction:
                raise ValueError("platform owned fields cannot have a second authority")
        elif self.source is None or not self.external_key:
            raise ValueError("external source requires an exact reference and external key")
        if (self.kind == "ControlledSync") != (self.sync_direction is not None):
            raise ValueError("controlled sync requires exactly one direction")
        return self


class FieldReference(Definition):
    """A value that must be an active record of a data table (CR-DATA-SPACES-20261221)."""

    table_id: UUID
    field: str = Field(pattern=r"^f[1-9][0-9]{0,2}$")


class FieldValidation(Definition):
    minimum: float | None = None
    maximum: float | None = None
    min_length: int | None = Field(default=None, ge=0, le=100000)
    max_length: int | None = Field(default=None, ge=0, le=100000)
    choices: tuple[str, ...] = ()
    reference: FieldReference | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def ordered_bounds(self) -> Self:
        for lower, upper in ((self.minimum, self.maximum), (self.min_length, self.max_length)):
            if lower is not None and upper is not None and lower > upper:
                raise ValueError("validation bounds are reversed")
        return self


class DataField(Definition):
    id: UUID
    name: str = Field(min_length=1, max_length=160)
    code: str | None = Field(
        default=None, min_length=1, max_length=100, pattern="^[A-Za-z][A-Za-z0-9_]*$"
    )
    field_type: Literal[
        "text", "integer", "decimal", "boolean", "date", "datetime", "choice", "file"
    ]
    required: bool = False
    validation: FieldValidation = Field(default_factory=FieldValidation)
    classification: Literal["Public", "Internal", "Sensitive", "Restricted"] = "Internal"
    source: SourceAuthority
    egress_policy: ResourceReference | None = None


class UiField(Definition):
    field_id: UUID
    label: str = Field(min_length=1, max_length=160)
    section: str = Field(default="details", max_length=100)
    order: int = Field(default=0, ge=0)
    visible: bool = True
    editable: bool = True
    node_ids: tuple[str, ...] = Field(default=(), max_length=300)
    # Only the named nodes may see the field; later nodes otherwise see earlier content read-only.
    restricted: bool = Field(default=False, exclude_if=lambda value: not value)

    @model_validator(mode="after")
    def restriction_names_nodes(self) -> Self:
        if self.restricted and not self.node_ids:
            raise ValueError("restricted_field_requires_nodes")
        return self


class Condition(Definition):
    field_id: UUID
    operator: Literal["eq", "ne", "gt", "gte", "lt", "lte", "in", "present"]
    value: str | int | float | bool | tuple[str, ...] | None = None

    @model_validator(mode="after")
    def operator_value(self) -> Self:
        if self.operator == "present":
            valid = self.value is None
        elif self.operator == "in":
            valid = isinstance(self.value, tuple) and bool(self.value)
        else:
            valid = self.value is not None and not isinstance(self.value, tuple)
        if not valid:
            raise ValueError("condition value does not match operator")
        return self


class Rule(Definition):
    id: UUID
    name: str = Field(min_length=1, max_length=160)
    group: str = Field(min_length=1, max_length=100)
    revision: int = Field(default=1, ge=1)
    match: Literal["all", "any"] = "all"
    conditions: tuple[Condition, ...] = Field(min_length=1, max_length=100)
    decision: str = Field(min_length=1, max_length=160)


class BusinessStatus(Definition):
    id: UUID
    code: str = Field(min_length=1, max_length=80, pattern="^[a-z][a-z0-9_]*$")
    label: str = Field(min_length=1, max_length=160)
    initial: bool = False
    terminal: bool = False
    display_tone: Literal["neutral", "info", "success", "warning", "danger"] = "neutral"


class StatusTransition(Definition):
    from_id: UUID
    to_id: UUID
    workflow_node_id: str | None = None
    rule_id: UUID | None = None


class WorkflowNode(Definition):
    id: str = Field(min_length=1, max_length=160)
    name: str = Field(min_length=1, max_length=160)
    kind: Literal["start", "end", "human_task", "capability", "gateway", "timer"]
    timer_duration_seconds: int | None = Field(
        default=None, gt=0, le=315360000, strict=True, exclude_if=lambda value: value is None
    )
    role_requirement_id: UUID | None = None
    capability_requirement_id: UUID | None = None
    permission_policy: ResourceReference | None = None
    knowledge_needs: tuple[str, ...] = Field(default=(), max_length=50)
    role_need: str | None = Field(default=None, min_length=1, max_length=1000)
    capability_need: str | None = Field(default=None, min_length=1, max_length=1000)
    execution_mode: Literal["internal", "external", "hybrid"] = "internal"
    precondition_rule_id: UUID | None = None


class Workflow(Definition):
    id: UUID
    revision: int = Field(ge=1)
    bpmn_xml: str = Field(min_length=1, max_length=500000)
    nodes: tuple[WorkflowNode, ...] = Field(default=(), max_length=300)

    @model_validator(mode="after")
    def modeling_artifact_only(self) -> Self:
        upper = self.bpmn_xml.upper()
        if "<!DOCTYPE" in upper or "<!ENTITY" in upper:
            raise ValueError("external XML declarations are prohibited")
        try:
            root = ElementTree.fromstring(self.bpmn_xml)
        except ElementTree.ParseError as error:
            raise ValueError("invalid BPMN XML") from error
        elements = tuple(root.iter())
        if any(element.tag.rsplit("}", 1)[-1] in ("scriptTask", "script") for element in elements):
            raise ValueError("executable script artifacts are prohibited")
        if root.tag != "{http://www.omg.org/spec/BPMN/20100524/MODEL}definitions":
            raise ValueError("BPMN definitions namespace required")
        xml_ids = [e.attrib["id"] for e in elements if "id" in e.attrib]
        if len(xml_ids) != len(set(xml_ids)):
            raise ValueError("duplicate BPMN identifier")
        if any(node.id not in xml_ids for node in self.nodes):
            raise ValueError("unknown workflow node")
        if len({node.id for node in self.nodes}) != len(self.nodes):
            raise ValueError("duplicate semantic node")
        return self


class Setting(Definition):
    name: str = Field(min_length=1, max_length=80)
    value: str | int | float | bool

    @model_validator(mode="after")
    def no_inline_credentials(self) -> Self:
        if any(word in self.name.lower() for word in ("password", "secret", "token", "api_key")):
            raise ValueError("use a credential resource reference, never inline credentials")
        if isinstance(self.value, str) and len(self.value) > 2000:
            raise ValueError("configuration value too large")
        return self


class PluginConfiguration(Definition):
    plugin: ResourceReference
    settings: tuple[Setting, ...] = Field(default=(), max_length=50)
    credential: ResourceReference | None = None


class Trigger(Definition):
    kind: Literal["manual", "event", "schedule"]
    name: str = Field(min_length=1, max_length=160)
    event_name: str | None = Field(default=None, max_length=160)
    schedule: str | None = Field(default=None, max_length=160)
    timezone: str = Field(default="UTC", min_length=1, max_length=80)

    @model_validator(mode="after")
    def typed_configuration(self) -> Self:
        if (self.kind == "event") != (self.event_name is not None):
            raise ValueError("event trigger requires an event name only")
        if (self.kind == "schedule") != (self.schedule is not None):
            raise ValueError("scheduled trigger requires a schedule only")
        return self


class SlaConfiguration(Definition):
    node_id: str
    deadline_minutes: int = Field(gt=0, le=5256000)
    calendar: ResourceReference | None = None


class NotificationConfiguration(Definition):
    event_name: str = Field(min_length=1, max_length=160)
    channel: ResourceReference
    message: str = Field(min_length=1, max_length=2000)


class Metric(Definition):
    id: UUID
    name: str = Field(min_length=1, max_length=160)
    aggregate: Literal["count", "sum", "average", "minimum", "maximum"]
    field_id: UUID | None = None


class View(Definition):
    id: UUID
    name: str = Field(min_length=1, max_length=160)
    field_ids: tuple[UUID, ...] = Field(max_length=200)
    status_ids: tuple[UUID, ...] = Field(default=(), max_length=100)


class OperatingConfiguration(Definition):
    plugins: tuple[PluginConfiguration, ...] = Field(default=(), max_length=50)
    triggers: tuple[Trigger, ...] = Field(default=(), max_length=50)
    sla: tuple[SlaConfiguration, ...] = Field(default=(), max_length=100)
    notifications: tuple[NotificationConfiguration, ...] = Field(default=(), max_length=50)
    metrics: tuple[Metric, ...] = Field(default=(), max_length=100)
    views: tuple[View, ...] = Field(default=(), max_length=100)


class CapabilityDeclaration(Definition):
    id: UUID
    version: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=160)
    kind: Literal["Query", "Action"]
    input_fields: tuple[UUID, ...] = ()
    output_fields: tuple[UUID, ...] = ()
    semantics: str = Field(min_length=1, max_length=2000)
    side_effects: str = Field(min_length=1, max_length=2000)
    authorization: ResourceReference
    intent: Literal["sync", "async"]
    capability_requirement_ids: tuple[UUID, ...] = ()


class SubjectPerson(Definition):
    kind: Literal["person"]
    user_ids: tuple[UUID, ...] = Field(min_length=1, max_length=50)


class SubjectOrgUnit(Definition):
    kind: Literal["org_unit"]
    unit_ids: tuple[UUID, ...] = Field(min_length=1, max_length=50)
    include_descendants: bool


class SubjectUnitLeader(Definition):
    """Leader of the applicant's (or previous handler's) primary unit, `levels` ancestors up."""

    kind: Literal["unit_leader"]
    of: Literal["applicant", "previous_handler"]
    levels: int = Field(default=0, ge=0, le=3, strict=True)


Subject = Annotated[SubjectPerson | SubjectOrgUnit | SubjectUnitLeader, Field(discriminator="kind")]


def _unique_subjects(
    subjects: tuple[SubjectPerson | SubjectOrgUnit | SubjectUnitLeader, ...],
) -> None:
    for subject in subjects:
        values = (
            subject.user_ids
            if isinstance(subject, SubjectPerson)
            else subject.unit_ids
            if isinstance(subject, SubjectOrgUnit)
            else ()
        )
        if len(values) != len(set(values)):
            raise ValueError("duplicate subject reference")


class HumanScope(Definition):
    role_ids: tuple[UUID, ...] = Field(
        default=(), max_length=100, exclude_if=lambda value: not value
    )
    organization_unit_ids: tuple[UUID, ...] = Field(default=(), max_length=100)
    subjects: tuple[Subject, ...] = Field(
        default=(), max_length=50, exclude_if=lambda value: not value
    )

    @model_validator(mode="after")
    def unique_references(self) -> Self:
        for values in (self.role_ids, self.organization_unit_ids):
            if len(values) != len(set(values)):
                raise ValueError("duplicate Human scope reference")
        if not self.role_ids and not self.subjects:
            raise ValueError("Human scope requires a role or a subject")
        if self.subjects and self.organization_unit_ids:
            raise ValueError("subjects carry their own units")
        _unique_subjects(self.subjects)
        return self


class AssignmentSelection(Definition):
    rule_id: UUID
    user_id: UUID


class TaskAssignment(Definition):
    mode: Literal["designated", "rule_based", "pool", "multi_person", "any_one"]
    user_ids: tuple[UUID, ...] = Field(max_length=100)
    applicant: Literal[True] | None = Field(default=None, exclude_if=lambda value: value is None)
    scope: HumanScope | None = Field(default=None, exclude_if=lambda value: value is None)
    selections: tuple[AssignmentSelection, ...] | None = Field(
        default=None, min_length=1, max_length=100, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def explicit_selection(self) -> Self:
        if len(self.user_ids) != len(set(self.user_ids)):
            raise ValueError("duplicate assignment user")
        if self.applicant and (self.mode != "designated" or self.user_ids):
            raise ValueError("applicant selection requires designated mode without fixed users")
        if self.mode == "designated" and not self.applicant and len(self.user_ids) != 1:
            raise ValueError("designated assignment requires exactly one Human")
        if self.mode in ("multi_person", "any_one") and not self.user_ids:
            raise ValueError("participant assignment requires explicit Humans")
        if self.mode in ("pool", "rule_based") and self.user_ids:
            raise ValueError("selected assignment cannot mix fixed participants")
        if (self.mode == "pool") != (self.scope is not None):
            raise ValueError("pool assignment requires exactly one declared scope")
        if (self.mode == "rule_based") != (self.selections is not None):
            raise ValueError("rule assignment requires explicit ordered selections")
        if self.selections and len({s.rule_id for s in self.selections}) != len(self.selections):
            raise ValueError("duplicate assignment rule")
        return self


TaskActionName = Literal[
    "complete",
    "submit",
    "approve",
    "reject",
    "return",
    "claim",
    "release",
    "transfer",
    "delegate",
    "add_participant",
    "withdraw",
    "cancel",
]
TaskActor = Literal["assignee", "applicant", "candidate", "delegate", "participant"]


class CapabilityAuthorizationRequirement(Definition):
    """Immutable modeling constraint, never a persisted execution grant."""

    resource_type: Literal["business_capability"]
    action: Literal["query", "action"]
    any_of_roles: tuple[ResourceReference, ...] = Field(
        default=(), max_length=100, exclude_if=lambda value: not value
    )
    any_of_subjects: tuple[SubjectPerson | SubjectOrgUnit, ...] = Field(
        default=(), max_length=50, exclude_if=lambda value: not value
    )
    scope: DataScope
    resource_ids: tuple[UUID, ...] = Field(default=(), max_length=200)
    workflow_operation: Literal["start"] | TaskActionName | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def explicit_constraints(self) -> Self:
        if len({role.resource_id for role in self.any_of_roles}) != len(self.any_of_roles):
            raise ValueError("duplicate required role")
        _unique_subjects(self.any_of_subjects)
        if len(set(self.resource_ids)) != len(self.resource_ids):
            raise ValueError("duplicate resource constraint")
        if (self.scope is DataScope.EXPLICIT_RESOURCES) != bool(self.resource_ids):
            raise ValueError("explicit resources require exact nonempty resource IDs only")
        if (self.action == "action") != (self.workflow_operation is not None):
            raise ValueError("Action requires an explicit workflow operation; Query forbids it")
        return self


class CapabilityDeclarationV4(Definition):
    id: UUID
    version: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=160)
    kind: Literal["Query", "Action"]
    input_fields: tuple[UUID, ...] = ()
    output_fields: tuple[UUID, ...] = ()
    semantics: str = Field(min_length=1, max_length=2000)
    side_effects: str = Field(min_length=1, max_length=2000)
    authorization_requirement: CapabilityAuthorizationRequirement
    intent: Literal["sync", "async"]
    capability_requirement_ids: tuple[UUID, ...] = ()

    @model_validator(mode="after")
    def matching_action(self) -> Self:
        if self.kind.lower() != self.authorization_requirement.action:
            raise ValueError("capability kind and required action must match")
        return self


class TaskActionDefinition(Definition):
    action: TaskActionName
    actor: TaskActor
    outcome: str | None = Field(default=None, min_length=1, max_length=100)
    target_node_id: str | None = Field(default=None, min_length=1, max_length=160)
    confirmation: Literal[True] = True
    additional_actors: tuple[TaskActor, ...] | None = Field(
        default=None, max_length=4, exclude_if=lambda value: value is None
    )
    target_scope: HumanScope | None = Field(default=None, exclude_if=lambda value: value is None)
    placement: Literal["before", "after", "parallel"] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    rule_id: UUID | None = Field(default=None, exclude_if=lambda value: value is None)

    @property
    def actors(self) -> tuple[TaskActor, ...]:
        return (self.actor, *(self.additional_actors or ()))

    @model_validator(mode="after")
    def explicit_outcome(self) -> Self:
        if len(set(self.actors)) != len(self.actors):
            raise ValueError("duplicate task actor")
        if self.action in ("complete", "submit", "approve", "reject", "return"):
            if not self.outcome:
                raise ValueError("task completion requires an explicit outcome")
        return self


class NotifyApplicant(Definition):
    kind: Literal["applicant"]


class NotifyApplicantUnitLeader(Definition):
    kind: Literal["applicant_unit_leader"]


class NotifyParticipants(Definition):
    kind: Literal["participants"]


class NotifyNodeHandlers(Definition):
    kind: Literal["node_handlers"]
    node_ids: tuple[str, ...] = Field(min_length=1, max_length=50)


class NotifyPersons(Definition):
    kind: Literal["person"]
    user_ids: tuple[UUID, ...] = Field(min_length=1, max_length=50)


class NotifyOrgUnits(Definition):
    kind: Literal["org_unit"]
    unit_ids: tuple[UUID, ...] = Field(min_length=1, max_length=50)
    include_descendants: bool


NotificationRecipient = Annotated[
    NotifyApplicant
    | NotifyApplicantUnitLeader
    | NotifyParticipants
    | NotifyNodeHandlers
    | NotifyPersons
    | NotifyOrgUnits,
    Field(discriminator="kind"),
]


class NodeCompletionNotification(Definition):
    enabled: bool
    recipients: tuple[NotificationRecipient, ...] = Field(min_length=1, max_length=20)


TIME_LIMIT_UNIT_SECONDS = {"minute": 60, "hour": 3600, "day": 86400, "week": 604800}


class TimeLimit(Definition):
    amount: int = Field(ge=1, le=9999, strict=True)
    unit: Literal["minute", "hour", "day", "week"]

    @property
    def seconds(self) -> int:
        return self.amount * TIME_LIMIT_UNIT_SECONDS[self.unit]


class HumanTaskDefinition(Definition):
    node_id: str = Field(min_length=1, max_length=160)
    assignment: TaskAssignment
    actions: tuple[TaskActionDefinition, ...] = Field(
        min_length=1,
        max_length=12,
        description=(
            "Each action name may appear at most once in one task. Express approve and reject as"
            " the two actions approve and reject; never repeat the same action to model different"
            " outcomes."
        ),
    )
    forbid_self_approval: bool
    editable_field_ids: tuple[UUID, ...] = Field(default=(), max_length=200)
    completion_notification: NodeCompletionNotification | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    time_limit: TimeLimit | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def unique_actions(self) -> Self:
        if len({action.action for action in self.actions}) != len(self.actions):
            raise ValueError("duplicate task action")
        return self


class RuntimeStatusMapping(StatusTransition):
    event: Literal[
        "instance.started",
        "task.created",
        "task.assigned",
        "task.claimed",
        "task.action_executed",
        "task.completed",
        "timer.fired",
        "instance.completed",
        "instance.failed",
        "intervention.required",
    ]
    outcome: str | None = Field(default=None, min_length=1, max_length=100)


class CapabilityNodeDefinition(Definition):
    node_id: str = Field(min_length=1, max_length=160)
    capability: CapabilityReference
    contract: CapabilityContract
    service_identity_id: UUID
    input_mapping: MappingDefinition | None
    result_mapping: MappingDefinition | None


class CapabilityQueryRows(Definition):
    source: tuple[str | int, ...] = Field(min_length=1, max_length=12)
    item_mapping: MappingDefinition
    max_rows: int = Field(ge=1, le=20, strict=True)


class CapabilityQueryBinding(Definition):
    """Agent-visible external read: a Query declaration bound to one exact Query capability."""

    declaration_id: UUID
    capability: CapabilityReference
    contract: CapabilityContract
    service_identity_id: UUID
    input_mapping: MappingDefinition | None = None
    result_mapping: MappingDefinition | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    rows: CapabilityQueryRows | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def read_only_single_shape(self) -> Self:
        contract = self.contract
        if (
            contract.kind != "Query"
            or contract.side_effect != "none"
            or contract.intent != "sync"
            or contract.environment != "TEST"
        ):
            raise ValueError("external query requires a TEST synchronous read-only Query")
        if (self.result_mapping is None) == (self.rows is None):
            raise ValueError("exactly one of result_mapping or rows is required")
        return self


class CapabilityActionBinding(Definition):
    """Agent-offered external write: an Action declaration bound to one exact Action capability."""

    declaration_id: UUID
    capability: CapabilityReference
    contract: CapabilityContract
    service_identity_id: UUID
    input_mapping: MappingDefinition | None = None

    @model_validator(mode="after")
    def verified_synchronous_write(self) -> Self:
        contract = self.contract
        if (
            contract.kind != "Action"
            or contract.side_effect != "external_write"
            or contract.intent != "sync"
            or contract.environment != "TEST"
            or contract.idempotency == "none"
            or contract.verification is None
            or contract.verification.query is None
        ):
            raise ValueError(
                "external action requires a TEST synchronous idempotent Action with a "
                "verification Query"
            )
        return self


class RuntimeDefinition(Definition):
    human_tasks: tuple[HumanTaskDefinition, ...] = Field(default=(), max_length=300)
    status_mappings: tuple[RuntimeStatusMapping, ...] = Field(default=(), max_length=300)
    capability_nodes: tuple[CapabilityNodeDefinition, ...] | None = Field(
        default=None, max_length=300, exclude_if=lambda value: value is None
    )
    capability_queries: tuple[CapabilityQueryBinding, ...] | None = Field(
        default=None, max_length=100, exclude_if=lambda value: value is None
    )
    capability_actions: tuple[CapabilityActionBinding, ...] | None = Field(
        default=None, max_length=100, exclude_if=lambda value: value is None
    )
    process_time_limit: TimeLimit | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


class Blueprint(Definition):
    schema_version: str = Field(default="1", pattern="^[12345]$")
    metadata: Metadata
    requirements: tuple[Requirement, ...] = Field(default=(), max_length=300)
    bindings: tuple[ResourceBinding, ...] = Field(default=(), max_length=300)
    fields: tuple[DataField, ...] = Field(default=(), max_length=200)
    ui_fields: tuple[UiField, ...] = Field(default=(), max_length=200)
    workflow: Workflow | None = None
    rules: tuple[Rule, ...] = Field(default=(), max_length=200)
    statuses: tuple[BusinessStatus, ...] = Field(default=(), max_length=100)
    transitions: tuple[StatusTransition, ...] = Field(default=(), max_length=300)
    configuration: OperatingConfiguration = Field(default_factory=OperatingConfiguration)
    capabilities: tuple[CapabilityDeclaration | CapabilityDeclarationV4, ...] = Field(
        default=(), max_length=100
    )
    permission_policies: tuple[ResourceReference, ...] = Field(default=(), max_length=100)
    runtime_definition: RuntimeDefinition | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    plugin_runtime: PluginRuntimeConfiguration | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    kind: Literal["process", "data_qa"] = Field(
        default="process", exclude_if=lambda value: value == "process"
    )
    data_qa: DataQaModel | None = Field(default=None, exclude_if=lambda value: value is None)
    # 摘要: up to three fields that identify an application in lists and reminders.
    summary_field_ids: tuple[UUID, ...] = Field(
        default=(), max_length=3, exclude_if=lambda value: not value
    )

    @model_validator(mode="after")
    def summary_fields_exist(self) -> Self:
        known = {field.id for field in self.fields}
        if len(set(self.summary_field_ids)) != len(self.summary_field_ids) or not set(
            self.summary_field_ids
        ) <= known:
            raise ValueError("summary_fields_must_reference_distinct_existing_fields")
        return self

    @model_validator(mode="after")
    def data_qa_is_workflow_free(self) -> Self:
        if self.kind == "process":
            if self.data_qa is not None:
                raise ValueError("data_qa_content_requires_data_qa_kind")
            return self
        if self.data_qa is None:
            raise ValueError("data_qa_content_required")
        if self.schema_version != "1":
            raise ValueError("data_qa_requires_schema_version_1")
        if (
            self.workflow is not None
            or self.runtime_definition is not None
            or self.plugin_runtime is not None
            or self.requirements
            or self.bindings
            or self.fields
            or self.ui_fields
            or self.rules
            or self.statuses
            or self.transitions
            or self.capabilities
            or self.permission_policies
        ):
            raise ValueError("data_qa_has_no_process_definition")
        return self

    @model_validator(mode="after")
    def references_are_explicit(self) -> Self:
        if self.schema_version == "5":
            if self.plugin_runtime is None:
                raise ValueError("v5_plugin_runtime_required")
        elif "plugin_runtime" in self.model_fields_set:
            raise ValueError("plugin_runtime_requires_v5")
        for node in self.workflow.nodes if self.workflow else ():
            if node.kind == "timer" and (
                self.schema_version not in ("2", "3", "4", "5")
                or node.timer_duration_seconds is None
            ):
                raise ValueError("timer requires explicit v2 duration")
            if node.kind != "timer" and node.timer_duration_seconds is not None:
                raise ValueError("duration belongs only to a Timer node")
        if self.schema_version == "1" and "runtime_definition" in self.model_fields_set:
            raise ValueError("runtime definition requires schema version 2")
        if self.schema_version in ("2", "3", "4", "5") and self.runtime_definition is None:
            raise ValueError("schema version 2, 3, 4 or 5 requires a runtime definition")
        if (
            self.runtime_definition
            and self.schema_version not in ("3", "4", "5")
            and (
                "capability_nodes" in self.runtime_definition.model_fields_set
                or "capability_queries" in self.runtime_definition.model_fields_set
                or "capability_actions" in self.runtime_definition.model_fields_set
            )
        ):
            raise ValueError("capability runtime declaration requires schema version 3")
        requirements = {r.id for r in self.requirements}
        if len(requirements) != len(self.requirements):
            raise ValueError("duplicate requirement")
        if len({b.requirement_id for b in self.bindings}) != len(self.bindings):
            raise ValueError("duplicate binding")
        if any(b.requirement_id not in requirements for b in self.bindings):
            raise ValueError("unknown requirement binding")
        for values in (self.fields, self.rules, self.statuses):
            if len({value.id for value in values}) != len(values):
                raise ValueError("duplicate stable ID")
        fields = {field.id for field in self.fields}
        codes = [field.code for field in self.fields if field.code is not None]
        if len(codes) != len(set(codes)):
            raise ValueError("duplicate field code")
        if any(ui.field_id not in fields for ui in self.ui_fields) or any(
            condition.field_id not in fields for rule in self.rules for condition in rule.conditions
        ):
            raise ValueError("unknown field reference")
        if len({ui.field_id for ui in self.ui_fields}) != len(self.ui_fields):
            raise ValueError("duplicate UI field")
        if len({s.code for s in self.statuses}) != len(self.statuses):
            raise ValueError("duplicate Business Status code")
        if self.statuses and sum(s.initial for s in self.statuses) != 1:
            raise ValueError("exactly one initial Business Status required")
        statuses, rules = {s.id for s in self.statuses}, {r.id for r in self.rules}
        nodes = {n.id for n in self.workflow.nodes} if self.workflow else set()
        for binding in self.plugin_runtime.bindings if self.plugin_runtime else ():
            if binding.node_id is not None and binding.node_id not in nodes:
                raise ValueError("unknown_plugin_runtime_node")
            if binding.mechanism == "sla" and not any(
                n.id == binding.node_id and n.kind == "human_task"
                for n in (self.workflow.nodes if self.workflow else ())
            ):
                raise ValueError("sla_requires_original_human_task")
        if self.runtime_definition:
            capability_nodes = self.runtime_definition.capability_nodes or ()
            declared = [node.node_id for node in capability_nodes]
            actual = (
                {n.id for n in self.workflow.nodes if n.kind == "capability"}
                if self.workflow
                else set()
            )
            if self.schema_version in ("3", "4", "5") and (
                set(declared) != actual or len(declared) != len(set(declared))
            ):
                raise ValueError(
                    "runtime configuration must match each capability node exactly once"
                )
            field_keys = {str(field_id) for field_id in fields}
            for capability_node in capability_nodes:
                for mapping in (
                    capability_node.input_mapping.fields if capability_node.input_mapping else ()
                ):
                    if (
                        len(mapping.source) != 2
                        or mapping.source[0] != "fields"
                        or mapping.source[1] not in field_keys
                    ):
                        raise ValueError(
                            "capability input must reference an explicit Business field"
                        )
                for mapping in (
                    capability_node.result_mapping.fields if capability_node.result_mapping else ()
                ):
                    if mapping.target not in field_keys:
                        raise ValueError(
                            "capability result must reference an explicit Business field"
                        )
            self._check_capability_queries()
            self._check_capability_actions()
            configured = [task.node_id for task in self.runtime_definition.human_tasks]
            human_nodes = (
                {n.id for n in self.workflow.nodes if n.kind == "human_task"}
                if self.workflow
                else set()
            )
            if set(configured) != human_nodes or len(configured) != len(set(configured)):
                raise ValueError("runtime configuration must match each human node exactly once")
            for task in self.runtime_definition.human_tasks:
                if any(s.rule_id not in rules for s in task.assignment.selections or ()):
                    raise ValueError("unknown assignment rule")
                if not set(task.editable_field_ids) <= fields:
                    raise ValueError("unknown runtime editable field")
                for recipient in (
                    task.completion_notification.recipients if task.completion_notification else ()
                ):
                    if isinstance(recipient, NotifyNodeHandlers) and (
                        not set(recipient.node_ids) <= human_nodes
                        or len(set(recipient.node_ids)) != len(recipient.node_ids)
                    ):
                        raise ValueError("unknown notification node")
                for action in task.actions:
                    if action.rule_id is not None and action.rule_id not in rules:
                        raise ValueError("unknown task action rule")
                    if action.target_node_id is not None and action.target_node_id not in nodes:
                        raise ValueError("unknown runtime action target")
                    if (
                        action.action in ("transfer", "delegate", "add_participant")
                        and action.target_scope is None
                    ):
                        raise ValueError("target scope required for parameterized action")
        if self.workflow and any(
            n.precondition_rule_id is not None and n.precondition_rule_id not in rules
            for n in self.workflow.nodes
        ):
            raise ValueError("unknown node rule reference")
        if any(not set(ui.node_ids) <= nodes for ui in self.ui_fields):
            raise ValueError("unknown UI node reference")
        status_mappings = self.runtime_definition.status_mappings if self.runtime_definition else ()
        for transition in (*self.transitions, *status_mappings):
            if transition.from_id not in statuses or transition.to_id not in statuses:
                raise ValueError("unknown Business Status reference")
            if transition.rule_id is not None and transition.rule_id not in rules:
                raise ValueError("unknown Business Rule reference")
            if transition.workflow_node_id is not None and transition.workflow_node_id not in nodes:
                raise ValueError("unknown workflow node reference")
        for sla in self.configuration.sla:
            if sla.node_id not in nodes:
                raise ValueError("unknown SLA node reference")
        for metric in self.configuration.metrics:
            if metric.aggregate != "count" and metric.field_id not in fields:
                raise ValueError("unknown metric field")
        for view in self.configuration.views:
            if not set(view.field_ids) <= fields or not set(view.status_ids) <= statuses:
                raise ValueError("unknown view field or status")
        capability_needs = {r.id for r in self.requirements if r.kind == ResourceKind.CAPABILITY}
        if self.schema_version in ("4", "5") and len({c.id for c in self.capabilities}) != len(
            self.capabilities
        ):
            raise ValueError("duplicate capability identity")
        for capability in self.capabilities:
            if isinstance(capability, CapabilityDeclarationV4) and self.schema_version not in (
                "4",
                "5",
            ):
                raise ValueError("authorization requirement requires schema version 4")
            if not set(capability.input_fields + capability.output_fields) <= fields:
                raise ValueError("unknown capability field")
            if not set(capability.capability_requirement_ids) <= capability_needs:
                raise ValueError("unknown enterprise capability requirement")
        return self

    def _check_external_binding(
        self,
        declaration: "CapabilityDeclaration | CapabilityDeclarationV4",
        binding: "CapabilityQueryBinding | CapabilityActionBinding",
        needs: set[UUID],
        bindings: dict[UUID, ResourceReference],
        label: str,
    ) -> None:
        exact = ResourceReference(
            resource_id=binding.capability.capability_id, version=str(binding.capability.version)
        )
        if not any(
            requirement in needs and bindings.get(requirement, exact) == exact
            for requirement in declaration.capability_requirement_ids
        ):
            raise ValueError(f"{label} requires its exact capability requirement")
        inputs = {str(i) for i in declaration.input_fields}
        for mapping in binding.input_mapping.fields if binding.input_mapping else ():
            source = mapping.source
            if source[0] == "fields" and len(source) == 2 and source[1] in inputs:
                continue
            if source[0] == "caller" and len(source) == 2 and source[1] in CALLER_SOURCES:
                continue
            raise ValueError(f"{label} input must be a declared input or caller identity")

    def _check_capability_actions(self) -> None:
        actions = (
            self.runtime_definition.capability_actions or () if self.runtime_definition else ()
        )
        if not actions:
            return
        declarations = {c.id: c for c in self.capabilities}
        bindings = {b.requirement_id: b.reference for b in self.bindings}
        needs = {r.id for r in self.requirements if r.kind == ResourceKind.CAPABILITY}
        if len({a.declaration_id for a in actions}) != len(actions):
            raise ValueError("external action declared more than once")
        queries = {q.declaration_id for q in self.runtime_definition.capability_queries or ()}  # type: ignore[union-attr]
        for action in actions:
            if action.declaration_id in queries:
                raise ValueError("a declaration cannot bind both an external query and action")
            declaration = declarations.get(action.declaration_id)
            if declaration is None or declaration.kind != "Action":
                raise ValueError("external action requires an Action capability declaration")
            self._check_external_binding(declaration, action, needs, bindings, "external action")

    def _check_capability_queries(self) -> None:
        queries = (
            self.runtime_definition.capability_queries or () if self.runtime_definition else ()
        )
        if not queries:
            return
        declarations = {c.id: c for c in self.capabilities}
        bindings = {b.requirement_id: b.reference for b in self.bindings}
        needs = {r.id for r in self.requirements if r.kind == ResourceKind.CAPABILITY}
        by_field = {str(f.id): f for f in self.fields}
        if len({q.declaration_id for q in queries}) != len(queries):
            raise ValueError("external query declared more than once")
        for query in queries:
            declaration = declarations.get(query.declaration_id)
            if declaration is None or declaration.kind != "Query":
                raise ValueError("external query requires a Query capability declaration")
            self._check_external_binding(declaration, query, needs, bindings, "external query")
            outputs = {str(i) for i in declaration.output_fields}
            mappings = (
                query.result_mapping.fields
                if query.result_mapping
                else query.rows.item_mapping.fields
                if query.rows
                else ()
            )
            for mapping in mappings:
                field = by_field.get(mapping.target)
                if mapping.target not in outputs or field is None:
                    raise ValueError("external query result must target a declared output field")
                if (
                    _CLASSIFICATION_RANK[field.classification]
                    < _CLASSIFICATION_RANK[query.contract.classification]
                ):
                    raise ValueError("external query result classification below the contract")


_CLASSIFICATION_RANK = {"Public": 0, "Internal": 1, "Sensitive": 2, "Restricted": 3}
CALLER_SOURCES = ("user_id", "organization_unit_ids")


class Business(Definition):
    id: UUID
    draft_id: UUID
    owner_id: UUID
    revision: int
    blueprint: Blueprint
    created_at: datetime
    updated_at: datetime


class Revision(Definition):
    business_id: UUID
    number: int
    blueprint: Blueprint
    actor_id: UUID
    trace_id: UUID
    created_at: datetime


class ModelingEvent(Definition):
    id: UUID
    business_id: UUID
    actor_id: UUID
    operation: str
    revision: int
    before_revision: int | None
    version_id: UUID | None = None
    trace_id: UUID
    occurred_at: datetime
