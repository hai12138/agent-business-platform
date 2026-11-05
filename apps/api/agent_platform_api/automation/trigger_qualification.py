"""Finite Business-owned triggers, preserving existing notification/SLA qualification."""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from agent_platform_api.business.domain import (
    Blueprint,
    PluginRuntimeBinding,
    ResourceKind,
    Trigger,
)
from agent_platform_api.business.errors import ModelingError
from agent_platform_api.business.plugin_qualification import PluginQualificationFact
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.plugin_runtime.qualification import NotificationQualificationError
from agent_platform_api.plugins.domain import PluginError, PublishedManifest

from .qualification import LocalAutomationQualification

PROFILE = "local-business-start-trigger.v1"


@dataclass(frozen=True)
class TriggerSpec:
    binding: PluginRuntimeBinding
    definition: Trigger
    due: datetime | None
    source_business: UUID | None = None
    source_version: UUID | None = None
    source_node: str | None = None


@dataclass(frozen=True)
class QualifiedTrigger:
    spec: TriggerSpec
    manifest: PublishedManifest


def trigger_specs(blueprint: Blueprint) -> tuple[TriggerSpec, ...]:
    declarations = [t for t in blueprint.configuration.triggers if t.kind != "manual"]
    bindings = (
        [b for b in blueprint.plugin_runtime.bindings if b.mechanism == "trigger"]
        if blueprint.plugin_runtime
        else []
    )
    names = [t.name for t in declarations]
    if len(set(names)) != len(names) or len(bindings) != len(declarations):
        raise NotificationQualificationError("trigger_declaration_binding_mismatch")
    matched: set[str] = set()
    result = []
    for binding in bindings:
        parameters = {p.name: p.value for p in binding.parameters}
        name = parameters.get("trigger_name")
        if (
            not isinstance(name, str)
            or name not in names
            or name in matched
            or binding.node_id is not None
            or binding.calendar is not None
            or binding.channel is not None
            or any(p.resource_kind for p in binding.parameters)
        ):
            raise NotificationQualificationError("trigger_binding_invalid")
        matched.add(name)
        declaration = next(t for t in declarations if t.name == name)
        if declaration.kind == "schedule":
            try:
                due = datetime.fromisoformat(declaration.schedule or "")
                if (
                    due.utcoffset() is None
                    or declaration.timezone != "UTC"
                    or set(parameters) != {"trigger_name"}
                ):
                    raise ValueError()
            except ValueError as error:
                raise NotificationQualificationError(
                    "trigger_absolute_utc_date_required"
                ) from error
            result.append(TriggerSpec(binding, declaration, due.astimezone(UTC)))
        else:
            if declaration.event_name != "task.completed" or set(parameters) != {
                "trigger_name",
                "source_business_id",
                "source_version_id",
                "source_node_id",
            }:
                raise NotificationQualificationError("trigger_exact_task_completed_source_required")
            try:
                business = UUID(str(parameters["source_business_id"]))
                version = UUID(str(parameters["source_version_id"]))
                node = parameters["source_node_id"]
                if not isinstance(node, str) or not node or len(node) > 160:
                    raise ValueError()
            except ValueError as error:
                raise NotificationQualificationError("trigger_source_reference_invalid") from error
            result.append(TriggerSpec(binding, declaration, None, business, version, node))
    return tuple(result)


def automation_projection(blueprint: Blueprint) -> Blueprint:
    assert blueprint.plugin_runtime is not None
    return blueprint.model_copy(
        update={
            "configuration": blueprint.configuration.model_copy(
                update={
                    "triggers": tuple(
                        t for t in blueprint.configuration.triggers if t.kind == "manual"
                    )
                }
            ),
            "plugin_runtime": blueprint.plugin_runtime.model_copy(
                update={
                    "bindings": tuple(
                        b for b in blueprint.plugin_runtime.bindings if b.mechanism != "trigger"
                    )
                }
            ),
        }
    )


class LocalTriggerQualification(LocalAutomationQualification):
    @staticmethod
    def structural(blueprint: Blueprint, *, capabilities: bool = False) -> None:
        specs = trigger_specs(blueprint)
        if not specs:
            LocalAutomationQualification.structural(blueprint, capabilities=capabilities)
            return
        if blueprint.schema_version != "5" or blueprint.runtime_definition is None:
            raise NotificationQualificationError("trigger_runtime_v5_required")
        projected = automation_projection(blueprint)
        if projected.plugin_runtime and projected.plugin_runtime.bindings:
            LocalAutomationQualification.structural(projected, capabilities=capabilities)
        elif (
            (blueprint.runtime_definition.capability_nodes and not capabilities)
            or blueprint.configuration.plugins
            or blueprint.configuration.notifications
            or blueprint.configuration.sla
        ):
            raise NotificationQualificationError("legacy_or_unbound_trigger_automation")

    def resolve_triggers(self, blueprint: Blueprint) -> tuple[QualifiedTrigger, ...]:
        self.structural(blueprint, capabilities=self.capabilities)
        result = []
        with platform_connection(self.dsn):
            for spec in trigger_specs(blueprint):
                binding = spec.binding
                try:
                    manifest = self.manifests.published(
                        binding.manifest.resource_id, self.exact(binding.manifest.version)
                    )
                    manifest.configuration.validate_parameters(
                        {p.name: p.value for p in binding.parameters}
                    )
                except PluginError as error:
                    raise NotificationQualificationError("trigger_manifest_invalid") from error
                config = manifest.configuration
                service = self.identities.get(
                    ResourceKind.SERVICE, binding.service_identity.resource_id
                )
                if (
                    manifest.disabled
                    or config.mechanism != "trigger"
                    or config.calendar is not None
                    or config.timer_semantics != ("elapsed" if spec.due else "none")
                    or service is None
                    or not service.usable
                    or service.version != binding.service_identity.version
                    or any(
                        d.kind != "service_identity"
                        or d.reference.model_dump() != binding.service_identity.model_dump()
                        for d in config.dependencies
                    )
                ):
                    raise NotificationQualificationError("trigger_dependency_unavailable")
                if spec.source_version:
                    assert spec.source_business is not None
                    try:
                        source = PostgresBusinessRepository(self.dsn).version(
                            spec.source_business, spec.source_version
                        )
                    except ModelingError as error:
                        raise NotificationQualificationError(
                            "trigger_source_version_missing"
                        ) from error
                    if source.blueprint.runtime_definition is None or not any(
                        t.node_id == spec.source_node
                        for t in source.blueprint.runtime_definition.human_tasks
                    ):
                        raise NotificationQualificationError("trigger_source_human_task_required")
                result.append(QualifiedTrigger(spec, manifest))
        return tuple(result)

    def facts(self, blueprint: Blueprint) -> tuple[PluginQualificationFact, ...]:
        try:
            self.resolve(blueprint)
            self.resolve_sla(blueprint)
            self.resolve_triggers(blueprint)
        except NotificationQualificationError as error:
            return (PluginQualificationFact("plugin_runtime/profile", False, str(error)),)
        assert blueprint.plugin_runtime is not None
        profiles = {
            "trigger": PROFILE,
            "sla": "local-human-task-sla.v1",
            "notification": "task-completed-local-notification.v1",
        }
        return tuple(
            PluginQualificationFact(
                f"plugin_runtime/{b.id}/qualification", True, profiles[b.mechanism]
            )
            for b in blueprint.plugin_runtime.bindings
        )
