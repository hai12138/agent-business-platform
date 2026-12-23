"""Offer and confirm one published Action without enqueuing Business effects."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from pydantic import TypeAdapter

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.content.domain import ContentError
from agent_platform_api.events.context import event_context
from agent_platform_api.runtime.domain import RuntimeNotFound
from agent_platform_api.runtime.fields import (
    phase_required_ids,
    start_required_ids,
    validate_fields,
)
from agent_platform_api.runtime.query_models import StartInteraction, TaskInteraction
from agent_platform_api.runtime.summary import (
    EGRESS_EXCLUDED_CLASSIFICATIONS,
    EGRESS_VALUE_LIMIT,
    summary_items,
)

from .action_confirmation_domain import (
    ActionConfirmationRepository,
    ActionConfirmationRequest,
    ActionOffer,
    ActionPreparation,
    ConfirmedActionInvocation,
    EnterpriseActionPreparation,
    ExecutedActionAuthority,
    OfferContext,
    OfferContextField,
    StartActionPreparation,
    TaskActionPreparation,
)
from .action_projection import (
    BusinessActionProjection,
    EnterpriseActionInteraction,
    TaskTarget,
)
from .attachment_bridge import AgentAttachments
from .conversation_domain import Conversation
from .domain import AssembledCapability
from .errors import AgentError
from .invocation_domain import SessionToolCall
from .routing import ConversationRouting
from .routing_domain import AssistantResponse


def instance_attachment_check(runtime: Any, instance_id: UUID) -> Callable[[str], bool]:
    """Same lookup as the task action service; without it every file value is refused."""
    lookup = getattr(runtime, "instance_attachment_attached", None)

    def attached(value: str) -> bool:
        return bool(lookup and lookup(instance_id, UUID(value)))

    return attached


class ConversationActions:
    def __init__(
        self,
        repository: ActionConfirmationRepository,
        routing: ConversationRouting,
        projections: BusinessActionProjection,
    ) -> None:
        self.repository, self.routing, self.projections = repository, routing, projections
        self.executed_authority: ExecutedActionAuthority | None = None
        self.attachments: AgentAttachments | None = None

    def _resolved(
        self, request: ActionPreparation, conversation_id: UUID, subject: Subject
    ) -> ActionPreparation:
        """Task offers hold the id execution sends: a conversation attachment whose file is
        already attached to the instance is replaced by that instance attachment's id."""
        bridge = self.attachments
        if bridge is None or not isinstance(request, TaskActionPreparation) or not request.fields:
            return request
        task = self.projections.queries.human.tasks.task(request.target.task_id)
        fields = dict(request.fields)
        for key, value in request.fields.items():
            if not isinstance(value, str):
                continue
            try:
                file_id = bridge.conversation_file(conversation_id, subject.id, UUID(value))
            except ValueError:
                continue
            existing = (
                bridge.instance_attachment_for_file(task.instance_id, file_id)
                if file_id is not None
                else None
            )
            if existing is not None and str(existing) != value:
                fields[key] = str(existing)
        return request.model_copy(update={"fields": fields})

    def prepare(
        self,
        conversation_id: UUID,
        turn_id: UUID,
        request: ActionPreparation,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> ActionOffer:
        request = TypeAdapter(ActionPreparation).validate_python(request.model_dump(mode="json"))
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.repository.transaction(),
        ):
            request = self._resolved(request, conversation_id, subject)
            conversation, response, reference, projection_hash = self._selection(
                conversation_id, turn_id, request, subject, trace_id
            )
            if response is None:
                raise AgentError("action_selection_invalid")
            request_hash = snapshot_hash(
                {
                    "turn_id": str(turn_id),
                    "response_hash": response.integrity_hash,
                    "request": request.model_dump(mode="json"),
                }
            )
            previous = self.repository.existing_offer(conversation_id, request.idempotency_key)
            if previous is not None:
                if previous.request_hash != request_hash:
                    raise AgentError("action_offer_idempotency_conflict")
                self._current(previous, subject, trace_id)
                return previous
            offer = ActionOffer(
                id=uuid4(),
                conversation_id=conversation.id,
                conversation_revision=conversation.revision,
                turn_id=turn_id,
                response_id=response.id,
                response_hash=response.integrity_hash,
                owner_id=subject.id,
                agent_version_id=conversation.agent_version_id,
                agent_hash=conversation.agent_hash,
                capability=reference,
                request=request,
                request_hash=request_hash,
                projection_hash=projection_hash,
                trace_id=trace_id,
                created_at=datetime.now(UTC),
                integrity_hash="0" * 64,
            )
            offer = offer.model_copy(
                update={"integrity_hash": snapshot_hash(offer.model_dump(mode="json"))}
            )
            self.repository.add_offer(offer)
            return offer

    def prepare_session(
        self,
        call: SessionToolCall,
        request: ActionPreparation,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> ActionOffer:
        """Offer sourced from a stored DSH Action tool call of a completed session turn."""
        request = TypeAdapter(ActionPreparation).validate_python(request.model_dump(mode="json"))
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.repository.transaction(),
        ):
            request = self._resolved(request, call.conversation_id, subject)
            conversation, _, reference, projection_hash = self._selection(
                call.conversation_id, call.turn_id, request, subject, trace_id, call=call
            )
            request_hash = snapshot_hash(
                {
                    "turn_id": str(call.turn_id),
                    "tool_call_id": str(call.id),
                    "request": request.model_dump(mode="json"),
                }
            )
            previous = self.repository.existing_offer(call.conversation_id, request.idempotency_key)
            if previous is not None:
                if previous.request_hash != request_hash:
                    raise AgentError("action_offer_idempotency_conflict")
                self._current(previous, subject, trace_id)
                return previous
            offer = ActionOffer(
                id=uuid4(),
                conversation_id=conversation.id,
                conversation_revision=conversation.revision,
                turn_id=call.turn_id,
                tool_call_id=call.id,
                owner_id=subject.id,
                agent_version_id=conversation.agent_version_id,
                agent_hash=conversation.agent_hash,
                capability=reference,
                request=request,
                request_hash=request_hash,
                projection_hash=projection_hash,
                trace_id=trace_id,
                created_at=datetime.now(UTC),
                integrity_hash="0" * 64,
            )
            offer = offer.model_copy(
                update={"integrity_hash": snapshot_hash(offer.model_dump(mode="json"))}
            )
            self.repository.add_offer(offer)
            return offer

    def validate_session(
        self,
        call: SessionToolCall,
        request: ActionPreparation,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> None:
        """Same checks as prepare_session without inserting; used when the tool is called."""
        request = TypeAdapter(ActionPreparation).validate_python(request.model_dump(mode="json"))
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.repository.transaction(),
        ):
            request = self._resolved(request, call.conversation_id, subject)
            self._selection(
                call.conversation_id, call.turn_id, request, subject, trace_id, call=call
            )

    def confirm(
        self,
        offer_id: UUID,
        request: ActionConfirmationRequest,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> ConfirmedActionInvocation:
        request = ActionConfirmationRequest.model_validate(request.model_dump(mode="json"))
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.repository.transaction(),
        ):
            offer = self.repository.offer(offer_id)
            if subject.kind is not SubjectKind.HUMAN or subject.id != offer.owner_id:
                raise AccessDeniedError()
            if (
                request.offer_hash != offer.integrity_hash
                or request.expected_conversation_revision != offer.conversation_revision
            ):
                raise AgentError("action_confirmation_revision_conflict")
            request_hash = snapshot_hash(
                {"offer_id": str(offer.id), "request": request.model_dump(mode="json")}
            )
            previous = self.repository.existing(offer.conversation_id, request.idempotency_key)
            confirmed = self.repository.confirmation(offer.id)
            if previous is not None or confirmed is not None:
                existing = previous or confirmed
                assert existing is not None
                if existing.request_hash != request_hash or existing.offer_id != offer.id:
                    raise AgentError("action_confirmation_idempotency_conflict")
                self._confirmed_current(existing, subject, trace_id)
                return existing
            self._current(offer, subject, trace_id)
            invocation = ConfirmedActionInvocation(
                id=uuid4(),
                offer_id=offer.id,
                offer_hash=offer.integrity_hash,
                conversation_id=offer.conversation_id,
                turn_id=offer.turn_id,
                owner_id=offer.owner_id,
                agent_version_id=offer.agent_version_id,
                agent_hash=offer.agent_hash,
                capability=offer.capability,
                request=request,
                request_hash=request_hash,
                execution_id=uuid4(),
                request_id=uuid4(),
                trace_id=trace_id,
                created_at=datetime.now(UTC),
                integrity_hash="0" * 64,
            )
            invocation = invocation.model_copy(
                update={"integrity_hash": snapshot_hash(invocation.model_dump(mode="json"))}
            )
            self.repository.add_confirmation(invocation)
            return invocation

    def get(
        self, identifier: UUID, *, subject: Subject, trace_id: UUID
    ) -> ConfirmedActionInvocation:
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.repository.transaction(),
        ):
            invocation = self.repository.get(identifier)
            self._confirmed_current(invocation, subject, trace_id)
            return invocation

    def offer_display(
        self, identifier: UUID, *, subject: Subject, trace_id: UUID
    ) -> dict[str, dict[str, str | None]]:
        """Field label (and, for file fields, the file name) per field id of an offer."""
        offer = self.read_offer(identifier, subject=subject, trace_id=trace_id)
        reference = offer.capability
        definitions = self.projections.queries.human.versions.version(
            reference.business_id, reference.business_version_id
        ).blueprint.fields
        by_id = {str(item.id): item for item in definitions}
        result: dict[str, dict[str, str | None]] = {}
        for key, value in offer.request.fields.items():
            field = by_id.get(key)
            name = None
            if (
                field is not None
                and field.field_type == "file"
                and isinstance(value, str)
                and self.attachments is not None
            ):
                name = self.attachments.file_name(offer.conversation_id, subject.id, value)
            result[key] = {"label": field.name if field is not None else None, "file_name": name}
        return result

    def offer_context(self, identifier: UUID, *, subject: Subject, trace_id: UUID) -> OfferContext:
        """Applicant and already filled fields behind a task offer, beside what it submits."""
        offer = self.read_offer(identifier, subject=subject, trace_id=trace_id)
        interaction = self._offer_interaction(offer, subject)
        if interaction is None:
            return OfferContext()
        fields: list[OfferContextField] = []
        for field in interaction.fields:
            if field.value in (None, "") or str(field.id) in offer.request.fields:
                continue
            name = None
            if field.field_type == "file":
                name = self._instance_file_name(
                    interaction.task.instance_id, str(field.value), subject, trace_id
                )
            fields.append(
                OfferContextField(
                    id=field.id,
                    label=field.label,
                    value=field.value,
                    is_file=field.field_type == "file",
                    file_name=name,
                )
            )
        return OfferContext(
            applicant_name=interaction.summary.applicant_name,
            fields=tuple(fields),
            returned=interaction.returned,
        )

    def offer_egress_summary(
        self, identifier: UUID, *, subject: Subject, trace_id: UUID
    ) -> list[tuple[str, str]]:
        """(label, value) of the applicant and summary for text leaving the app: never a
        Sensitive or Restricted field, values shortened like reminders."""
        offer = self.read_offer(identifier, subject=subject, trace_id=trace_id)
        interaction = self._offer_interaction(offer, subject)
        if interaction is None:
            return []
        reference = offer.capability
        blueprint = self.projections.queries.human.versions.version(
            reference.business_id, reference.business_version_id
        ).blueprint
        items = summary_items(
            blueprint,
            {str(field.id): field.value for field in interaction.fields},
            visible={field.id for field in interaction.fields},
            exclude_classifications=EGRESS_EXCLUDED_CLASSIFICATIONS,
            limit=EGRESS_VALUE_LIMIT,
        )
        applicant = interaction.summary.applicant_name
        return ([("申请人", applicant)] if applicant else []) + [
            (item.label, item.value) for item in items
        ]

    def _offer_interaction(self, offer: ActionOffer, subject: Subject) -> TaskInteraction | None:
        """The current task view of a task offer; None for other offers or a task no longer
        readable (e.g. after execution)."""
        if not isinstance(offer.request, TaskActionPreparation):
            return None
        try:
            return self.projections.queries.interaction(offer.request.target.task_id, subject)
        except (AccessDeniedError, RuntimeNotFound):
            return None

    def _instance_file_name(
        self, instance_id: UUID, value: str, subject: Subject, trace_id: UUID
    ) -> str | None:
        if self.attachments is None:
            return None
        try:
            record = self.attachments.instances.get(instance_id, UUID(value), subject, trace_id)
        except (ValueError, ContentError, AccessDeniedError):
            return None
        return record.file_name

    def read_offer(self, identifier: UUID, *, subject: Subject, trace_id: UUID) -> ActionOffer:
        with self.repository.transaction():
            offer = self.repository.offer(identifier)
            confirmation = self.repository.confirmation(offer.id)
            if confirmation is None:
                self._current(offer, subject, trace_id)
            else:
                self._confirmed_current(confirmation, subject, trace_id)
            return offer

    def _confirmed_current(
        self, invocation: ConfirmedActionInvocation, subject: Subject, trace_id: UUID
    ) -> None:
        if subject.kind is not SubjectKind.HUMAN or subject.id != invocation.owner_id:
            raise AccessDeniedError()
        if self.executed_authority is not None and self.executed_authority.authorize_retained(
            invocation, subject=subject, trace_id=trace_id
        ):
            return
        # Before an execution exists, the original offer must still be executable.
        # An unconfigured execution reader does not enable a historical bypass.
        self._current(self.repository.offer(invocation.offer_id), subject, trace_id)

    def _current(self, offer: ActionOffer, subject: Subject, trace_id: UUID) -> None:
        if subject.kind is not SubjectKind.HUMAN or subject.id != offer.owner_id:
            raise AccessDeniedError()
        call = (
            self.repository.session_tool_call(offer.tool_call_id)
            if offer.tool_call_id is not None
            else None
        )
        if offer.tool_call_id is not None and call is None:
            raise AgentError("action_offer_source_conflict")
        conversation, response, reference, projection_hash = self._selection(
            offer.conversation_id, offer.turn_id, offer.request, subject, trace_id, call=call
        )
        if (
            conversation.agent_version_id != offer.agent_version_id
            or conversation.agent_hash != offer.agent_hash
            or conversation.revision != offer.conversation_revision
            or (response.id if response else None, response.integrity_hash if response else None)
            != (offer.response_id, offer.response_hash)
            or reference != offer.capability
            or projection_hash != offer.projection_hash
        ):
            raise AgentError("action_offer_source_conflict")

    def _selection(
        self,
        conversation_id: UUID,
        turn_id: UUID,
        request: ActionPreparation,
        subject: Subject,
        trace_id: UUID,
        call: SessionToolCall | None = None,
    ) -> tuple[Conversation, AssistantResponse | None, AssembledCapability, str]:
        conversation = self.routing.turns.conversations.get(
            conversation_id, subject=subject, trace_id=trace_id
        )
        if conversation.status != "active":
            raise AgentError("conversation_not_active")
        if conversation.revision != request.expected_conversation_revision:
            raise AgentError("conversation_revision_conflict")
        response: AssistantResponse | None = None
        reference: AssembledCapability | None
        if call is not None:
            stored = self.repository.session_tool_call(call.id)
            if (
                stored != call
                or call.kind != "Action"
                or call.owner_id != subject.id
                or (call.conversation_id, call.turn_id) != (conversation_id, turn_id)
                or call.capability.publication_id != request.publication_id
                or call.target_id
                != (request.target.task_id if isinstance(request.target, TaskTarget) else None)
            ):
                raise AgentError("action_selection_invalid")
            reference = call.capability
        elif isinstance(request, EnterpriseActionPreparation):
            raise AgentError("action_selection_invalid")
        else:
            response = self.routing.get(
                conversation_id, turn_id, subject=subject, trace_id=trace_id
            )
            if response.decision.outcome not in ("single_match", "ambiguous"):
                raise AgentError("action_selection_required")
            reference = next(
                (
                    item.reference
                    for item in response.decision.choices
                    if item.kind == "Action"
                    and item.reference.publication_id == request.publication_id
                ),
                None,
            )
            if reference is None or not response.decision.requires_confirmation:
                raise AgentError("action_selection_invalid")
        assert reference is not None
        projection = self.projections.inspect(
            request.publication_id, request.target, subject=subject, trace_id=trace_id
        )
        candidate, interaction = projection.candidate, projection.interaction
        if (
            candidate.id,
            candidate.digest,
            candidate.business_hash,
            candidate.mapping.business_id,
            candidate.mapping.business_version_id,
            candidate.declaration.id,
            candidate.declaration.version,
        ) != (
            reference.candidate_id,
            reference.digest,
            reference.business_hash,
            reference.business_id,
            reference.business_version_id,
            reference.capability_id,
            reference.capability_version,
        ):
            raise AgentError("action_offer_source_conflict")
        if isinstance(request, EnterpriseActionPreparation):
            if not isinstance(interaction, EnterpriseActionInteraction):
                raise AgentError("action_offer_source_conflict")
        elif isinstance(request, StartActionPreparation):
            if not isinstance(interaction, StartInteraction):
                raise AgentError("action_offer_source_conflict")
        else:
            if not isinstance(interaction, TaskInteraction):
                raise AgentError("action_offer_source_conflict")
            if interaction.task.revision != request.expected_task_revision:
                raise AgentError("action_task_revision_conflict")
            action = interaction.actions[0]
            if action.requires_reason and not request.comment.strip():
                raise AgentError("action_reason_required")
            if (action.action in ("transfer", "delegate", "add_participant")) != (
                request.target_user_id is not None
            ) or (
                request.target_user_id is not None
                and request.target_user_id not in action.eligible_target_ids
            ):
                raise AgentError("action_target_invalid")
        if not set(request.fields) <= {
            str(field.id) for field in interaction.fields if not field.readonly
        }:
            raise AgentError("action_field_mapping_required")
        version = self.projections.queries.human.versions.version(
            reference.business_id, reference.business_version_id
        )
        values = request.fields
        required_ids: frozenset[str] | None = (
            frozenset(str(f.id) for f in interaction.fields if f.required)
            if isinstance(interaction, EnterpriseActionInteraction)
            else start_required_ids(version.blueprint)
        )
        if isinstance(request, TaskActionPreparation) and isinstance(interaction, TaskInteraction):
            instance = self.projections.queries.human.runtime.instance(interaction.task.instance_id)
            values = {**instance.fields, **request.fields}
            runtime = version.blueprint.runtime_definition
            required_ids = None
            if runtime is not None and interaction.actions:
                definition = next(
                    (
                        task
                        for task in runtime.human_tasks
                        if task.node_id == interaction.task.node_id
                    ),
                    None,
                )
                if definition is not None:
                    required_ids = phase_required_ids(
                        version.blueprint,
                        definition.editable_field_ids,
                        interaction.actions[0].action,
                    )
        stored_attachments: Callable[[str], bool] | None = None
        bridge = self.attachments
        conversation_files = (
            (lambda value: bridge.conversation_attached(conversation.id, subject.id, value))
            if bridge is not None
            else None
        )
        if isinstance(request, TaskActionPreparation) and isinstance(interaction, TaskInteraction):
            on_instance = instance_attachment_check(
                self.projections.queries.human.runtime, instance.id
            )
            stored_attachments = (
                (lambda value: on_instance(value) or conversation_files(value))
                if conversation_files is not None
                else on_instance
            )
        else:
            stored_attachments = conversation_files
        if required_ids is None:
            validate_fields(version.blueprint.fields, values, attachments=stored_attachments)
        else:
            validate_fields(
                version.blueprint.fields,
                values,
                required_ids=required_ids,
                attachments=stored_attachments,
            )
        return conversation, response, reference, snapshot_hash(interaction.model_dump(mode="json"))
