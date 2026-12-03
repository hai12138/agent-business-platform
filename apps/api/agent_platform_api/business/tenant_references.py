"""Tenant-owned ids a Business blueprint references (see tenancy_references.Guard)."""

from typing import Any
from uuid import UUID

from agent_platform_api.tenancy_references import Guard

from .domain import Blueprint, ResourceKind

_BINDING_KINDS = {
    ResourceKind.DATA_SOURCE: "data_source",
    ResourceKind.CAPABILITY: "enterprise_capability",
    ResourceKind.SERVICE: "service_identity",
    ResourceKind.KNOWLEDGE: "knowledge_asset",
    ResourceKind.PLUGIN: "plugin_manifest",
    ResourceKind.CHANNEL: "notification_channel",
    ResourceKind.EGRESS: "data_egress_policy",
}


def _id(value: Any) -> UUID | None:
    try:
        return UUID(str(value["resource_id"] if isinstance(value, dict) else value))
    except (KeyError, ValueError, TypeError):
        return None


def blueprint_references(blueprint: Blueprint) -> tuple[dict[str, set[UUID]], set[UUID], set[UUID]]:
    """(tenant-owned ids by guard kind, organization unit ids, person ids)."""
    data = blueprint.model_dump(mode="json")
    found: dict[str, set[UUID]] = {kind: set() for kind in set(_BINDING_KINDS.values())}
    requirements = {r["id"]: r["kind"] for r in data.get("requirements", [])}
    for binding in data.get("bindings", []):
        kind = _BINDING_KINDS.get(ResourceKind(requirements[binding["requirement_id"]]))
        reference = _id(binding.get("reference"))
        if kind and reference:
            found[kind].add(reference)
    for field in data.get("fields", []):
        source = (field.get("source") or {}).get("source")
        if source and (reference := _id(source)):
            found["data_source"].add(reference)
        if field.get("egress_policy") and (reference := _id(field["egress_policy"])):
            found["data_egress_policy"].add(reference)
    configuration = data.get("configuration") or {}
    for plugin in configuration.get("plugins", []):
        if reference := _id(plugin.get("plugin")):
            found["plugin_manifest"].add(reference)
    for sla in configuration.get("sla", []):
        if sla.get("calendar") and (reference := _id(sla["calendar"])):
            found["plugin_manifest"].add(reference)
    for notification in configuration.get("notifications", []):
        if reference := _id(notification.get("channel")):
            found["notification_channel"].add(reference)
    for runtime in (data.get("plugin_runtime") or {}).get("bindings", []):
        for key, kind in (
            ("manifest", "plugin_manifest"),
            ("service_identity", "service_identity"),
            ("calendar", "plugin_manifest"),
            ("channel", "notification_channel"),
        ):
            if runtime.get(key) and (reference := _id(runtime[key])):
                found[kind].add(reference)
    units: set[UUID] = set()
    persons: set[UUID] = set()

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            capability = node.get("capability")
            if isinstance(capability, dict) and "capability_id" in capability:
                if reference := _id(capability["capability_id"]):
                    found["enterprise_capability"].add(reference)
                if identity := _id(node.get("service_identity_id")):
                    found["service_identity"].add(identity)
            if "mode" in node and isinstance(node.get("user_ids"), list):
                persons.update(i for i in map(_id, node["user_ids"]) if i)  # TaskAssignment
            for selection in node.get("selections") or ():
                if isinstance(selection, dict) and (person := _id(selection.get("user_id"))):
                    persons.add(person)  # AssignmentSelection
            if isinstance(node.get("organization_unit_ids"), list):
                units.update(i for i in map(_id, node["organization_unit_ids"]) if i)  # HumanScope
            if node.get("kind") == "person":
                persons.update(i for i in map(_id, node.get("user_ids", [])) if i)
            elif node.get("kind") == "org_unit":
                units.update(i for i in map(_id, node.get("unit_ids", [])) if i)
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    data_qa = data.get("data_qa")
    if isinstance(data_qa, dict):
        dataset_ids = found.setdefault("dataset", set())
        dataset_ids.update(
            i for i in (_id(d.get("dataset_id")) for d in data_qa.get("datasets", [])) if i
        )
        for rule in data_qa.get("row_rules", []):
            subject = _id((rule.get("subject") or {}).get("id"))
            if subject is None:
                continue
            (persons if rule["subject"].get("kind") == "person" else units).add(subject)
    walk(data.get("runtime_definition"))
    walk(data.get("capabilities"))
    return found, units, persons


def check_blueprint(guard: Guard, owner: UUID | None, blueprint: Blueprint) -> None:
    """Raise CrossTenantReferenceError when the blueprint references another tenant."""
    found, units, persons = blueprint_references(blueprint)
    for kind, ids in found.items():
        guard.check(owner, kind, ids)
    guard.check(owner, "organization_unit", units)
    guard.persons(owner, persons)
