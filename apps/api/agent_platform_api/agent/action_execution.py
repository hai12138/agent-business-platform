"""Resolve a stored Human confirmation and enqueue the owning Runtime command atomically."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from agent_platform_api.authorization.domain import (
    PermissionDomain,
    ResourceFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.events.context import event_context
from agent_platform_api.runtime.admission import DispatchAdmission, PluginRuntimeAdmission
from agent_platform_api.runtime.domain import BusinessStart, CommandReceipt
from agent_platform_api.runtime.service import RuntimeService
from agent_platform_api.runtime.tasks import TaskActionRequest

from .action_confirmation_domain import (
    ActionOffer,
    ConfirmedActionInvocation,
    StartActionPreparation,
    TaskActionPreparation,
)
from .action_confirmations import ConversationActions
from .action_execution_domain import (
    ActionCommandResult,
    ActionExecutionRepository,
    ActionTestAdmission,
    ConversationActionExecutionLink,
    ConversationActionReceipt,
)
from .errors import AgentError
from .gateway_authentication import VerifiedForward


class ConversationActionExecution:
    def __init__(
        self,
        repository: ActionExecutionRepository,
        confirmations: ConversationActions,
        *,
        test_admission: ActionTestAdmission | None = None,
        plugin_admission: PluginRuntimeAdmission | None = None,
    ) -> None:
        self.repository, self.confirmations = repository, confirmations
        self.test_admission = test_admission
        self.plugin_admission = plugin_admission
        self.projections = confirmations.projections
        self.runtime = self.projections.queries.human.runtime
        # Trusted graph wiring only; the same current-authority boundary serves recovery.
        confirmations.executed_authority = self

    def authorize_retained(
        self, invocation: ConfirmedActionInvocation, *, subject: Subject, trace_id: UUID
    ) -> bool:
        """Authorize the original command association without preparing or executing again."""
        with self.repository.transaction():
            link = self.repository.find(invocation.id)
            if link is None:
                return False
            offer = self._current(invocation, subject, trace_id, active=False)
            self._receipt(invocation, offer, link)
            return True

    def admit_dispatch(self, invocation_id: UUID) -> ConfirmedActionInvocation:
        """Trusted dispatch preflight, without enqueuing any command or effect."""
        with self.repository.transaction():
            invocation = self.confirmations.repository.get(invocation_id)
            subject = Subject(invocation.owner_id, SubjectKind.HUMAN)
            with event_context(
                actor_id=subject.id, actor_kind="human", trace_id=invocation.trace_id
            ):
                offer = self._current(invocation, subject, invocation.trace_id, active=True)
                link = self.repository.find(invocation_id)
                if link is None:
                    self.confirmations.get(
                        invocation.id, subject=subject, trace_id=invocation.trace_id
                    )
                else:
                    self._receipt(invocation, offer, link)
                return invocation

    def execute(self, forward: VerifiedForward) -> ConversationActionReceipt:
        forward = VerifiedForward.model_validate(forward.model_dump(mode="json"))
        with self.repository.transaction():
            invocation = self.confirmations.repository.get(forward.invocation_ref)
            if (forward.execution_id, forward.trace_id, forward.mode) != (
                invocation.execution_id,
                invocation.trace_id,
                "action",
            ):
                raise AgentError("action_execution_correlation_conflict")
            subject = Subject(invocation.owner_id, SubjectKind.HUMAN)
            with event_context(
                actor_id=subject.id, actor_kind="human", trace_id=invocation.trace_id
            ):
                offer = self._current(invocation, subject, invocation.trace_id, active=True)
                link = self.repository.find(invocation.id)
                if link is None:
                    # Only first admission needs a newly executable projection. An existing
                    # command later uses current authority plus S3's retained command facts.
                    self.confirmations.get(
                        invocation.id, subject=subject, trace_id=invocation.trace_id
                    )
                    if isinstance(offer.request, StartActionPreparation):
                        command = RuntimeService(
                            self.runtime,
                            self.projections.queries.human.versions,
                            plugin_admission=self.plugin_admission,
                        ).start_from_conversation(
                            BusinessStart(
                                deployment_id=offer.request.target.deployment_id,
                                source="conversation",
                                fields=offer.request.fields,
                                idempotency_key="conversation-action:" + str(invocation.id),
                            ),
                            actor_id=invocation.owner_id,
                            trace_id=invocation.trace_id,
                            confirmation_ref=invocation.id,
                        )
                        instance_id = command.target_id
                    else:
                        actions = self.projections.queries.actions
                        command = actions.submit(
                            offer.request.target.task_id,
                            self._task_request(offer, invocation.id),
                            subject=subject,
                            trace_id=invocation.trace_id,
                        )
                        self.runtime.bind_admission(
                            command.id,
                            DispatchAdmission(
                                authority="conversation_action", reference_id=invocation.id
                            ),
                        )
                        instance_id = actions.commands.command(command.id).instance_id
                    link = ConversationActionExecutionLink(
                        id=uuid4(),
                        invocation_id=invocation.id,
                        invocation_hash=invocation.integrity_hash,
                        offer_id=offer.id,
                        owner_id=invocation.owner_id,
                        command_id=command.id,
                        command_hash=command.request_hash,
                        instance_id=instance_id,
                        trace_id=invocation.trace_id,
                        created_at=datetime.now(UTC),
                        integrity_hash="0" * 64,
                    )
                    link = link.model_copy(
                        update={"integrity_hash": snapshot_hash(link.model_dump(mode="json"))}
                    )
                    self.repository.add(link)
                return self._receipt(invocation, offer, link)

    def receipt(
        self, invocation_id: UUID, *, subject: Subject, trace_id: UUID
    ) -> ConversationActionReceipt:
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.repository.transaction(),
        ):
            invocation = self.confirmations.repository.get(invocation_id)
            offer = self._current(invocation, subject, trace_id, active=False)
            return self._receipt(invocation, offer, self.repository.get(invocation_id))

    def require(self, admission: DispatchAdmission, receipt: CommandReceipt) -> None:
        """S3 worker Port: current stored Human cause, never a service impersonating its owner."""
        try:
            if admission.authority != "conversation_action":
                raise AccessDeniedError()
            invocation = self.confirmations.repository.get(admission.reference_id)
            subject = Subject(invocation.owner_id, SubjectKind.HUMAN)
            with event_context(
                actor_id=subject.id, actor_kind="human", trace_id=invocation.trace_id
            ):
                offer = self._current(invocation, subject, invocation.trace_id, active=True)
                link = self.repository.get(invocation.id)
                current = self._receipt(invocation, offer, link)
                if (
                    receipt != self.runtime.receipt(link.command_id)
                    or receipt.id != current.result.command_ref
                ):
                    raise AccessDeniedError()
        except ValueError as error:
            raise AccessDeniedError() from error

    def _current(
        self,
        invocation: ConfirmedActionInvocation,
        subject: Subject,
        trace_id: UUID,
        *,
        active: bool,
    ) -> ActionOffer:
        if subject.kind is not SubjectKind.HUMAN or subject.id != invocation.owner_id:
            raise AccessDeniedError()
        claim_id = self.repository.test_claim(invocation.id)
        if claim_id is not None:
            if self.test_admission is None:
                raise AccessDeniedError()
            self.test_admission.require(claim_id, invocation)
        conversation = self.confirmations.routing.turns.conversations.get(
            invocation.conversation_id, subject=subject, trace_id=trace_id
        )
        if active and conversation.status != "active":
            raise AgentError("conversation_not_active")
        offer = self.confirmations.repository.offer(invocation.offer_id)
        if (
            offer.integrity_hash != invocation.offer_hash
            or offer.owner_id != invocation.owner_id
            or offer.conversation_id != invocation.conversation_id
            or offer.turn_id != invocation.turn_id
            or offer.capability != invocation.capability
            or (conversation.agent_version_id, conversation.agent_hash)
            != (invocation.agent_version_id, invocation.agent_hash)
            or (active and conversation.revision != offer.conversation_revision)
        ):
            raise AgentError("action_execution_source_conflict")
        reference = invocation.capability
        candidate = self.projections.publications.resolve_available(reference.publication_id)
        if (
            candidate.id,
            candidate.digest,
            candidate.business_hash,
            candidate.mapping.business_id,
            candidate.mapping.business_version_id,
            candidate.declaration.id,
            candidate.declaration.version,
            candidate.mapping.operation,
        ) != (
            reference.candidate_id,
            reference.digest,
            reference.business_hash,
            reference.business_id,
            reference.business_version_id,
            reference.capability_id,
            reference.capability_version,
            offer.request.target.kind,
        ) or candidate.declaration.kind != "Action":
            raise AgentError("action_execution_source_conflict")
        if isinstance(offer.request, StartActionPreparation):
            deployment = self.runtime.deployment(offer.request.target.deployment_id)
            owner: Subject | None = subject
            self.projections.queries.human.authorization.require_start(
                subject, deployment, trace_id
            )
        else:
            actions = self.projections.queries.actions
            link = self.repository.find(invocation.id)
            task = (
                actions.commands.command(link.command_id).before
                if link is not None
                else actions.human.tasks.task(offer.request.target.task_id)
            )
            instance = self.runtime.instance(task.instance_id)
            deployment = self.runtime.deployment(instance.deployment_id)
            if (
                task.id != offer.request.target.task_id
                or task.revision != offer.request.expected_task_revision
                or task.node_id != candidate.mapping.node_id
                or (instance.business_id, instance.version_id)
                != (reference.business_id, reference.business_version_id)
            ):
                raise AgentError("action_execution_source_conflict")
            owners = tuple(
                participant.user_id
                for participant in task.participants
                if participant.placement == "original"
                and participant.state not in ("completed", "closed")
            )
            owner = Subject(owners[0], SubjectKind.HUMAN) if len(owners) == 1 else None
            if link is None:
                actions.validate(
                    task,
                    instance,
                    self._task_request(offer, invocation.id),
                    subject,
                    trace_id,
                    validate_inputs=False,
                )
            else:
                # Recheck current authority against the command's retained before-state,
                # not a new executable projection of an already completed task.
                actions.receipt(link.command_id, subject=subject, trace_id=trace_id)
        self.projections.authority.require(
            subject,
            candidate.declaration,
            ResourceFacts(
                "business_capability",
                PermissionDomain.BUSINESS,
                candidate.declaration.id,
                environment="TEST",
                business_id=reference.business_id,
                business_version_id=reference.business_version_id,
                owner=owner,
            ),
            trace_id,
        )
        if (deployment.business_id, deployment.version_id, deployment.snapshot_hash) != (
            reference.business_id,
            reference.business_version_id,
            reference.business_hash,
        ):
            raise AgentError("action_execution_source_conflict")
        return offer

    def _task_request(self, offer: ActionOffer, invocation_id: UUID) -> TaskActionRequest:
        if not isinstance(offer.request, TaskActionPreparation):
            raise AgentError("action_execution_source_conflict")
        candidate = self.projections.publications.resolve_available(offer.capability.publication_id)
        action = candidate.mapping.task_action
        if candidate.mapping.operation != "task_action" or action is None:
            raise AgentError("action_execution_source_conflict")
        return TaskActionRequest(
            action=action,
            expected_revision=offer.request.expected_task_revision,
            idempotency_key="conversation-action:" + str(invocation_id),
            confirmed=True,
            target_user_id=offer.request.target_user_id,
            comment=offer.request.comment,
            fields=offer.request.fields,
        )

    def _receipt(
        self,
        invocation: ConfirmedActionInvocation,
        offer: ActionOffer,
        link: ConversationActionExecutionLink,
    ) -> ConversationActionReceipt:
        command = self.runtime.receipt(link.command_id)
        instance = self.runtime.instance(link.instance_id)
        if isinstance(offer.request, StartActionPreparation):
            kind, target_id = "start", instance.id
            if (instance.source, instance.applicant_id, instance.deployment_id) != (
                "conversation",
                invocation.owner_id,
                offer.request.target.deployment_id,
            ):
                raise AgentError("action_execution_source_conflict")
        else:
            kind, target_id = "task", offer.request.target.task_id
            saved = self.projections.queries.actions.commands.command(command.id)
            if (
                saved.instance_id != instance.id
                or saved.before.id != target_id
                or saved.before.revision != offer.request.expected_task_revision
                or saved.request != self._task_request(offer, invocation.id)
            ):
                raise AgentError("action_execution_source_conflict")
        if (
            link.invocation_id != invocation.id
            or link.invocation_hash != invocation.integrity_hash
            or link.offer_id != offer.id
            or link.owner_id != invocation.owner_id
            or link.trace_id != invocation.trace_id
            or (
                command.kind,
                command.actor_id,
                command.target_id,
                command.request_hash,
                command.business_id,
                command.version_id,
                command.trace_id,
            )
            != (
                kind,
                invocation.owner_id,
                target_id,
                link.command_hash,
                invocation.capability.business_id,
                invocation.capability.business_version_id,
                invocation.trace_id,
            )
            or self.runtime.admission(command.id)
            != DispatchAdmission(authority="conversation_action", reference_id=invocation.id)
        ):
            raise AgentError("action_execution_source_conflict")
        return ConversationActionReceipt(
            invocation_ref=invocation.id,
            execution_id=invocation.execution_id,
            trace_id=invocation.trace_id,
            result_ref=link.id,
            result=ActionCommandResult(command_ref=command.id, state=command.state),
        )
