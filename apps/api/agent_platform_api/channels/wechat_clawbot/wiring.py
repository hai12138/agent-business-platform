"""Production wiring: the store needs the credential key file and the platform database."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

from fastapi import FastAPI

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.browser import site_key

from .client import ILinkClient
from .domain import ChannelError
from .poller import ClawbotPoller, DefaultInboundHandler
from .repository import ClawbotStore
from .service import ClawbotService


def install_wechat_clawbot(application: FastAPI, dsn: str, *, start_poller: bool = True) -> None:
    path = site_key.discover()
    if path is None:
        return
    state: Any = application.state

    def readable_agent(user: UUID, agent_id: UUID) -> None:
        assembly = getattr(state, "agent_assembly", None)
        if assembly is None:
            raise ChannelError("clawbot_unavailable", 503)
        try:
            assembly.get(agent_id, subject=Subject(user, SubjectKind.HUMAN), trace_id=uuid4())
        except AccessDeniedError:
            raise ChannelError("clawbot_agent_not_available", 403) from None
        except Exception:  # noqa: BLE001
            raise ChannelError("clawbot_agent_not_found", 404) from None

    def agent_name(agent_id: UUID) -> str | None:
        assembly = getattr(state, "agent_assembly", None)
        try:
            return str(assembly.repository.get(agent_id).configuration.name) if assembly else None
        except Exception:  # noqa: BLE001
            return None

    store = ClawbotStore(dsn, path)
    poller: ClawbotPoller | None = None

    def bound(binding_id: UUID) -> None:
        if poller is not None:
            poller.start_binding(binding_id)

    def unbound(binding_id: UUID) -> None:
        if poller is not None:
            poller.stop_binding(binding_id)

    service = ClawbotService(store, ILinkClient, readable_agent, on_bound=bound, on_unbound=unbound)
    poller = ClawbotPoller(store, service, ILinkClient, DefaultInboundHandler(store, agent_name))
    state.wechat_clawbot = service
    state.wechat_clawbot_poller = poller
    if start_poller:
        application.router.add_event_handler("startup", poller.start)
        application.router.add_event_handler("shutdown", poller.stop)
