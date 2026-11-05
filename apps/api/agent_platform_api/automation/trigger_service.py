"""Explicit Human trigger consent and trusted sources enqueue the existing Runtime command."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid4

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import Definition
from agent_platform_api.events.delivery import EventDispatcher, EventEnvelope
from agent_platform_api.persistence.trigger_runtime import PostgresTriggerRuntime
from agent_platform_api.plugin_runtime.domain import PluginRuntimeError
from agent_platform_api.plugin_runtime.records import ChangeRuntimeControl, RuntimeControl, seal
from agent_platform_api.plugins.domain import digest
from agent_platform_api.runtime.admission import DispatchAdmission
from agent_platform_api.runtime.domain import BusinessStart, CommandReceipt
from agent_platform_api.runtime.fields import start_required_ids, validate_fields

from .service import SlaRuntimeService
from .timers import TimerState
from .trigger_domain import (
    ActivateTriggers,
    TriggerActivation,
    TriggerBindingSnapshot,
    TriggerOccurrence,
    TriggerStartLink,
)
from .trigger_qualification import LocalTriggerQualification, QualifiedTrigger


class TriggerView(Definition):
    activation: TriggerActivation
    control: RuntimeControl


def snapshot(q: QualifiedTrigger) -> TriggerBindingSnapshot:
    return TriggerBindingSnapshot(
        binding=q.spec.binding,
        definition=q.spec.definition,
        manifest_digest=q.manifest.configuration_digest,
    )


class TriggerConsumer:
    version = 1

    def __init__(self, service: "TriggerRuntimeService", activation: UUID, principal: UUID):
        self.service, self.activation, self.principal = service, activation, principal
        self.name = f"local-trigger:{activation}:{principal}"

    def consume(self, envelope: EventEnvelope) -> None:
        self.service.consume(self.activation, self.principal, envelope)


class TriggerRuntimeService:
    def __init__(
        self,
        repository: PostgresTriggerRuntime,
        sla: SlaRuntimeService,
        qualification: LocalTriggerQualification,
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ):
        self.repository, self.sla, self.qualification, self.clock = (
            repository,
            sla,
            qualification,
            clock,
        )
        self.runtime, self.tasks, self.authority, self.delivery = (
            sla.runtime,
            sla.tasks,
            sla.authority,
            sla.delivery,
        )

    def activate(
        self, business: UUID, request: ActivateTriggers, actor: Subject, trace: UUID
    ) -> TriggerView:
        with self.repository.transaction():
            deployment = self.runtime.repository.deployment(request.deployment_id)
            if request.applicant_id != actor.id or actor.kind != SubjectKind.HUMAN:
                raise AccessDeniedError()
            if deployment.business_id != business or deployment.version_id != request.version_id:
                raise PluginRuntimeError("trigger_deployment_mismatch")
            self.authority.require(actor, "activate", deployment, trace)
            self.tasks.human.authorization.require_start(actor, deployment, trace)
            blueprint = self.sla.blueprint(deployment)
            qualified = self.qualification.resolve_triggers(blueprint)
            if not qualified or not deployment.definition_id or not deployment.engine_deployment_id:
                raise PluginRuntimeError("trigger_ready_deployment_required")
            assert blueprint.plugin_runtime is not None
            if (
                request.snapshot_hash != deployment.snapshot_hash
                or request.configuration_digest != digest(blueprint.plugin_runtime)
            ):
                raise PluginRuntimeError("trigger_snapshot_changed")
            validate_fields(
                blueprint.fields, request.fields, required_ids=start_required_ids(blueprint)
            )
            previous = self.repository.receipt(actor.id, request.idempotency_key)
            if previous:
                if (
                    not isinstance(previous, TriggerActivation)
                    or previous.business_id != business
                    or previous.request_digest != digest(request)
                ):
                    raise PluginRuntimeError("trigger_idempotency_conflict")
                return TriggerView(
                    activation=previous, control=self.repository.control(previous.id)
                )
            if self.repository.for_deployment(deployment.id):
                raise PluginRuntimeError("trigger_already_activated")
            now = self.clock()
            if any(q.spec.due is not None and q.spec.due <= now for q in qualified):
                raise PluginRuntimeError("trigger_future_date_required")
            if any(q.spec.source_version == deployment.version_id for q in qualified):
                raise PluginRuntimeError("trigger_recursive_source_forbidden")
            value = seal(
                TriggerActivation,
                id=uuid4(),
                business_id=business,
                version_id=deployment.version_id,
                deployment_id=deployment.id,
                snapshot_hash=deployment.snapshot_hash,
                configuration_digest=request.configuration_digest,
                bindings=tuple(snapshot(q) for q in qualified),
                applicant_id=actor.id,
                fields=request.fields,
                actor_id=actor.id,
                trace_id=trace,
                idempotency_key=request.idempotency_key,
                request_digest=digest(request),
                reason=request.reason,
                created_at=now,
            )
            self.repository.insert("trigger_activation", value)
            control = seal(
                RuntimeControl,
                id=uuid4(),
                activation_id=value.id,
                revision=1,
                enabled=True,
                actor_id=actor.id,
                trace_id=trace,
                idempotency_key=request.idempotency_key,
                request_digest=digest(request),
                reason=request.reason,
                created_at=now,
            )
            self.repository.insert("trigger_control", control)
            for q in qualified:
                if q.spec.due:
                    self._occurrence(value, q, trace)
            for principal in sorted(
                {
                    q.spec.binding.service_identity.resource_id
                    for q in qualified
                    if q.spec.due is None
                },
                key=str,
            ):
                consumer = TriggerConsumer(self, value.id, principal)
                subscription = EventDispatcher(self.delivery, (consumer,)).register(
                    consumer=consumer.name,
                    version=1,
                    stream="workflow",
                    actor_id=actor.id,
                    trace_id=trace,
                )
                self.repository.subscribe(value.id, principal, subscription)
            return TriggerView(activation=value, control=control)

    def qualified(self, activation: TriggerActivation) -> tuple[QualifiedTrigger, ...]:
        blueprint = self.sla.blueprint(self.runtime.repository.deployment(activation.deployment_id))
        qualified = self.qualification.resolve_triggers(blueprint)
        assert blueprint.plugin_runtime is not None
        if (
            tuple(snapshot(q) for q in qualified) != activation.bindings
            or digest(blueprint.plugin_runtime) != activation.configuration_digest
        ):
            raise PluginRuntimeError("trigger_dependencies_changed")
        return qualified

    def get(self, identity: UUID, actor: Subject, trace: UUID) -> TriggerView:
        with self.repository.transaction():
            value = self.repository.activation(identity)
            self.authority.require(
                actor,
                "read",
                self.runtime.repository.deployment(value.deployment_id),
                trace,
                owner=value.actor_id,
            )
            return TriggerView(activation=value, control=self.repository.control(identity))

    def change(
        self, identity: UUID, request: ChangeRuntimeControl, actor: Subject, trace: UUID
    ) -> TriggerView:
        with self.repository.transaction():
            value = self.repository.activation(identity)
            if actor.id != value.applicant_id or actor.kind != SubjectKind.HUMAN:
                raise AccessDeniedError()
            deployment = self.runtime.repository.deployment(value.deployment_id)
            self.authority.require(
                actor,
                "resume" if request.enabled else "suspend",
                deployment,
                trace,
                owner=value.actor_id,
            )
            previous = self.repository.receipt(actor.id, request.idempotency_key, control=True)
            if previous:
                if (
                    not isinstance(previous, RuntimeControl)
                    or previous.activation_id != identity
                    or previous.request_digest != digest(request)
                ):
                    raise PluginRuntimeError("trigger_idempotency_conflict")
                return TriggerView(activation=value, control=previous)
            before = self.repository.control(identity)
            if before.revision != request.expected_revision or before.enabled == request.enabled:
                raise PluginRuntimeError("trigger_control_changed")
            if request.enabled:
                self.qualified(value)
                self.tasks.human.authorization.require_start(actor, deployment, trace)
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
            self.repository.insert("trigger_control", control)
            if request.enabled:
                for aid, principal, sub in self.repository.subscriptions():
                    if aid == identity:
                        dispatcher = EventDispatcher(
                            self.delivery, (TriggerConsumer(self, aid, principal),)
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
            return TriggerView(activation=value, control=control)

    def _occurrence(
        self,
        activation: TriggerActivation,
        qualified: QualifiedTrigger,
        trace: UUID,
        event: UUID | None = None,
        instance: UUID | None = None,
        task: UUID | None = None,
    ) -> TriggerOccurrence:
        spec = qualified.spec
        previous = self.repository.existing(activation.id, spec.binding.id, event)
        if previous:
            return previous
        now = self.clock()
        occurrence = seal(
            TriggerOccurrence,
            id=uuid4(),
            activation_id=activation.id,
            binding_id=spec.binding.id,
            kind=spec.definition.kind,
            source_event_id=event,
            source_instance_id=instance,
            source_task_id=task,
            due=spec.due,
            service_id=spec.binding.service_identity.resource_id,
            trace_id=trace,
            created_at=now,
        )
        self.repository.insert("trigger_occurrence", occurrence)
        if spec.due:
            self.repository.insert(
                "trigger_timer_state",
                seal(
                    TimerState,
                    id=uuid4(),
                    occurrence_id=occurrence.id,
                    revision=1,
                    phase="queued",
                    created_at=now,
                ),
            )
        return occurrence

    def consume(self, identity: UUID, principal: UUID, envelope: EventEnvelope) -> None:
        with self.repository.transaction():
            if envelope.stream != "workflow":
                raise PluginRuntimeError("trigger_source_stream_mismatch")
            event = self.sla.sources.source(envelope.id)
            if event is None:
                raise PluginRuntimeError("trigger_source_missing")
            if event.event_type != "task.completed":
                return
            activation = self.repository.activation(identity)
            if event.occurred_at <= activation.created_at:
                return
            qualified = [
                q
                for q in self.qualified(activation)
                if q.spec.due is None
                and (q.spec.source_business, q.spec.source_version, q.spec.source_node)
                == (event.business_id, event.version_id, event.node_id)
                and q.spec.binding.service_identity.resource_id == principal
            ]
            if not qualified:
                return
            if not self.repository.control(identity).enabled:
                raise PluginRuntimeError("trigger_runtime_suspended")
            if event.instance_id is None or event.command_id is None or event.source != "human":
                raise PluginRuntimeError("trigger_original_task_completion_required")
            task = self.tasks.human.tasks.task(event.aggregate_id)
            command = self.runtime.repository.receipt(event.command_id)
            if (
                task.instance_id != event.instance_id
                or task.node_id != event.node_id
                or task.state != "completed"
                or command.kind != "task"
                or command.target_id != task.id
                or command.state != "succeeded"
                or command.actor_id != event.actor_id
            ):
                raise PluginRuntimeError("trigger_task_command_mismatch")
            instance = self.runtime.repository.instance(event.instance_id)
            if (instance.business_id, instance.version_id) != (event.business_id, event.version_id):
                raise PluginRuntimeError("trigger_source_instance_mismatch")
            self._authority(activation, principal, event.trace_id, event.instance_id)
            for q in qualified:
                self._occurrence(activation, q, event.trace_id, event.id, instance.id, task.id)

    def _authority(
        self, activation: TriggerActivation, service: UUID, trace: UUID, source: UUID | None = None
    ) -> None:
        deployment = self.runtime.repository.deployment(activation.deployment_id)
        applicant = Subject(activation.applicant_id, SubjectKind.HUMAN)
        worker = Subject(service, SubjectKind.SERVICE)
        self.authority.require(worker, "reconcile", deployment, trace)
        self.tasks.human.authorization.require_start(applicant, deployment, trace)
        if source:
            instance = self.runtime.repository.instance(source)
            self.tasks.human.authorization.require_instance_read(worker, instance, trace)
            self.tasks.human.authorization.require_instance_read(applicant, instance, trace)

    def guard(self, identity: UUID) -> Literal["active", "paused", "suppressed"]:
        with self.repository.transaction():
            occurrence = self.repository.occurrence(identity)
            activation = self.repository.activation(occurrence.activation_id)
            if not self.repository.control(activation.id).enabled:
                return "paused"
            self.qualified(activation)
            self._authority(
                activation,
                occurrence.service_id,
                occurrence.trace_id,
                occurrence.source_instance_id,
            )
            return "active"

    def enqueue(self, identity: UUID) -> TriggerStartLink | None:
        with self.repository.transaction():
            previous = self.repository.start_link(identity)
            if previous:
                return previous
            occurrence = self.repository.occurrence(identity)
            if self.guard(identity) != "active":
                return None
            if occurrence.kind == "schedule" and self.repository.state(identity).phase != "fired":
                return None
            activation = self.repository.activation(occurrence.activation_id)
            request = BusinessStart(
                deployment_id=activation.deployment_id,
                source=occurrence.kind,
                idempotency_key="trigger:" + str(identity),
                fields=activation.fields,
            )
            receipt = self.runtime.start_from_trigger(
                request,
                actor_id=activation.applicant_id,
                trace_id=occurrence.trace_id,
                occurrence_id=identity,
            )
            link = seal(
                TriggerStartLink,
                id=uuid4(),
                occurrence_id=identity,
                command_id=receipt.id,
                instance_id=receipt.target_id,
                applicant_id=activation.applicant_id,
                service_id=occurrence.service_id,
                created_at=self.clock(),
            )
            self.repository.insert("trigger_start_link", link)
            return link

    def require(self, admission: DispatchAdmission, receipt: CommandReceipt) -> None:
        with self.repository.transaction():
            if admission.authority != "business_trigger":
                raise AccessDeniedError()
            occurrence = self.repository.occurrence(admission.reference_id)
            activation = self.repository.activation(occurrence.activation_id)
            link = self.repository.start_link(occurrence.id)
            instance = self.runtime.repository.instance(receipt.target_id)
            if (
                link is None
                or link.command_id != receipt.id
                or link.instance_id != receipt.target_id
                or receipt.actor_id != activation.applicant_id
                or receipt.kind != "start"
                or receipt.key != "trigger:" + str(occurrence.id)
                or receipt.trace_id != occurrence.trace_id
                or instance.applicant_id != activation.applicant_id
                or instance.fields != activation.fields
                or instance.source != occurrence.kind
                or instance.deployment_id != activation.deployment_id
            ):
                raise AccessDeniedError()
            self.qualified(activation)
            self._authority(
                activation, occurrence.service_id, receipt.trace_id, occurrence.source_instance_id
            )
            # Already accepted commands retain normal Runtime dispatch even after trigger pause.
