"""Read-only current-authority projections for published Business Actions.

An enabled projection is neither a command nor Human confirmation. Execution must resolve
stored intent and repeat current authority and S3/S4 checks at its own admission boundary.
"""

from typing import Literal
from uuid import UUID

from agent_platform_api.authorization.domain import (
    PermissionDomain,
    ResourceFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.business.domain import Definition
from agent_platform_api.events.context import event_context
from agent_platform_api.runtime.domain import RuntimeConflict
from agent_platform_api.runtime.fields import phase_required_ids
from agent_platform_api.runtime.queries import RuntimeQueries
from agent_platform_api.runtime.query_models import (
    RuntimeField,
    StartInteraction,
    TaskInteraction,
)

from .authorization import BusinessCapabilityAuthorization
from .errors import PublicationError
from .publication import (
    BusinessPublicationService,
    PublicationCandidate,
    validate_action_mapping,
)


class StartTarget(Definition):
    kind: Literal["start"] = "start"
    deployment_id: UUID


class TaskTarget(Definition):
    kind: Literal["task_action"] = "task_action"
    task_id: UUID


class EnterpriseActionTarget(Definition):
    kind: Literal["enterprise_action"] = "enterprise_action"


class EnterpriseActionInteraction(Definition):
    """The declared, model-fillable inputs of one external write; confirmation is required."""

    fields: tuple[RuntimeField, ...]
    confirmation: Literal[True] = True


type ActionTarget = StartTarget | TaskTarget | EnterpriseActionTarget


class ProjectedAction(Definition):
    candidate: PublicationCandidate
    interaction: StartInteraction | TaskInteraction | EnterpriseActionInteraction


def _narrowed(
    interaction: StartInteraction | TaskInteraction, fields: frozenset[UUID]
) -> StartInteraction | TaskInteraction:
    """Only the mapped input fields are the action's contract: no other value goes with it."""
    update: dict[str, object] = {
        "fields": tuple(field for field in interaction.fields if field.id in fields)
    }
    if isinstance(interaction, TaskInteraction):
        update["summary"] = interaction.summary.model_copy(update={"summary_items": None})
        update["returned"] = None
    return interaction.model_copy(update=update)


class BusinessActionProjection:
    def __init__(
        self,
        publications: BusinessPublicationService,
        queries: RuntimeQueries,
        authority: BusinessCapabilityAuthorization,
    ) -> None:
        self.publications, self.queries, self.authority = publications, queries, authority

    def inspect(
        self,
        publication_id: UUID,
        target: ActionTarget,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> ProjectedAction:
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.publications.repository.transaction(),
        ):
            self.queries.require_human(subject)
            candidate = self.publications.resolve_available(publication_id)
            mapping = candidate.mapping
            if candidate.declaration.kind != "Action" or mapping.operation != target.kind:
                raise PublicationError("action_target_mismatch")
            owner: Subject | None
            if isinstance(target, EnterpriseActionTarget):
                return self._enterprise(candidate, subject, trace_id)
            if isinstance(target, StartTarget):
                target = StartTarget.model_validate(target.model_dump(mode="json"))
                deployment = self.queries.human.runtime.deployment(target.deployment_id)
                business_id, version_id = deployment.business_id, deployment.version_id
                owner = subject
            else:
                target = TaskTarget.model_validate(target.model_dump(mode="json"))
                task = self.queries.human.tasks.task(target.task_id)
                instance = self.queries.human.runtime.instance(task.instance_id)
                business_id, version_id = instance.business_id, instance.version_id
                if task.node_id != mapping.node_id or mapping.task_action is None:
                    raise PublicationError("action_target_mismatch")
                owners = tuple(
                    participant.user_id
                    for participant in task.participants
                    if participant.placement == "original"
                    and participant.state not in ("completed", "closed")
                )
                owner = Subject(owners[0], SubjectKind.HUMAN) if len(owners) == 1 else None
            if (business_id, version_id) != (
                mapping.business_id,
                mapping.business_version_id,
            ):
                raise PublicationError("action_target_mismatch")
            self.authority.require(
                subject,
                candidate.declaration,
                ResourceFacts(
                    "business_capability",
                    PermissionDomain.BUSINESS,
                    candidate.declaration.id,
                    environment="TEST",
                    business_id=business_id,
                    business_version_id=version_id,
                    owner=owner,
                ),
                trace_id,
            )
            interaction: StartInteraction | TaskInteraction
            if isinstance(target, StartTarget):
                interaction = self.queries.start_interaction(target.deployment_id, subject)
            else:
                task_interaction = self.queries.interaction(target.task_id, subject)
                action = next(
                    (
                        option
                        for option in task_interaction.actions
                        if option.action == mapping.task_action
                    ),
                    None,
                )
                if action is None or not action.enabled:
                    raise PublicationError("action_not_available")
                blueprint = self.queries.human.versions.version(business_id, version_id).blueprint
                definition = (
                    next(
                        (
                            node
                            for node in blueprint.runtime_definition.human_tasks
                            if node.node_id == task_interaction.task.node_id
                        ),
                        None,
                    )
                    if blueprint.runtime_definition is not None
                    else None
                )
                if definition is None:
                    raise RuntimeConflict("task_node_not_configured")
                required_ids = phase_required_ids(
                    blueprint, definition.editable_field_ids, action.action
                )
                interaction = task_interaction.model_copy(
                    update={
                        "actions": (action,),
                        "fields": tuple(
                            field.model_copy(update={"required": str(field.id) in required_ids})
                            if required_ids is not None
                            else field
                            for field in task_interaction.fields
                        ),
                    }
                )
            fields = frozenset(candidate.declaration.input_fields)
            if candidate.declaration.output_fields or not fields <= {
                field.id for field in interaction.fields
            }:
                raise PublicationError("action_field_mapping_required")
            return ProjectedAction(
                candidate=candidate,
                interaction=_narrowed(interaction, fields),
            )

    def _enterprise(
        self, candidate: PublicationCandidate, subject: Subject, trace_id: UUID
    ) -> ProjectedAction:
        mapping = candidate.mapping
        version = self.queries.human.versions.version(
            mapping.business_id, mapping.business_version_id
        )
        blueprint = version.blueprint
        validate_action_mapping(mapping, candidate.declaration, blueprint)
        self.authority.require(
            subject,
            candidate.declaration,
            ResourceFacts(
                "business_capability",
                PermissionDomain.BUSINESS,
                candidate.declaration.id,
                environment="TEST",
                business_id=mapping.business_id,
                business_version_id=mapping.business_version_id,
                owner=None,
            ),
            trace_id,
        )
        binding = next(
            a
            for a in blueprint.runtime_definition.capability_actions or ()  # type: ignore[union-attr]
            if a.declaration_id == candidate.declaration.id
        )
        mapped = {
            m.source[1]
            for m in (binding.input_mapping.fields if binding.input_mapping else ())
            if m.source[0] == "fields"
        }
        mapped_ids = {i for i in candidate.declaration.input_fields if str(i) in mapped}
        by_id = {field.id: field for field in blueprint.fields}
        usable = tuple(
            by_id[i]
            for i in candidate.declaration.input_fields
            if i in by_id and i in mapped_ids and by_id[i].field_type != "file"
        )
        fields = tuple(
            RuntimeField(
                id=field.id,
                label=field.name,
                section="外部写入",
                field_type=field.field_type,
                required=field.required,
                readonly=False,
                validation=field.validation,
            )
            for field in usable
        )
        return ProjectedAction(
            candidate=candidate,
            interaction=EnterpriseActionInteraction(fields=fields),
        )
