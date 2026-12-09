"""Explicit runner adapter for an already installed TEST graph; default remains API-only.

No configuration discovery, qualification import, TLS read or listener is performed by the
factory. The retained launcher may return this object where it already uses run()/started.
"""

import asyncio
from dataclasses import dataclass, field
from pathlib import Path

import uvicorn
from fastapi import FastAPI

from agent_platform_api.authorization.development import PlatformAccessMode
from agent_platform_api.knowledge_engine.origins import primary_host_allowed
from agent_platform_api.knowledge_engine.rc2_local_edge import Rc2LocalEdge
from agent_platform_api.knowledge_engine.rc2_provisioning import ProvisioningPlan
from agent_platform_api.knowledge_engine.rc2_transport import LocalRc2HttpsTransport

from .live_listeners import LocalListenerError, LocalTlsService, serve_with_local_services
from .live_runtime import ContentLiveRuntime


@dataclass(frozen=True)
class ContentLocalNetwork:
    engine_origin: str
    broker_origin: str
    certificate: Path = field(repr=False)
    private_key: Path = field(repr=False)
    provisioning: ProvisioningPlan | None = None
    allow_normal_readback: bool = False


def _services(
    primary: uvicorn.Server, configuration: ContentLocalNetwork
) -> tuple[LocalTlsService, ...]:
    try:
        if (
            not isinstance(primary, uvicorn.Server)
            or not isinstance(configuration, ContentLocalNetwork)
            or not isinstance(configuration.certificate, Path)
            or not isinstance(configuration.private_key, Path)
            or primary.started
            or primary.should_exit
            or primary.config.workers != 1
            or primary.config.reload
        ):
            raise ValueError
        host = primary.config.host
        if not primary_host_allowed(host):
            raise ValueError
        application = primary.config.app
        if not isinstance(application, FastAPI) or application.middleware_stack is not None:
            raise ValueError
        runtime = getattr(application.state, "content_live_runtime", None)
        if not isinstance(runtime, ContentLiveRuntime):
            raise ValueError
        composition = runtime.composition
        access = runtime.access
        transport = composition.live.transport
        if (
            application.state.access_application is not access
            or access.environment != "TEST"
            or access.authorization.platform_access_mode is not PlatformAccessMode.ENFORCED
            or application.state.content_live_service is not composition.commands
            or application.state.content_live_v2_service is not composition.publication
            or composition.commands.live is not composition.live
            or not isinstance(transport, LocalRc2HttpsTransport)
            or transport.target.endpoint != configuration.engine_origin
            or runtime.broker_app is application
            or (
                configuration.provisioning is not None
                and configuration.provisioning.broker_endpoint
                != configuration.broker_origin + "/v1"
            )
        ):
            raise ValueError
        services = (
            LocalTlsService(
                "content_broker",
                configuration.broker_origin,
                runtime.broker_app,
                configuration.certificate,
                configuration.private_key,
            ),
            LocalTlsService(
                "rc2_edge",
                configuration.engine_origin,
                Rc2LocalEdge(
                    configuration.engine_origin,
                    allow_data=True,
                    provisioning=configuration.provisioning,
                    allow_normal_readback=configuration.allow_normal_readback,
                ),
                configuration.certificate,
                configuration.private_key,
            ),
        )
        ports = [primary.config.port] + [service.port() for service in services]
        if len(set(ports)) != len(ports):
            raise ValueError
        return services
    except Exception:
        raise LocalListenerError("content_local_network_configuration") from None


@dataclass(frozen=True)
class ContentNetworkRunner:
    primary: uvicorn.Server = field(repr=False)
    configuration: ContentLocalNetwork = field(repr=False)

    @property
    def config(self) -> uvicorn.Config:
        return self.primary.config

    @property
    def started(self) -> bool:
        return self.primary.started

    def run(self) -> None:
        # Recheck the same graph at actual launch; preparation is not a durable authority.
        services = _services(self.primary, self.configuration)
        # Preserve the installed Uvicorn configuration's loop choice. The original Server
        # still owns signals, lifespan and state; no replacement primary Server is created.
        with asyncio.Runner(loop_factory=self.primary.config.get_loop_factory()) as runner:
            runner.run(serve_with_local_services(self.primary, services))


def content_network_runner(
    primary: uvicorn.Server, configuration: ContentLocalNetwork | None = None
) -> uvicorn.Server | ContentNetworkRunner:
    if configuration is None:
        return primary
    _services(primary, configuration)
    return ContentNetworkRunner(primary, configuration)
