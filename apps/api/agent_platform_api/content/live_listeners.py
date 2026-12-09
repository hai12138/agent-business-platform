"""Opt-in local TLS listeners in the existing API process; no startup or qualification.

The API-only path delegates unchanged. New listeners are independent ASGI applications,
never mounted into the Human API. Actual topology/trust and authority remain operator inputs.
"""

import asyncio
import ssl
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

import uvicorn
from fastapi import FastAPI
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from agent_platform_api.knowledge_engine.origins import (
    host_allowed,
    listen_host,
    primary_host_allowed,
)
from agent_platform_api.knowledge_engine.rc2_local_edge import Rc2LocalEdge
from agent_platform_api.local_credential_server import verify_server_tls


class LocalListenerError(Exception):
    pass


@dataclass(frozen=True)
class LocalTlsService:
    kind: Literal["content_broker", "rc2_edge"]
    origin: str
    application: ASGIApp = field(repr=False)
    certificate: Path = field(repr=False)
    private_key: Path = field(repr=False)

    def port(self) -> int:
        try:
            parsed = urlsplit(self.origin)
            if (
                self.kind not in ("content_broker", "rc2_edge")
                or parsed.scheme != "https"
                or not host_allowed(parsed.hostname)
                or parsed.port is None
                or not 1024 <= parsed.port <= 65535
                or self.origin != f"https://{parsed.hostname}:{parsed.port}"
                or not callable(self.application)
            ):
                raise ValueError
            if self.kind == "content_broker":
                if not isinstance(self.application, FastAPI) or [
                    (getattr(route, "path", None), getattr(route, "methods", None))
                    for route in self.application.routes
                ] != [("/v1/embeddings", {"POST"})]:
                    raise ValueError
            elif (
                not isinstance(self.application, Rc2LocalEdge)
                or self.application.origin != self.origin
            ):
                raise ValueError
            return parsed.port
        except (TypeError, ValueError):
            raise LocalListenerError("local_listener_configuration") from None


class _BoundedApplication:
    def __init__(self, application: ASGIApp, seconds: float) -> None:
        self.application, self.seconds = application, seconds

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.application(scope, receive, send)
            return
        started = False

        async def tracked(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            async with asyncio.timeout(self.seconds):
                await self.application(scope, receive, tracked)
        except Exception:
            # Never log raw request/response values or exception chains, including late effects.
            # After a response starts the server closes an incomplete response; do not replace it.
            if not started:
                body = b'{"code":"local_listener_unavailable"}'
                await send(
                    {
                        "type": "http.response.start",
                        "status": 503,
                        "headers": [
                            (b"content-type", b"application/json"),
                            (b"cache-control", b"no-store"),
                            (b"content-length", str(len(body)).encode()),
                        ],
                    }
                )
                await send({"type": "http.response.body", "body": body})


class _SecondaryServer(uvicorn.Server):
    @contextmanager
    def capture_signals(self) -> Iterator[None]:
        # The retained primary Server remains the only process signal owner.
        yield


def _server(service: LocalTlsService) -> uvicorn.Server:
    return _SecondaryServer(
        uvicorn.Config(
            _BoundedApplication(
                service.application, 30.0 if service.kind == "content_broker" else 20.0
            ),
            host=listen_host(urlsplit(service.origin).hostname or "localhost"),
            port=service.port(),
            workers=1,
            reload=False,
            proxy_headers=False,
            forwarded_allow_ips="",
            access_log=False,
            log_config=None,
            log_level=None,  # Do not reconfigure the existing primary's process-wide loggers.
            server_header=False,
            date_header=False,
            http="h11",
            ws="none",
            lifespan="on",
            limit_concurrency=8,
            timeout_keep_alive=2,
            timeout_graceful_shutdown=5,
            h11_max_incomplete_event_size=16384,
            ssl_certfile=str(service.certificate),
            ssl_keyfile=str(service.private_key),
            ssl_version=ssl.PROTOCOL_TLS_SERVER,
        )
    )


async def _serve(server: uvicorn.Server) -> None:
    try:
        await server.serve()
    except SystemExit:
        # Uvicorn reports a bind failure with SystemExit; keep it inside this owned group.
        raise LocalListenerError("local_listener_startup_failed") from None


async def _stop(servers: tuple[uvicorn.Server, ...], tasks: tuple[asyncio.Task[None], ...]) -> None:
    for server in servers:
        server.should_exit = True
    _, pending = await asyncio.wait(tasks, timeout=7.0)
    if pending:
        # Close only sockets belonging to these explicit Server objects, never other services.
        for server in servers:
            server.force_exit = True
            for listener in getattr(server, "servers", ()):
                listener.close()
        for task in pending:
            task.cancel()
        _, remaining = await asyncio.wait(pending, timeout=1.0)
        if remaining:
            for task in remaining:
                task.add_done_callback(lambda done: None if done.cancelled() else done.exception())
            raise LocalListenerError("local_listener_shutdown_unverified")
    # Consume exceptions without emitting application payloads or exception chains.
    for task in tasks:
        if not task.cancelled():
            task.exception()


async def serve_with_local_services(
    primary: uvicorn.Server,
    services: tuple[LocalTlsService, ...] | None = None,
) -> None:
    """Explicit process owner. None keeps the original primary serve/shutdown behavior.

    When enabled, all listeners must become ready within 20 seconds. Any child exit shuts
    down the group; there is no respawn. Primary retains signal handling and its lifespan.
    This function is not called by default application or launcher composition.
    """
    if not services:
        await primary.serve()
        return
    try:
        host = primary.config.host
        if not primary_host_allowed(host):
            raise ValueError
        if primary.started or primary.should_exit or len(services) > 2:
            raise ValueError
        ports = [primary.config.port] + [service.port() for service in services]
        if len(ports) != len(set(ports)) or len({s.kind for s in services}) != len(services):
            raise ValueError
        for service in services:
            if (
                verify_server_tls(
                    service.origin, str(service.certificate), str(service.private_key)
                )
                != service.port()
            ):
                raise ValueError
    except Exception:
        raise LocalListenerError("local_listener_configuration") from None
    servers = (primary,) + tuple(_server(service) for service in services)
    tasks = tuple(asyncio.create_task(_serve(server)) for server in servers)
    failure: str | None = None
    try:
        async with asyncio.timeout(20.0):
            while not all(server.started for server in servers):
                if any(task.done() for task in tasks):
                    raise LocalListenerError("local_listener_startup_failed")
                await asyncio.sleep(0.01)
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        if not tasks[0].done() or any(
            task.done() and (task.cancelled() or task.exception() is not None) for task in tasks
        ):
            raise LocalListenerError("local_listener_runtime_failed")
    except Exception as error:
        failure = (
            str(error) if isinstance(error, LocalListenerError) else "local_listener_startup_failed"
        )
    finally:
        await _stop(servers, tasks)
    if failure is not None:
        raise LocalListenerError(failure) from None
