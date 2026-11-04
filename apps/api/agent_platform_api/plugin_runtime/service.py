"""Explicit notification activation and atomic, source-verified local delivery."""

from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID, uuid4

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import Blueprint
from agent_platform_api.events.delivery import EventDispatcher, EventEnvelope
from agent_platform_api.persistence.delivery_repository import PostgresDeliveryRepository
from agent_platform_api.persistence.notification_runtime import PostgresNotificationRuntime
from agent_platform_api.plugins.domain import digest
from agent_platform_api.runtime.domain import WorkflowDeployment
from agent_platform_api.runtime.service import RuntimeService
from agent_platform_api.runtime.task_action_service import TaskActionService

from .authority import NotificationAuthority
from .domain import (
    ActivateNotificationRuntime,
    NotificationActivation,
    NotificationBindingSnapshot,
    NotificationIntent,
    NotificationOccurrence,
    PluginRuntimeError,
)
from .qualification import PROFILE, NotificationQualification
from .records import (
    ChangeRuntimeControl,
    InboxItem,
    NotificationRead,
    RuntimeControl,
    RuntimeView,
    seal,
)


def consumer_name(activation: UUID, service: UUID) -> str:
    return f"local-notification:{activation}:{service}"


class NotificationConsumer:
    version = 1

    def __init__(self, application: "NotificationRuntimeService", activation: UUID, service: UUID):
        self.application, self.activation, self.service = application, activation, service
        self.name = consumer_name(activation, service)

    def consume(self, event: EventEnvelope) -> None:
        self.application.consume(self.activation, self.service, event)


