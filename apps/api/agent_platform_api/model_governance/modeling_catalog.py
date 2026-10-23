"""Current authorized Model metadata; catalog usability never authorizes execution."""

import re
from uuid import UUID

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import ResourceKind
from agent_platform_api.business.resource_context import current_resource_context
from agent_platform_api.business.resources import (
    RegistryResource,
    ResourceCatalog,
    VersionedResourceCatalog,
)

from .domain import MetadataError, ModelConfiguration
from .service import ModelGovernanceService


class ModelModelingResourceCatalog:
    def __init__(self, base: ResourceCatalog, service: ModelGovernanceService) -> None:
        self.base, self.service = base, service

    def search(self, kind: ResourceKind, query: str) -> tuple[RegistryResource, ...]:
        if kind != ResourceKind.MODEL:
            return self.base.search(kind, query)
        if current_resource_context() is None:
            return ()
        with self.service.repository.transaction():
            return tuple(
                resource
                for identity in self.service.repository.modeling_candidates(query)
                if (resource := self.get(kind, identity)) is not None
            )

    def get(self, kind: ResourceKind, resource_id: UUID) -> RegistryResource | None:
        if kind != ResourceKind.MODEL:
            return self.base.get(kind, resource_id)
        context = current_resource_context()
        if context is None:
            return None
        try:
            record = self.service.get(
                "registry", resource_id, Subject(context.actor_id, SubjectKind.HUMAN),
                context.trace_id,
            )
        except AccessDeniedError:
            return None
        except MetadataError as error:
            if str(error) != "metadata_not_found":
                raise
            return None
        config = record.configuration
        if (
            not isinstance(config, ModelConfiguration) or config.environment != "TEST"
            or record.disabled or record.selected_revision != record.revision
        ):
            return None
        return RegistryResource(
            id=record.id, kind=kind, name=config.name, version=str(record.revision),
        )

    def get_version(
        self, kind: ResourceKind, resource_id: UUID, version: str
    ) -> RegistryResource | None:
        if kind != ResourceKind.MODEL and isinstance(self.base, VersionedResourceCatalog):
            return self.base.get_version(kind, resource_id, version)
        if kind == ResourceKind.MODEL and re.fullmatch(r"[1-9][0-9]{0,199}", version) is None:
            return None
        resource = self.get(kind, resource_id)
        return resource if resource and resource.version == version else None
