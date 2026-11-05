"""Finite installed adapter profile, never a Calendar qualification issuer."""

from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from agent_platform_api.business.domain import Blueprint, PluginRuntimeBinding, ResourceKind
from agent_platform_api.business.plugin_qualification import PluginQualificationFact
from agent_platform_api.notification_channels.domain import ChannelError, PublishedChannel
from agent_platform_api.persistence.business_resources import PostgresModelingResourceCatalog
from agent_platform_api.persistence.channel_repository import PostgresChannelRepository
from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.persistence.plugin_repository import PostgresPluginRepository
from agent_platform_api.plugins.domain import PluginError, PublishedManifest

PROFILE = "task-completed-local-notification.v1"


class NotificationQualificationError(ValueError):
    pass


@dataclass(frozen=True)
class QualifiedNotification:
    binding: PluginRuntimeBinding
    manifest: PublishedManifest
    channel: PublishedChannel
    recipient: Literal["applicant", "completing_actor"]


class NotificationQualification:
    """Trusted composition only. Callers retain their own current authority checks."""

    def __init__(self, dsn: str, *, capabilities: bool = False) -> None:
        self.dsn = dsn
        self.capabilities = capabilities
        self.manifests = PostgresPluginRepository(dsn)
        self.channels = PostgresChannelRepository(dsn)
        self.identities = PostgresModelingResourceCatalog(dsn)

    @staticmethod
    def structural(blueprint: Blueprint, *, capabilities: bool = False) -> None:
        config, runtime = blueprint.plugin_runtime, blueprint.runtime_definition
        if blueprint.schema_version != "5" or config is None or not config.bindings:
            raise NotificationQualificationError("nonempty_notification_v5_required")
        if runtime is None or (runtime.capability_nodes and not capabilities):
            raise NotificationQualificationError("v5_capability_execution_unqualified")
        operating = blueprint.configuration
        if operating.sla or any(
            b.calendar or b.mechanism in ("sla", "calendar") for b in config.bindings
        ):
            raise NotificationQualificationError("calendar_sla_qualification_required")
        if any(t.kind != "manual" for t in operating.triggers):
            raise NotificationQualificationError("event_or_schedule_start_unqualified")
        if operating.plugins or operating.notifications:
            raise NotificationQualificationError("legacy_plugin_execution_not_admitted")
        human_nodes = {task.node_id for task in runtime.human_tasks}
        for binding in config.bindings:
            if binding.mechanism != "notification":
                raise NotificationQualificationError("plugin_mechanism_unqualified")
            if binding.node_id not in human_nodes or binding.channel is None:
                raise NotificationQualificationError("notification_task_and_channel_required")
            parameters: dict[str, object] = {p.name: p.value for p in binding.parameters}
            if (
                set(parameters) != {"event", "recipient"}
                or parameters["event"] != "task.completed"
                or parameters["recipient"] not in ("applicant", "completing_actor")
                or any(p.resource_kind is not None for p in binding.parameters)
            ):
                raise NotificationQualificationError("notification_parameters_unqualified")

    def resolve(self, blueprint: Blueprint) -> tuple[QualifiedNotification, ...]:
        self.structural(blueprint, capabilities=self.capabilities)
        assert blueprint.plugin_runtime is not None
        with platform_connection(self.dsn):
            return tuple(self.binding(b) for b in blueprint.plugin_runtime.bindings)

    def binding(self, binding: PluginRuntimeBinding) -> QualifiedNotification:
        if binding.channel is None:
            raise NotificationQualificationError("notification_channel_required")
        try:
            manifest = self.manifests.published(
                binding.manifest.resource_id, int(binding.manifest.version)
            )
            version = binding.channel.version
            if (
                not version.isascii()
                or not version.isdecimal()
                or str(int(version)) != version
                or not 1 <= int(version) <= 1000000000
            ):
                raise NotificationQualificationError("exact_channel_version_required")
            channel = self.channels.published(binding.channel.resource_id, int(version))
        except (PluginError, ChannelError) as error:
            raise NotificationQualificationError("notification_dependency_missing") from error
        config = manifest.configuration
        if manifest.disabled or channel.disabled:
            raise NotificationQualificationError("notification_dependency_disabled")
        if config.mechanism != "notification" or config.timer_semantics != "none":
            raise NotificationQualificationError("manifest_mechanism_mismatch")
        parameters: dict[str, object] = {p.name: p.value for p in binding.parameters}
        try:
            config.validate_parameters(parameters)
        except PluginError as error:
            raise NotificationQualificationError("manifest_parameter_mismatch") from error
        # No undeclared optional extensions can silently acquire execution semantics.
        if {p.name for p in config.parameters} != {"event", "recipient"}:
            raise NotificationQualificationError("manifest_parameter_profile_mismatch")
        machine = self.identities.get(ResourceKind.SERVICE, binding.service_identity.resource_id)
        if (
            machine is None
            or not machine.usable
            or machine.version != binding.service_identity.version
        ):
            raise NotificationQualificationError("exact_current_service_required")
        allowed: dict[str, tuple[UUID, str]] = {
            "service_identity": (machine.id, machine.version),
            "channel": (channel.id, str(channel.version)),
        }
        for dependency in config.dependencies:
            if dependency.kind not in allowed or allowed[dependency.kind] != (
                dependency.reference.resource_id,
                dependency.reference.version,
            ):
                raise NotificationQualificationError("manifest_dependency_unqualified")
        recipient = parameters["recipient"]
        if recipient not in ("applicant", "completing_actor"):
            raise NotificationQualificationError("notification_recipient_unqualified")
        return QualifiedNotification(
            binding,
            manifest,
            channel,
            "applicant" if recipient == "applicant" else "completing_actor",
        )

    def facts(self, blueprint: Blueprint) -> tuple[PluginQualificationFact, ...]:
        try:
            self.structural(blueprint, capabilities=self.capabilities)
        except NotificationQualificationError as error:
            return (PluginQualificationFact("plugin_runtime/profile", False, str(error)),)
        assert blueprint.plugin_runtime is not None
        facts = []
        with platform_connection(self.dsn):
            for binding in blueprint.plugin_runtime.bindings:
                key = f"plugin_runtime/{binding.id}/qualification"
                try:
                    self.binding(binding)
                except NotificationQualificationError as error:
                    facts.append(PluginQualificationFact(key, False, str(error)))
                else:
                    facts.append(PluginQualificationFact(key, True, PROFILE))
        return tuple(facts)