class NotificationRuntimeService:
    def __init__(
        self,
        repository: PostgresNotificationRuntime,
        runtime: RuntimeService,
        tasks: TaskActionService,
        authority: NotificationAuthority,
        qualification: NotificationQualification,
        delivery: PostgresDeliveryRepository,
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.repository, self.runtime, self.tasks = repository, runtime, tasks
        self.authority, self.qualification, self.delivery, self.clock = (
            authority,
            qualification,
            delivery,
            clock,
        )

    def _blueprint(self, deployment: WorkflowDeployment) -> Blueprint:
        version = self.runtime.versions.version(deployment.business_id, deployment.version_id)
        if deployment.snapshot_hash != version.integrity_hash:
            raise PluginRuntimeError("notification_snapshot_mismatch")
        return version.blueprint

    def activate(
        self, business: UUID, request: ActivateNotificationRuntime, actor: Subject, trace: UUID
    ) -> RuntimeView:
        with self.repository.transaction():
            deployment = self.runtime.repository.deployment(request.deployment_id)
            if deployment.business_id != business or deployment.version_id != request.version_id:
                raise PluginRuntimeError("notification_deployment_mismatch")
            self.authority.require(actor, "activate", deployment, trace)
            blueprint = self._blueprint(deployment)
            qualified = self.qualification.resolve(blueprint)
            if (
                not deployment.definition_id
                or not deployment.engine_deployment_id
                or blueprint.plugin_runtime is None
            ):
                raise PluginRuntimeError("notification_deployment_not_ready")
            if (
                request.snapshot_hash != deployment.snapshot_hash
                or request.configuration_digest != digest(blueprint.plugin_runtime)
            ):
                raise PluginRuntimeError("notification_configuration_changed")
            request_digest = digest(request)
            previous = self.repository.activation_receipt(actor.id, request.idempotency_key)
            if previous:
                if previous.request_digest != request_digest or previous.business_id != business:
                    raise PluginRuntimeError("notification_idempotency_conflict")
                return RuntimeView(
                    activation=previous, control=self.repository.control(previous.id)
                )
            if self.repository.for_deployment(deployment.id):
                raise PluginRuntimeError("notification_already_activated")
            now = self.clock()
            activation = seal(
                NotificationActivation,
                id=uuid4(),
                business_id=business,
                version_id=deployment.version_id,
                deployment_id=deployment.id,
                snapshot_hash=deployment.snapshot_hash,
                configuration_digest=request.configuration_digest,
                profile=PROFILE,
                bindings=tuple(
                    NotificationBindingSnapshot(
                        binding=q.binding,
                        manifest_digest=q.manifest.configuration_digest,
                        channel_digest=q.channel.configuration_digest,
                    )
                    for q in qualified
                ),
                actor_id=actor.id,
                trace_id=trace,
                idempotency_key=request.idempotency_key,
                request_digest=request_digest,
                reason=request.reason,
                created_at=now,
            )
            self.repository.save_activation(activation)
            control = seal(
                RuntimeControl,
                id=uuid4(),
                activation_id=activation.id,
                revision=1,
                enabled=True,
                actor_id=actor.id,
                trace_id=trace,
                idempotency_key=request.idempotency_key,
                request_digest=request_digest,
                reason=request.reason,
                created_at=now,
            )
            self.repository.save_control(control)
            for service in sorted(
                {q.binding.service_identity.resource_id for q in qualified}, key=str
            ):
                consumer = NotificationConsumer(self, activation.id, service)
                dispatcher = EventDispatcher(self.delivery, (consumer,))
                subscription = dispatcher.register(
                    consumer=consumer.name,
                    version=1,
                    stream="workflow",
                    actor_id=actor.id,
                    trace_id=trace,
                )
                self.repository.link(activation.id, service, subscription)
            return RuntimeView(activation=activation, control=control)

    def get(self, activation_id: UUID, actor: Subject, trace: UUID) -> RuntimeView:
        with self.repository.transaction():
            activation = self.repository.activation(activation_id)
            deployment = self.runtime.repository.deployment(activation.deployment_id)
            self.authority.require(actor, "read", deployment, trace, owner=activation.actor_id)
            return RuntimeView(
                activation=activation, control=self.repository.control(activation_id)
            )

    def change(
        self, identity: UUID, request: ChangeRuntimeControl, actor: Subject, trace: UUID
    ) -> RuntimeView:
        with self.repository.transaction():
            activation = self.repository.activation(identity)
            deployment = self.runtime.repository.deployment(activation.deployment_id)
            action = "resume" if request.enabled else "suspend"
            self.authority.require(actor, action, deployment, trace, owner=activation.actor_id)
            previous = self.repository.control_receipt(actor.id, request.idempotency_key)
            if previous:
                if previous.activation_id != identity or previous.request_digest != digest(request):
                    raise PluginRuntimeError("notification_idempotency_conflict")
                return RuntimeView(activation=activation, control=previous)
            current = self.repository.control(identity)
            if current.revision != request.expected_revision or current.enabled == request.enabled:
                raise PluginRuntimeError("notification_control_changed")
            if request.enabled:
                self._qualified(activation)
            updated = seal(
                RuntimeControl,
                id=uuid4(),
                activation_id=identity,
                revision=current.revision + 1,
                enabled=request.enabled,
                actor_id=actor.id,
                trace_id=trace,
                idempotency_key=request.idempotency_key,
                request_digest=digest(request),
                reason=request.reason,
                created_at=self.clock(),
            )
            self.repository.save_control(updated)
            if request.enabled:
                for activation_id, service, subscription in self.repository.subscriptions():
                    if activation_id != identity:
                        continue
                    dispatcher = EventDispatcher(
                        self.delivery, (NotificationConsumer(self, identity, service),)
                    )
                    for item in dispatcher.deliveries(subscription):
                        if item.state == "dead":
                            dispatcher.recover(
                                subscription,
                                item.id,
                                expected_revision=item.revision,
                                actor_id=actor.id,
                                trace_id=trace,
                            )
            return RuntimeView(activation=activation, control=updated)

    def _qualified(self, activation: NotificationActivation) -> Blueprint:
        deployment = self.runtime.repository.deployment(activation.deployment_id)
        blueprint = self._blueprint(deployment)
        current = self.qualification.resolve(blueprint)
        bindings = tuple(
            NotificationBindingSnapshot(
                binding=q.binding,
                manifest_digest=q.manifest.configuration_digest,
                channel_digest=q.channel.configuration_digest,
            )
            for q in current
        )
        if (
            bindings != activation.bindings
            or blueprint.plugin_runtime is None
            or digest(blueprint.plugin_runtime) != activation.configuration_digest
        ):
            raise PluginRuntimeError("notification_dependencies_changed")
        return blueprint

    def admit(self, deployment: WorkflowDeployment, *, start: bool) -> None:
        with self.repository.transaction():
            blueprint = self._blueprint(deployment)
            self.qualification.resolve(blueprint)
            if start:
                activation = self.repository.for_deployment(deployment.id)
                if activation is None or not self.repository.control(activation.id).enabled:
                    raise PluginRuntimeError("notification_activation_required")
                self._qualified(activation)

    def consume(self, activation_id: UUID, service_id: UUID, envelope: EventEnvelope) -> None:
        with self.repository.transaction():
            if envelope.stream != "workflow":
                raise PluginRuntimeError("notification_source_stream_mismatch")
            event = self.repository.source(envelope.id)
            if event is None:
                raise PluginRuntimeError("notification_source_missing")
            if event.event_type != "task.completed":
                return
            activation = self.repository.activation(activation_id)
            if (event.business_id, event.version_id) != (
                activation.business_id,
                activation.version_id,
            ) or event.occurred_at <= activation.created_at:
                return
            if not self.repository.control(activation_id).enabled:
                raise PluginRuntimeError("notification_runtime_suspended")
            if (
                not event.instance_id
                or not event.command_id
                or event.source != "human"
                or event.error_code
            ):
                raise PluginRuntimeError("notification_task_source_invalid")
            instance = self.runtime.repository.instance(event.instance_id)
            if instance.deployment_id != activation.deployment_id:
                return
            self._qualified(activation)
            deployment = self.runtime.repository.deployment(activation.deployment_id)
            worker = Subject(service_id, SubjectKind.SERVICE)
            self.authority.require(worker, "reconcile", deployment, event.trace_id)
            self.tasks.human.authorization.require_instance_read(worker, instance, event.trace_id)
            command = self.runtime.repository.receipt(event.command_id)
            task = self.tasks.human.tasks.task(event.aggregate_id)
            if (
                command.kind != "task"
                or command.state != "succeeded"
                or command.target_id != task.id
                or task.state != "completed"
                or task.instance_id != instance.id
                or task.revision != event.revision
            ):
                raise PluginRuntimeError("notification_task_source_invalid")
            for frozen in activation.bindings:
                binding = frozen.binding
                if (
                    binding.service_identity.resource_id != service_id
                    or binding.node_id != task.node_id
                ):
                    continue
                if self.repository.existing_occurrence(
                    activation_id, binding.id, task.id, command.id
                ):
                    continue
                recipient_kind = next(p.value for p in binding.parameters if p.name == "recipient")
                recipient = (
                    instance.applicant_id if recipient_kind == "applicant" else command.actor_id
                )
                eligible = True
                try:
                    self.authority.recipient(
                        Subject(recipient, SubjectKind.HUMAN), task.id, event.trace_id
                    )
                except AccessDeniedError:
                    eligible = False
                now = self.clock()
                occurrence = seal(
                    NotificationOccurrence,
                    id=uuid4(),
                    activation_id=activation_id,
                    business_id=activation.business_id,
                    version_id=activation.version_id,
                    deployment_id=activation.deployment_id,
                    binding_id=binding.id,
                    source_event_id=event.id,
                    command_id=command.id,
                    instance_id=instance.id,
                    task_id=task.id,
                    terminal_revision=event.revision,
                    service_id=service_id,
                    trace_id=event.trace_id,
                    created_at=now,
                )
                assert binding.channel is not None
                intent = seal(
                    NotificationIntent,
                    id=uuid4(),
                    occurrence_id=occurrence.id,
                    instance_id=instance.id,
                    task_id=task.id,
                    channel_id=binding.channel.resource_id,
                    channel_version=int(binding.channel.version),
                    recipient_id=recipient,
                    state="queued" if eligible else "blocked",
                    blocked_reason=None if eligible else "recipient_access_denied",
                    created_at=now,
                )
                self.repository.save_occurrence(occurrence, intent)

    def inbox_item(self, identity: UUID, actor: Subject, trace: UUID) -> InboxItem:
        with self.repository.transaction():
            intent = self.repository.intent(identity)
            if (
                actor.kind != SubjectKind.HUMAN
                or intent.recipient_id != actor.id
                or intent.state != "queued"
            ):
                raise AccessDeniedError()
            occurrence = self.repository.occurrence(intent.occurrence_id)
            deployment = self.runtime.repository.deployment(occurrence.deployment_id)
            self.authority.require(
                actor,
                "read",
                deployment,
                trace,
                resource="notification_intent",
                identity=intent.id,
                owner=actor.id,
            )
            self.authority.recipient(actor, intent.task_id, trace)
            blueprint = self._blueprint(deployment)
            assert blueprint.workflow is not None
            node = next(
                n
                for n in blueprint.workflow.nodes
                if n.id == self.tasks.human.tasks.task(intent.task_id).node_id
            )
            event = self.repository.source(occurrence.source_event_id)
            return InboxItem(
                intent=intent,
                occurrence=occurrence,
                business_name=blueprint.metadata.name,
                node_name=node.name,
                outcome=event.outcome if event else None,
                read=self.repository.read(intent.id, actor.id),
            )

    def mark_read(self, identity: UUID, key: UUID, actor: Subject, trace: UUID) -> NotificationRead:
        with self.repository.transaction():
            item = self.inbox_item(identity, actor, trace)
            original = self.repository.read_receipt(actor.id, key)
            if original is not None and original.intent_id != identity:
                raise PluginRuntimeError("notification_idempotency_conflict")
            if item.read:
                return item.read
            value = seal(
                NotificationRead,
                id=uuid4(),
                intent_id=identity,
                actor_id=actor.id,
                trace_id=trace,
                idempotency_key=key,
                created_at=self.clock(),
            )
            self.repository.save_read(value)
            return value
