"""Exact local SLA/calendar qualification composed with retained notifications."""

from dataclasses import dataclass

from agent_platform_api.business.domain import Blueprint, PluginRuntimeBinding, ResourceKind
from agent_platform_api.business.plugin_qualification import PluginQualificationFact
from agent_platform_api.notification_channels.domain import ChannelError, PublishedChannel
from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.plugin_runtime.qualification import (
    NotificationQualification,
    NotificationQualificationError,
    QualifiedNotification,
)
from agent_platform_api.plugins.calendar_adapter import CalendarAdapter, CalendarError
from agent_platform_api.plugins.domain import PluginError, PublishedManifest

PROFILE = "local-human-task-sla.v1"


@dataclass(frozen=True)
class QualifiedSla:
    binding: PluginRuntimeBinding
    manifest: PublishedManifest
    channel: PublishedChannel
    calendar: PublishedManifest | None
    minutes: int


def notification_projection(blueprint: Blueprint) -> Blueprint:
    assert blueprint.plugin_runtime is not None
    return blueprint.model_copy(
        update={
            "configuration": blueprint.configuration.model_copy(update={"sla": ()}),
            "plugin_runtime": blueprint.plugin_runtime.model_copy(
                update={
                    "bindings": tuple(
                        b
                        for b in blueprint.plugin_runtime.bindings
                        if b.mechanism == "notification"
                    ),
                }
            ),
        }
    )


