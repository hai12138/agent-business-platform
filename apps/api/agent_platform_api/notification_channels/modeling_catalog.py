"""Authorized exact Channel metadata for modeling; never runtime qualification."""

import re
from uuid import UUID

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import ResourceKind
from agent_platform_api.business.resources import (
    RegistryResource,
    ResourceCatalog,
    VersionedResourceCatalog,
)
from agent_platform_api.events.context import current_event_context

from .domain import ChannelError
from .service import ChannelService


class ChannelModelingResourceCatalog:
    def __init__(self, base: ResourceCatalog, service: ChannelService) -> None:
        self.base, self.service = base, service

    def search(self, kind: ResourceKind, query: str) -> tuple[RegistryResource, ...]:
        if kind != ResourceKind.CHANNEL:
            return self.base.search(kind, query)
        context = current_event_context()
        if context is None or context.actor_kind != "human":
            return ()
        try:
            with self.service.repository.transaction():
                self.service.require(
                    Subject(context.actor_id, SubjectKind.HUMAN), "read", None, context.trace_id
                )
                return tuple(
                    value
                    for identity, version in self.service.repository.published_candidates(query)
                    if (value := self.get_version(kind, identity, str(version))) is not None
                    and value.usable
                )
        except (ChannelError, AccessDeniedError):
            return ()

    def get(self, kind: ResourceKind, resource_id: UUID) -> RegistryResource | None:
        if kind != ResourceKind.CHANNEL:
            return self.base.get(kind, resource_id)
        context = current_event_context()
        if context is None or context.actor_kind != "human":
            return None
        try:
            with self.service.repository.transaction():
                self.service.get(
                    resource_id, Subject(context.actor_id, SubjectKind.HUMAN), context.trace_id
                )
                version = self.service.repository.latest_published(resource_id)
                if version is None:
                    return None
                return self.get_version(kind, resource_id, str(version))
        except (ChannelError, AccessDeniedError):
            return None

    def get_version(
        self, kind: ResourceKind, resource_id: UUID, version: str
    ) -> RegistryResource | None:
        if kind != ResourceKind.CHANNEL:
            if isinstance(self.base, VersionedResourceCatalog):
                return self.base.get_version(kind, resource_id, version)
            resource = self.base.get(kind, resource_id)
            return resource if resource and resource.version == version else None
        context = current_event_context()
        if (
            context is None
            or context.actor_kind != "human"
            or re.fullmatch(r"[1-9][0-9]{0,9}", version) is None
            or int(version) > 1000000000
        ):
            return None
        try:
            published = self.service.published(
                resource_id,
                int(version),
                Subject(context.actor_id, SubjectKind.HUMAN),
                context.trace_id,
            )
        except (ChannelError, AccessDeniedError):
            return None
        return RegistryResource(
            id=published.id,
            kind=kind,
            name=published.configuration.name,
            version=str(published.version),
            usable=not published.disabled,
            published=True,
            validity_verified=False,
            access_verified=False,
            contract_digest=published.configuration_digest,
        )
