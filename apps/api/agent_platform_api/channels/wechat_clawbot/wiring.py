"""Production wiring: the store needs the credential key file and the platform database."""

from __future__ import annotations

import os
from typing import Any
from uuid import UUID

from fastapi import FastAPI

from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.browser import site_key

from .bridge import BridgeHandler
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

    store = ClawbotStore(dsn, path)
    poller: ClawbotPoller | None = None

    def bound(binding_id: UUID) -> None:
        if poller is not None:
            poller.start_binding(binding_id)

    def unbound(binding_id: UUID) -> None:
        if poller is not None:
            poller.stop_binding(binding_id)

    service = ClawbotService(
        store, ILinkClient, agent_check, selectable, on_bound=bound, on_unbound=unbound
    )
    handler = BridgeHandler(store, ports, public_base_url=os.environ.get(PUBLIC_BASE_URL))
    base = os.environ.get(PUBLIC_BASE_URL)
    delivery = ReminderDelivery(store, service, base)
    poller = ClawbotPoller(store, service, ILinkClient, handler, delivery=delivery)
    state.wechat_clawbot = service
    state.wechat_clawbot_poller = poller
    if start_poller:
        application.router.add_event_handler("startup", poller.start)
        application.router.add_event_handler("shutdown", poller.stop)


__all__ = ["DefaultInboundHandler", "install_wechat_clawbot"]
