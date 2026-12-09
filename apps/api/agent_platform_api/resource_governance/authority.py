"""Delegate reads to the owning modules; do not invent a second authorization engine."""

from typing import Any, Literal, cast
from uuid import UUID, uuid4

from agent_platform_api.agent.authorization import AgentAuthorization
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.capability.management import ManagementAuthorization, ManagementResource
from agent_platform_api.content.service import ContentService
from agent_platform_api.environment import Environment
from agent_platform_api.notification_channels.service import ChannelService
from agent_platform_api.persistence.channel_repository import PostgresChannelRepository
from agent_platform_api.persistence.content_repository import PostgresContentRepository
from agent_platform_api.persistence.plugin_repository import PostgresPluginRepository
from agent_platform_api.plugins.service import PluginService
from agent_platform_api.release_governance.authority import ReleaseAuthority
from agent_platform_api.release_governance.domain import AuthorityTarget


class ResourceAuthority:
    def __init__(self, dsn: str, access: AccessApplication):
        self.access = access
        self.agents = AgentAuthorization(access.repository, access.directory, access.authorization)
        self.integration = ManagementAuthorization(access)
        self.content = ContentService(PostgresContentRepository(dsn), access)
        self.plugins = PluginService(PostgresPluginRepository(dsn), access)
        self.channels = ChannelService(PostgresChannelRepository(dsn), access)
        self.release = ReleaseAuthority(access)

    def allowed(self, resource: str, identity: UUID, row: dict[str, Any]) -> bool:
        actor, trace = self.access.current_subject(), uuid4()
        try:
            if resource == "agent_definition":
                self.agents.require_platform(actor, resource, "read", identity, trace)
            elif resource in ("data_source", "enterprise_capability", "data_egress_policy"):
                self.integration.require("read", cast(ManagementResource, resource), identity)
            elif resource in ("knowledge_asset", "file"):
                environment = cast(Environment, self.access.environment)
                self.content.require(actor, resource, "read", identity, environment, trace)
            elif resource == "plugin_manifest":
                self.plugins.get(identity, actor, trace)
            elif resource == "notification_channel":
                self.channels.get(identity, actor, trace)
            elif resource in ("agent_release", "conversation_channel_binding"):
                self.release.require(
                    AuthorityTarget(
                        resource=cast(
                            Literal["agent_release", "conversation_channel_binding"], resource
                        ),
                        action="read",
                        id=identity,
                        owner_id=row["owner_id"],
                        environment=cast(Environment, self.access.environment),
                    ),
                    actor,
                    trace,
                )
            else:
                return self.access.decide("read", resource, identity).allowed
        except AccessDeniedError:
            return False
        return True
