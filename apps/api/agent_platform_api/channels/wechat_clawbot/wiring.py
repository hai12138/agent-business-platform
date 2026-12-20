"""Production wiring: the store needs the credential key file and the platform database."""

from __future__ import annotations

import os
from typing import Any
from uuid import UUID, uuid4

from fastapi import FastAPI

from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.browser import site_key
from agent_platform_api.data_spaces.service import DataSpaceService
from agent_platform_api.data_spaces.store import DataSpaceStore
from agent_platform_api.schedules.store import ScheduledTasks

from .bridge import CHANNEL, BridgeHandler
from .client import ILinkClient
from .delivery import ReminderDelivery
from .domain import ChannelError
from .poller import ClawbotPoller, DefaultInboundHandler
from .ports import PlatformPorts
from .repository import ClawbotStore
from .service import ClawbotService

PUBLIC_BASE_URL = "PLATFORM_PUBLIC_BASE_URL"


def install_wechat_clawbot(application: FastAPI, dsn: str, *, start_poller: bool = True) -> None:
    path = site_key.discover()
    access = getattr(application.state, "access_application", None)
    if path is None or not isinstance(access, AccessApplication):
        return
    state: Any = application.state
    ports = PlatformPorts(state, access)

    def selectable(user: UUID) -> list[tuple[UUID, str]]:
        try:
            return ports.agents(Subject(user, SubjectKind.HUMAN))
        except Exception:  # noqa: BLE001 - release services not configured: nothing to select
            return []

    def agent_check(user: UUID, agent_id: UUID) -> None:
        if agent_id not in {identifier for identifier, _ in selectable(user)}:
            raise ChannelError("clawbot_agent_not_available", 403)

    def link_admin(user: UUID, agent_id: UUID) -> UUID | None:
        """The caller manages the agent's wechat release channel (the platform's own authority for
        conversation channel bindings) and that channel is enabled and bound."""
        release = getattr(state, "release_service", None)
        if release is None:
            raise ChannelError("clawbot_unavailable", 503)
        subject = Subject(user, SubjectKind.HUMAN)
        channel = release.repository.binding(agent_id, "TEST", CHANNEL)
        if channel is None or not channel.enabled or channel.deployment_id is None:
            raise ChannelError("clawbot_channel_not_enabled", 409)
        try:
            release.authority.require(
                release.target("conversation_channel_binding", "update", channel), subject, uuid4()
            )
        except AccessDeniedError:
            raise ChannelError("access_denied", 403) from None
        tenant = access.directory.agent_tenant(agent_id)
        return tenant if isinstance(tenant, UUID) else None

    store = ClawbotStore(dsn, path)
    poller: ClawbotPoller | None = None

    def bound(binding_id: UUID) -> None:
        if poller is not None:
            poller.start_binding(binding_id)

    def unbound(binding_id: UUID) -> None:
        if poller is not None:
            poller.stop_binding(binding_id)

    service = ClawbotService(
        store,
        ILinkClient,
        agent_check,
        selectable,
        on_bound=bound,
        on_unbound=unbound,
        link_admin=link_admin,
    )
    handler = BridgeHandler(
        store,
        ports,
        public_base_url=os.environ.get(PUBLIC_BASE_URL),
        schedules=ScheduledTasks(dsn),
        data_proposals=DataSpaceService(
            DataSpaceStore(dsn),
            None,
            lambda: getattr(state, "data_space_external", None),
            lambda table_id: (getattr(state, "data_space_on_change", None) or (lambda _t: None))(
                table_id
            ),
        ),
    )
    base = os.environ.get(PUBLIC_BASE_URL)
    delivery = ReminderDelivery(store, service, base)
    poller = ClawbotPoller(store, service, ILinkClient, handler, delivery=delivery)
    state.wechat_clawbot = service
    state.wechat_clawbot_poller = poller
    if start_poller:
        application.router.add_event_handler("startup", poller.start)
        application.router.add_event_handler("shutdown", poller.stop)


__all__ = ["DefaultInboundHandler", "install_wechat_clawbot"]
