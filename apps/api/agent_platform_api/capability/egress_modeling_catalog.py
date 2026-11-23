"""Current Business-scoped metadata references; runtime egress remains independent."""

import re
from uuid import UUID

from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import ResourceKind
from agent_platform_api.business.resource_context import current_resource_context
from agent_platform_api.business.resources import (
    RegistryResource,
    ResourceCatalog,
    VersionedResourceCatalog,
)
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository

from .management import ManagementAuthorization


class EgressModelingResourceCatalog:
    def __init__(
        self, base: ResourceCatalog, access: AccessApplication, repository: PostgresEgressRepository
    ) -> None:
        self.base, self.access, self.repository = base, access, repository
        self.authority = ManagementAuthorization(access)

    def _resources(
        self, query: str = "", identity: UUID | None = None
    ) -> tuple[RegistryResource, ...]:
        context = current_resource_context()
        if context is None:
            return ()
        subject = self.access.current_subject()
        if subject.kind is not SubjectKind.HUMAN or subject.id != context.actor_id:
            return ()
        result = []
        with self.repository.transaction():
            for policy in self.repository.policies():
                if (
                    policy.environment != "TEST" or not policy.enabled
                    or policy.scope == "deployment"
                    or (policy.scope == "business" and policy.business_id != context.business_id)
                    or (identity is not None and policy.id != identity)
                ):
                    continue
                name = "出域策略 " + str(policy.id)
                if query.casefold() not in name.casefold():
                    continue
                try:
                    self.authority.require("read", "data_egress_policy", policy.id)
                except AccessDeniedError:
                    continue
                result.append(RegistryResource(
                    id=policy.id, kind=ResourceKind.EGRESS, name=name, version=str(policy.revision),
                ))
        return tuple(result)

    def search(self, kind: ResourceKind, query: str) -> tuple[RegistryResource, ...]:
        if kind != ResourceKind.EGRESS:
            return self.base.search(kind, query)
        return self._resources(query)

    def get(self, kind: ResourceKind, resource_id: UUID) -> RegistryResource | None:
        if kind != ResourceKind.EGRESS:
            return self.base.get(kind, resource_id)
        resources = self._resources(identity=resource_id)
        return resources[0] if len(resources) == 1 else None

    def get_version(
        self, kind: ResourceKind, resource_id: UUID, version: str
    ) -> RegistryResource | None:
        if kind != ResourceKind.EGRESS and isinstance(self.base, VersionedResourceCatalog):
            return self.base.get_version(kind, resource_id, version)
        if kind == ResourceKind.EGRESS and re.fullmatch(r"[1-9][0-9]{0,199}", version) is None:
            return None
        resource = self.get(kind, resource_id)
        if resource is None:
            return None
        platform = any(
            p.id == resource_id and p.scope == "platform" for p in self.repository.policies()
        )
        if platform:  # followed by id; the reference version is authoring evidence only
            return resource.model_copy(update={"version": version})
        return resource if resource.version == version else None
