"""Current selection only; historical reads and runtime admission remain separate."""
from uuid import UUID

from agent_platform_api.authentication import AuthenticationError
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.persistence.business_resources import PostgresModelingResourceCatalog

from .domain import ResourceKind
from .policy_reads import BusinessPolicyReads
from .policy_write import PolicyWriteError
from .resource_context import ModelingResourceContext, current_resource_context
from .resources import RegistryResource, ResourceCatalog, VersionedResourceCatalog


class BusinessPolicyModelingCatalog:
    """Compose explicitly after authoring/readiness guards; never install as a fallback."""

    def __init__(self, base: ResourceCatalog, dsn: str, access: AccessApplication) -> None:
        if (access.environment != "TEST" or not dsn
            or getattr(access.repository, "_dsn", None) != dsn
            or getattr(access.directory, "_dsn", None) != dsn):
            raise ValueError("Policy catalog requires one authenticated TEST database graph")
        self.base, self.access = base, access
        self.reads = BusinessPolicyReads(dsn, access)
        self.roles = PostgresModelingResourceCatalog(dsn)

    def _context(self) -> ModelingResourceContext | None:
        context = current_resource_context()
        if context is None:
            return None
        try:
            subject = self.access.current_subject()
        except AuthenticationError:
            return None
        return context if (subject.kind is SubjectKind.HUMAN
                           and subject.id == context.actor_id) else None

    def get(self, kind: ResourceKind, resource_id: UUID) -> RegistryResource | None:
        if kind != ResourceKind.POLICY:
            return self.base.get(kind, resource_id)
        context = self._context()
        if context is None:
            return None
        try:
            detail = self.reads.detail(context.business_id, resource_id)
            if not detail.head.enabled:
                return None
            for ref in detail.selected.definition.any_of_roles:
                role = self.roles.get(ResourceKind.ROLE, ref.resource_id)
                if role is None or not role.usable or role.version != ref.version:
                    return None
            return RegistryResource(id=detail.head.id, kind=kind,
                name=detail.selected.definition.name, version=str(detail.selected.version))
        except AccessDeniedError:
            return None
        except PolicyWriteError as error:
            if str(error) != "policy_not_found":
                raise
            return None

    def search(self, kind: ResourceKind, query: str) -> tuple[RegistryResource, ...]:
        if kind != ResourceKind.POLICY:
            return self.base.search(kind, query)
        context = self._context()
        if context is None:
            return ()
        if not isinstance(query, str) or len(query.strip()) > 160:
            raise PolicyWriteError("policy_request_invalid")
        try:
            self.reads.require_parent(context.business_id)
        except AccessDeniedError:
            return ()
        result = []
        for identity in self.reads.scan.policies(context.business_id, query.strip()):
            resource = self.get(kind, identity)
            if resource is not None:
                result.append(resource)
                if len(result) == 100:
                    break
        return tuple(result)

    def get_version(
        self, kind: ResourceKind, resource_id: UUID, version: str
    ) -> RegistryResource | None:
        if kind != ResourceKind.POLICY and isinstance(self.base, VersionedResourceCatalog):
            return self.base.get_version(kind, resource_id, version)
        resource = self.get(kind, resource_id)
        # Comparing canonical stored decimal strings rejects aliases without coercion.
        return resource if resource is not None and resource.version == version else None
