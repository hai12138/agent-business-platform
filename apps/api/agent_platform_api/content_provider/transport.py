"""Direct bounded embeddings only. No probe codec, redirects, proxy, fallback or retry."""

import ipaddress
import math
import socket
import time
from collections.abc import Callable
from typing import Protocol
from urllib.parse import urlsplit

from pydantic import SecretStr

from agent_platform_api.persistence.connection import require_standalone_dispatch
from agent_platform_api.provider_boundary import (
    embedding_operation_endpoint,
    model_destination_location,
)
from agent_platform_api.provider_execution.deadline import NetworkDeadline
from agent_platform_api.provider_execution.destination import (
    PinnedHTTPConnection,
    PinnedHTTPSConnection,
)

from .domain import BrokerError


class EmbeddingDestination(Protocol):
    @property
    def endpoint(self) -> str: ...

    @property
    def allowed_addresses(self) -> tuple[str, ...]: ...

    @property
    def deadline_seconds(self) -> int: ...


class DirectEmbeddingTransport:
    def send(
        self,
        admission: EmbeddingDestination,
        body: bytes,
        secret: SecretStr,
        *,
        before_send: Callable[[], float],
    ) -> bytes:
        require_standalone_dispatch()
        if len(body) > 65536:
            raise BrokerError("content_provider_invalid_request")
        remaining = before_send()
        if not math.isfinite(remaining) or remaining <= 0:
            raise BrokerError("content_provider_expired")
        deadline = NetworkDeadline(min(admission.deadline_seconds, remaining))
        connection: PinnedHTTPSConnection | PinnedHTTPConnection | None = None
        try:
            destination = urlsplit(embedding_operation_endpoint(admission.endpoint))
            secure = destination.scheme == "https"
            host, port = destination.hostname, destination.port or (443 if secure else 80)
            if host is None or destination.scheme not in ("https", "http"):
                raise BrokerError()
            answers = deadline.resolve(
                lambda: socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
            )
            addresses = {str(ipaddress.ip_address(row[4][0])) for row in answers}
            if (
                not addresses
                or not addresses <= set(admission.allowed_addresses)
                or model_destination_location(destination.scheme, addresses) is None
            ):
                raise BrokerError("content_provider_denied")
            connection = (
                PinnedHTTPSConnection(host, port, sorted(addresses)[0], deadline)
                if secure
                else PinnedHTTPConnection(host, port, sorted(addresses)[0], deadline)
            )
            key = secret.get_secret_value()
            if not key or len(key) > 8192 or any(not 33 <= ord(c) <= 126 for c in key):
                raise BrokerError("content_provider_denied")
            connection.connect()
            remaining = before_send()  # Recheck after DNS/TLS, immediately before any HTTP byte.
            if not math.isfinite(remaining) or remaining <= 0:
                raise BrokerError("content_provider_expired")
            deadline.limit(time.monotonic() + remaining)
            deadline.remaining()
            connection.request(
                "POST",
                destination.path,
                body=body,
                headers={
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                    "Authorization": "Bearer " + key,
                    "Connection": "close",
                },
            )
            reply = connection.getresponse()
            deadline.remaining()
            if (
                reply.status != 200
                or reply.getheader("Content-Encoding", "identity") != "identity"
                or reply.getheader("Content-Type", "").split(";", 1)[0].strip()
                != "application/json"
            ):
                raise BrokerError("content_provider_unknown")
            length = reply.getheader("Content-Length")
            if length is not None and (
                not length.isascii() or not length.isdecimal() or int(length) > 4194304
            ):
                raise BrokerError("content_provider_unknown")
            raw = reply.read(4194305)
            deadline.remaining()
            if not raw or len(raw) > 4194304 or length is not None and len(raw) != int(length):
                raise BrokerError("content_provider_unknown")
            return raw
        except Exception:
            raise BrokerError("content_provider_unknown") from None
        finally:
            if connection is not None:
                connection.close()
            deadline.close()