class LocalAutomationQualification(NotificationQualification):
    def __init__(self, dsn: str, calendar: CalendarAdapter, *, capabilities: bool = False):
        super().__init__(dsn, capabilities=capabilities)
        self.calendar = calendar

    @staticmethod
    def structural(blueprint: Blueprint, *, capabilities: bool = False) -> None:
        config, runtime = blueprint.plugin_runtime, blueprint.runtime_definition
        if (
            blueprint.schema_version != "5"
            or config is None
            or not config.bindings
            or runtime is None
        ):
            raise NotificationQualificationError("nonempty_local_automation_v5_required")
        if (
            (runtime.capability_nodes and not capabilities)
            or blueprint.configuration.plugins
            or blueprint.configuration.notifications
        ):
            raise NotificationQualificationError("legacy_or_capability_automation_unqualified")
        if any(t.kind != "manual" for t in blueprint.configuration.triggers):
            raise NotificationQualificationError("event_or_schedule_start_unqualified")
        if any(b.mechanism not in ("notification", "sla") for b in config.bindings):
            raise NotificationQualificationError("plugin_mechanism_unqualified")
        notifications = notification_projection(blueprint)
        if notifications.plugin_runtime and notifications.plugin_runtime.bindings:
            NotificationQualification.structural(notifications, capabilities=capabilities)
        declared = {s.node_id: s for s in blueprint.configuration.sla}
        bindings = [b for b in config.bindings if b.mechanism == "sla"]
        if len(declared) != len(blueprint.configuration.sla) or len(
            {b.node_id for b in bindings}
        ) != len(bindings):
            raise NotificationQualificationError("duplicate_sla_node")
        if set(declared) != {b.node_id for b in bindings}:
            raise NotificationQualificationError("sla_declaration_binding_mismatch")
        human = {task.node_id for task in runtime.human_tasks}
        for binding in bindings:
            if binding.node_id not in human or binding.channel is None:
                raise NotificationQualificationError("sla_task_and_channel_required")
            sla = declared[binding.node_id]
            parameters: dict[str, object] = {p.name: p.value for p in binding.parameters}
            calendar_equal = (
                binding.calendar.model_dump() == sla.calendar.model_dump()
                if binding.calendar is not None and sla.calendar is not None
                else binding.calendar is None and sla.calendar is None
            )
            if (
                not calendar_equal
                or set(parameters) != {"deadline_minutes", "recipient"}
                or type(parameters.get("deadline_minutes")) is not int
                or parameters.get("deadline_minutes") != sla.deadline_minutes
                or not 1 <= sla.deadline_minutes <= 525600
                or parameters.get("recipient") != "applicant"
                or any(p.resource_kind is not None for p in binding.parameters)
            ):
                raise NotificationQualificationError("sla_parameters_unqualified")

    def resolve(self, blueprint: Blueprint) -> tuple[QualifiedNotification, ...]:
        self.structural(blueprint, capabilities=self.capabilities)
        assert blueprint.plugin_runtime is not None
        with platform_connection(self.dsn):
            return tuple(
                self.binding(b)
                for b in blueprint.plugin_runtime.bindings
                if b.mechanism == "notification"
            )

    def sla_binding(self, binding: PluginRuntimeBinding) -> QualifiedSla:
        if binding.mechanism != "sla" or binding.channel is None:
            raise NotificationQualificationError("sla_binding_required")
        try:
            manifest = self.manifests.published(
                binding.manifest.resource_id, int(binding.manifest.version)
            )
            channel = self.channels.published(
                binding.channel.resource_id, self.exact(binding.channel.version)
            )
            calendar = (
                self.manifests.published(
                    binding.calendar.resource_id, self.exact(binding.calendar.version)
                )
                if binding.calendar
                else None
            )
        except (PluginError, ChannelError) as error:
            raise NotificationQualificationError("sla_dependency_missing") from error
        config = manifest.configuration
        if manifest.disabled or channel.disabled or calendar and calendar.disabled:
            raise NotificationQualificationError("sla_dependency_disabled")
        if (
            config.mechanism != "sla"
            or config.timer_semantics != ("working_time" if calendar else "elapsed")
            or config.calendar is not None
            or {p.name for p in config.parameters} != {"deadline_minutes", "recipient"}
        ):
            raise NotificationQualificationError("sla_manifest_profile_mismatch")
        parameters: dict[str, object] = {p.name: p.value for p in binding.parameters}
        try:
            config.validate_parameters(parameters)
            if calendar:
                if calendar.configuration.calendar is None:
                    raise NotificationQualificationError("published_working_calendar_required")
                self.calendar.validate(calendar.configuration.calendar)
        except (PluginError, CalendarError) as error:
            raise NotificationQualificationError("sla_calendar_or_parameters_invalid") from error
        service = self.identities.get(ResourceKind.SERVICE, binding.service_identity.resource_id)
        if (
            service is None
            or not service.usable
            or service.version != binding.service_identity.version
        ):
            raise NotificationQualificationError("exact_current_service_required")
        allowed = {
            "service_identity": (service.id, service.version),
            "channel": (channel.id, str(channel.version)),
        }
        if calendar:
            allowed["calendar"] = (calendar.id, str(calendar.version))
        for dep in config.dependencies:
            if dep.kind not in allowed or allowed[dep.kind] != (
                dep.reference.resource_id,
                dep.reference.version,
            ):
                raise NotificationQualificationError("sla_manifest_dependency_mismatch")
        minutes = parameters.get("deadline_minutes")
        if type(minutes) is not int:
            raise NotificationQualificationError("sla_deadline_required")
        return QualifiedSla(binding, manifest, channel, calendar, minutes)

    @staticmethod
    def exact(value: str) -> int:
        if (
            not value.isascii()
            or not value.isdecimal()
            or str(int(value)) != value
            or not 1 <= int(value) <= 1000000000
        ):
            raise NotificationQualificationError("exact_dependency_version_required")
        return int(value)

    def resolve_sla(self, blueprint: Blueprint) -> tuple[QualifiedSla, ...]:
        self.structural(blueprint, capabilities=self.capabilities)
        assert blueprint.plugin_runtime is not None
        with platform_connection(self.dsn):
            return tuple(
                self.sla_binding(b)
                for b in blueprint.plugin_runtime.bindings
                if b.mechanism == "sla"
            )

    def facts(self, blueprint: Blueprint) -> tuple[PluginQualificationFact, ...]:
        try:
            self.structural(blueprint, capabilities=self.capabilities)
            self.resolve(blueprint)
            self.resolve_sla(blueprint)
        except NotificationQualificationError as error:
            return (PluginQualificationFact("plugin_runtime/profile", False, str(error)),)
        assert blueprint.plugin_runtime is not None
        return tuple(
            PluginQualificationFact(
                f"plugin_runtime/{b.id}/qualification",
                True,
                PROFILE if b.mechanism == "sla" else "task-completed-local-notification.v1",
            )
            for b in blueprint.plugin_runtime.bindings
        )
