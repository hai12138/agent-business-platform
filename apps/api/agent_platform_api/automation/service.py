"""Explicit SLA activation, original task event capture and current local inbox effects."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import Blueprint, Definition
from agent_platform_api.events.delivery import EventDispatcher, EventEnvelope
from agent_platform_api.persistence.delivery_repository import PostgresDeliveryRepository
from agent_platform_api.persistence.notification_runtime import PostgresNotificationRuntime
from agent_platform_api.persistence.sla_runtime import PostgresSlaRuntime
from agent_platform_api.plugin_runtime.authority import NotificationAuthority
from agent_platform_api.plugin_runtime.domain import ActivateNotificationRuntime, PluginRuntimeError
from agent_platform_api.plugin_runtime.records import ChangeRuntimeControl, RuntimeControl, seal
from agent_platform_api.plugins.calendar_domain import CalendarCalculation
from agent_platform_api.plugins.domain import digest
from agent_platform_api.runtime.domain import WorkflowDeployment
from agent_platform_api.runtime.service import RuntimeService
from agent_platform_api.runtime.task_action_service import TaskActionService

from .domain import SlaActivation, SlaBindingSnapshot, SlaNotice, SlaOccurrence, SlaRead
from .qualification import LocalAutomationQualification, QualifiedSla
from .timers import TimerState


class SlaRuntimeView(Definition):
    activation: SlaActivation
    control: RuntimeControl


class SlaInboxItem(Definition):
    notice: SlaNotice
    occurrence: SlaOccurrence
    timer: TimerState
    read: SlaRead | None
    business_name: str
    node_name: str
    transport: Literal["platform_inbox"] = "platform_inbox"
    external_delivery: Literal[False] = False


class SlaConsumer:
    version = 1

    def __init__(self, service: "SlaRuntimeService", activation: UUID, principal: UUID):
        self.service, self.activation, self.principal = service, activation, principal
        self.name = f"local-sla:{activation}:{principal}"

    def consume(self, event: EventEnvelope) -> None:
        self.service.consume(self.activation, self.principal, event)


def snapshot(q: QualifiedSla) -> SlaBindingSnapshot:
    return SlaBindingSnapshot(
        binding=q.binding,
        manifest_digest=q.manifest.configuration_digest,
        channel_digest=q.channel.configuration_digest,
        calendar_digest=q.calendar.configuration_digest if q.calendar else None,
    )


class SlaRuntimeService:
    def __init__(
        self,
        repository: PostgresSlaRuntime,
        runtime: RuntimeService,
        tasks: TaskActionService,
        authority: NotificationAuthority,
        qualification: LocalAutomationQualification,
        delivery: PostgresDeliveryRepository,
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.repository, self.runtime, self.tasks, self.authority = (
            repository,
            runtime,
            tasks,
            authority,
        )
        self.qualification, self.delivery, self.clock = qualification, delivery, clock
        self.sources = PostgresNotificationRuntime(repository.dsn)

    def blueprint(self, deployment: WorkflowDeployment) -> Blueprint:
        version = self.runtime.versions.version(deployment.business_id, deployment.version_id)
        if version.integrity_hash != deployment.snapshot_hash:
            raise PluginRuntimeError("sla_snapshot_mismatch")
        return version.blueprint

    def activate(
        self, business: UUID, request: ActivateNotificationRuntime, actor: Subject, trace: UUID
    ) -> SlaRuntimeView:
        with self.repository.transaction():
            deployment = self.runtime.repository.deployment(request.deployment_id)
            if deployment.business_id != business or deployment.version_id != request.version_id:
                raise PluginRuntimeError("sla_deployment_mismatch")
            self.authority.require(actor, "activate", deployment, trace)
            blueprint = self.blueprint(deployment)
            qualified = self.qualification.resolve_sla(blueprint)
            assert blueprint.plugin_runtime is not None
            if not qualified or not deployment.definition_id or not deployment.engine_deployment_id:
                raise PluginRuntimeError("sla_ready_deployment_required")
            if (
                request.snapshot_hash != deployment.snapshot_hash
                or request.configuration_digest != digest(blueprint.plugin_runtime)
            ):
                raise PluginRuntimeError("sla_configuration_changed")
            previous = self.repository.receipt(actor.id, request.idempotency_key)
            if previous:
                if (
                    not isinstance(previous, SlaActivation)
                    or previous.business_id != business
                    or previous.request_digest != digest(request)
                ):
                    raise PluginRuntimeError("sla_idempotency_conflict")
                return SlaRuntimeView(
                    activation=previous, control=self.repository.control(previous.id)
                )
            if self.repository.for_deployment(deployment.id):
                raise PluginRuntimeError("sla_already_activated")
            now = self.clock()
            activation = seal(
                SlaActivation,
                id=uuid4(),
                business_id=business,
                version_id=deployment.version_id,
                deployment_id=deployment.id,
                snapshot_hash=deployment.snapshot_hash,
                configuration_digest=request.configuration_digest,
                bindings=tuple(snapshot(q) for q in qualified),
                actor_id=actor.id,
                trace_id=trace,
                idempotency_key=request.idempotency_key,
                request_digest=digest(request),
                reason=request.reason,
                created_at=now,
            )
            self.repository.insert("sla_activation", activation)
            control = seal(
                RuntimeControl,
                id=uuid4(),
                activation_id=activation.id,
                revision=1,
                enabled=True,
                actor_id=actor.id,
                trace_id=trace,
                idempotency_key=request.idempotency_key,
                request_digest=digest(request),
                reason=request.reason,
                created_at=now,
            )
            self.repository.insert("sla_control", control)
            for principal in sorted(
                {q.binding.service_identity.resource_id for q in qualified}, key=str
            ):
                consumer = SlaConsumer(self, activation.id, principal)
                subscription = EventDispatcher(self.delivery, (consumer,)).register(
                    consumer=consumer.name,
                    version=1,
                    stream="workflow",
                    actor_id=actor.id,
                    trace_id=trace,
                )
                self.repository.link(activation.id, principal, subscription)
            return SlaRuntimeView(activation=activation, control=control)

    def qualified(self, activation: SlaActivation) -> tuple[QualifiedSla, ...]:
        blueprint = self.blueprint(self.runtime.repository.deployment(activation.deployment_id))
        values = self.qualification.resolve_sla(blueprint)
        assert blueprint.plugin_runtime is not None
        if (
            tuple(snapshot(q) for q in values) != activation.bindings
            or digest(blueprint.plugin_runtime) != activation.configuration_digest
        ):
            raise PluginRuntimeError("sla_dependencies_changed")
        return values

    def admit(self, deployment: WorkflowDeployment, *, start: bool) -> None:
        with self.repository.transaction():
            if not self.qualification.resolve_sla(self.blueprint(deployment)):
                return
            if start:
                activation = self.repository.for_deployment(deployment.id)
                if activation is None or not self.repository.control(activation.id).enabled:
                    raise PluginRuntimeError("sla_activation_required")
                self.qualified(activation)

    def get(self, identity: UUID, actor: Subject, trace: UUID) -> SlaRuntimeView:
        with self.repository.transaction():
            activation = self.repository.activation(identity)
            self.authority.require(
                actor,
                "read",
                self.runtime.repository.deployment(activation.deployment_id),
                trace,
                owner=activation.actor_id,
            )
            return SlaRuntimeView(activation=activation, control=self.repository.control(identity))

    def change(
        self, identity: UUID, request: ChangeRuntimeControl, actor: Subject, trace: UUID
    ) -> SlaRuntimeView:
        with self.repository.transaction():
            activation = self.repository.activation(identity)
            self.authority.require(
                actor,
                "resume" if request.enabled else "suspend",
                self.runtime.repository.deployment(activation.deployment_id),
                trace,
                owner=activation.actor_id,
            )
            previous = self.repository.receipt(actor.id, request.idempotency_key, control=True)
            if previous:
                if (
                    not isinstance(previous, RuntimeControl)
                    or previous.activation_id != identity
                    or previous.request_digest != digest(request)
                ):
                    raise PluginRuntimeError("sla_idempotency_conflict")
                return SlaRuntimeView(activation=activation, control=previous)
            before = self.repository.control(identity)
            if before.revision != request.expected_revision or before.enabled == request.enabled:
                raise PluginRuntimeError("sla_control_changed")
            if request.enabled:
                self.qualified(activation)
            control = seal(
                RuntimeControl,
                id=uuid4(),
                activation_id=identity,
                revision=before.revision + 1,
                enabled=request.enabled,
                actor_id=actor.id,
                trace_id=trace,
                idempotency_key=request.idempotency_key,
                request_digest=digest(request),
                reason=request.reason,
                created_at=self.clock(),
            )
            self.repository.insert("sla_control", control)
            if request.enabled:
                for aid, principal, sub in self.repository.subscriptions():
                    if aid != identity:
                        continue
                    dispatcher = EventDispatcher(
                        self.delivery, (SlaConsumer(self, aid, principal),)
                    )
                    for item in dispatcher.deliveries(sub):
                        if item.state == "dead":
                            dispatcher.recover(
                                sub,
                                item.id,
                                expected_revision=item.revision,
                                actor_id=actor.id,
                                trace_id=trace,
                            )
            return SlaRuntimeView(activation=activation, control=control)

    def consume(self, identity: UUID, principal: UUID, envelope: EventEnvelope) -> None:
        with self.repository.transaction():
            if envelope.stream != "workflow":
                raise PluginRuntimeError("sla_source_stream_mismatch")
            event = self.sources.source(envelope.id)
            if event is None:
                raise PluginRuntimeError("sla_source_missing")
            if event.event_type != "task.created":
                return
            activation = self.repository.activation(identity)
            if (event.business_id, event.version_id) != (
                activation.business_id,
                activation.version_id,
            ) or event.occurred_at <= activation.created_at:
                return
            if (
                event.instance_id is None
                or event.source != "engine"
                or event.command_id is not None
            ):
                raise PluginRuntimeError("sla_task_source_invalid")
            instance = self.runtime.repository.instance(event.instance_id)
            if instance.deployment_id != activation.deployment_id:
                return
            if not self.repository.control(identity).enabled:
                raise PluginRuntimeError("sla_runtime_suspended")
            values = self.qualified(activation)
            worker = Subject(principal, SubjectKind.SERVICE)
            deployment = self.runtime.repository.deployment(activation.deployment_id)
            self.authority.require(worker, "reconcile", deployment, event.trace_id)
            self.tasks.human.authorization.require_instance_read(worker, instance, event.trace_id)
            task = self.tasks.human.tasks.task(event.aggregate_id)
            if (
                task.instance_id != instance.id
                or task.node_id != event.node_id
                or task.created_at != event.occurred_at
            ):
                raise PluginRuntimeError("sla_task_source_invalid")
            for q in values:
                b = q.binding
                if b.service_identity.resource_id != principal or b.node_id != task.node_id:
                    continue
                if self.repository.existing(identity, b.id, task.id):
                    continue
                result = None
                if q.calendar:
                    config = q.calendar.configuration.calendar
                    if config is None:
                        raise PluginRuntimeError("sla_calendar_missing")
                    result = self.qualification.calendar.calculate(
                        config,
                        CalendarCalculation(start=task.created_at, working_seconds=q.minutes * 60),
                    )
                due = result.due if result else task.created_at + timedelta(minutes=q.minutes)
                now = self.clock()
                occurrence = seal(
                    SlaOccurrence,
                    id=uuid4(),
                    activation_id=identity,
                    binding_id=b.id,
                    source_event_id=event.id,
                    instance_id=instance.id,
                    task_id=task.id,
                    node_id=task.node_id,
                    service_id=principal,
                    trace_id=event.trace_id,
                    started_at=task.created_at,
                    due=due,
                    calendar_result=result,
                    created_at=now,
                )
                self.repository.insert("sla_occurrence", occurrence)
                self.repository.insert(
                    "sla_timer_state",
                    seal(
                        TimerState,
                        id=uuid4(),
                        occurrence_id=occurrence.id,
                        revision=1,
                        phase="queued",
                        created_at=now,
                    ),
                )

    def guard(self, identity: UUID) -> Literal["active", "paused", "suppressed"]:
        with self.repository.transaction():
            occurrence = self.repository.occurrence(identity)
            activation = self.repository.activation(occurrence.activation_id)
            if not self.repository.control(activation.id).enabled:
                return "paused"
            self.qualified(activation)
            worker = Subject(occurrence.service_id, SubjectKind.SERVICE)
            deployment = self.runtime.repository.deployment(activation.deployment_id)
            self.authority.require(worker, "reconcile", deployment, occurrence.trace_id)
            instance = self.runtime.repository.instance(occurrence.instance_id)
            self.tasks.human.authorization.require_instance_read(
                worker, instance, occurrence.trace_id
            )
            task = self.tasks.human.tasks.task(occurrence.task_id)
            if task.state in ("completed", "cancelled") or instance.workflow_state in (
                "completed",
                "cancelled",
            ):
                return "suppressed"
            return "active"

    def deliver(self, identity: UUID) -> SlaNotice | None:
        with self.repository.transaction():
            previous = self.repository.notice_for(identity)
            if previous:
                return previous
            state = self.repository.state(identity)
            if state.phase != "fired":
                return None
            decision = self.guard(identity)
            if decision == "paused":
                return None
            occurrence = self.repository.occurrence(identity)
            activation = self.repository.activation(occurrence.activation_id)
            binding = next(
                q.binding
                for q in self.qualified(activation)
                if q.binding.id == occurrence.binding_id
            )
            instance = self.runtime.repository.instance(occurrence.instance_id)
            eligible = decision == "active"
            try:
                self.authority.recipient(
                    Subject(instance.applicant_id, SubjectKind.HUMAN),
                    occurrence.task_id,
                    occurrence.trace_id,
                )
            except AccessDeniedError:
                eligible = False
            assert binding.channel is not None
            notice = seal(
                SlaNotice,
                id=uuid4(),
                occurrence_id=identity,
                timer_state_id=state.id,
                recipient_id=instance.applicant_id,
                channel_id=binding.channel.resource_id,
                channel_version=int(binding.channel.version),
                state="queued" if eligible else "blocked",
                created_at=self.clock(),
            )
            self.repository.insert("sla_notice", notice)
            return notice

    def inbox_item(self, identity: UUID, actor: Subject, trace: UUID) -> SlaInboxItem:
        with self.repository.transaction():
            notice = self.repository.notice(identity)
            if (
                actor.kind != SubjectKind.HUMAN
                or notice.recipient_id != actor.id
                or notice.state != "queued"
            ):
                raise AccessDeniedError()
            occurrence = self.repository.occurrence(notice.occurrence_id)
            activation = self.repository.activation(occurrence.activation_id)
            deployment = self.runtime.repository.deployment(activation.deployment_id)
            self.authority.require(
                actor,
                "read",
                deployment,
                trace,
                resource="notification_intent",
                identity=notice.id,
                owner=actor.id,
            )
            self.authority.recipient(actor, occurrence.task_id, trace)
            blueprint = self.blueprint(deployment)
            node = (
                next(n for n in blueprint.workflow.nodes if n.id == occurrence.node_id)
                if blueprint.workflow
                else None
            )
            return SlaInboxItem(
                notice=notice,
                occurrence=occurrence,
                timer=self.repository.state(occurrence.id),
                read=self.repository.read(notice.id),
                business_name=blueprint.metadata.name,
                node_name=node.name if node else occurrence.node_id,
            )

    def mark_read(self, identity: UUID, key: UUID, actor: Subject, trace: UUID) -> SlaRead:
        with self.repository.transaction():
            item = self.inbox_item(identity, actor, trace)
            if item.read:
                return item.read
            value = seal(
                SlaRead,
                id=uuid4(),
                notice_id=identity,
                actor_id=actor.id,
                trace_id=trace,
                idempotency_key=key,
                created_at=self.clock(),
            )
            self.repository.insert("sla_read", value)
            return value
