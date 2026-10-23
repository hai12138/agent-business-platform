"""Explicit opt-in authoring; never installs a general readiness/runtime resolver."""
from .domain import Blueprint, CapabilityDeclaration, ResourceKind
from .errors import ModelingError
from .policy_catalog import BusinessPolicyModelingCatalog
from .proposals import Interview, SetCapabilities
from .resource_context import current_resource_context
from .resources import ResourceResolver


def bindings(blueprint: Blueprint | None) -> dict:
    if blueprint is None or blueprint.schema_version not in ("4", "5"):
        return {}
    return {c.id: (c.kind, c.authorization) for c in blueprint.capabilities
            if isinstance(c, CapabilityDeclaration)}


class BusinessPolicyAuthoring:
    def __init__(self, catalog: BusinessPolicyModelingCatalog) -> None:
        self.catalog = catalog
        self.resolver = ResourceResolver(catalog)

    def require_same_store(self, repository: object) -> None:
        if getattr(repository, "_dsn", None) != self.catalog.reads.reader._dsn:
            raise ValueError("Policy authoring requires the same TEST database graph")

    def direct(self, before: Blueprint | None, after: Blueprint) -> None:
        if bindings(before) != bindings(after):
            raise ModelingError("authorization_requirement_needs_confirmation")

    def proposal(self, before: Blueprint, after: Blueprint, interview: Interview) -> None:
        if before.schema_version not in ("4", "5") and after.schema_version not in ("4", "5"):
            return
        operations = [o for o in interview.operations if isinstance(o, SetCapabilities)]
        changed = bindings(before) != bindings(after)
        if (changed and not operations) or (
            operations and operations[-1].value != after.capabilities
        ):
            raise ModelingError("authorization_requirement_needs_confirmation")
        # Unrelated edits retain old unresolved references without reinterpreting them.
        if not changed and not operations:
            return
        for kind, ref in bindings(after).values():
            resource = self.resolver.confirm(ResourceKind.POLICY, ref.resource_id, ref.version)
            context = current_resource_context()
            if resource.resource is None or context is None or context.business_id is None:
                raise ModelingError("missing_dependency")
            selected = self.catalog.reads.detail(context.business_id, ref.resource_id).selected
            if selected.definition.action != kind.lower():
                raise ModelingError("missing_dependency")
