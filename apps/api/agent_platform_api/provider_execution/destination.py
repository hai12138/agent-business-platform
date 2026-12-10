"""Resolve only an exact operator destination, pin a public address, retain normal TLS."""

import http.client
import ipaddress
import socket
import ssl
from typing import cast
from urllib.parse import urlsplit

from agent_platform_api.provider_boundary import model_destination_location

from .deadline import NetworkDeadline
from .domain import ExecutionError, ProviderAdmission


def _local_http(admission: ProviderAdmission, host: str | None) -> bool:
    target = urlsplit(admission.configuration.endpoint)
    return (
        target.scheme == "http"
        and admission.configuration.protocol == "openai-compatible/1"
        and host is not None
    )


def resolve_destination(
    admission: ProviderAdmission, deadline: NetworkDeadline
) -> tuple[str, int, str]:
    target = urlsplit(admission.configuration.endpoint)
    host = target.hostname
    local = _local_http(admission, host)
    port = target.port or (80 if local else 443)
    if host is None or (target.scheme != "https" and not local):
        raise ExecutionError("provider_destination_denied")
    try:
        answers = deadline.resolve(lambda: socket.getaddrinfo(host, port, type=socket.SOCK_STREAM))
        addresses = {str(ipaddress.ip_address(row[4][0])) for row in answers}
        if not addresses or not addresses <= set(admission.allowed_addresses):
            raise ValueError
        # one policy: https to public addresses, or http/https to loopback and private ranges
        if model_destination_location(target.scheme, addresses) is None:
            raise ValueError
    except Exception:
        raise ExecutionError("provider_destination_denied") from None
    return host, port, sorted(addresses)[0]


class PinnedHTTPSConnection(http.client.HTTPSConnection):
    """Connect to the approved numeric address; certificate hostname remains the origin."""

    def __init__(self, host: str, port: int, address: str, deadline: NetworkDeadline) -> None:
        parsed = ipaddress.ip_address(address)
        if str(parsed) != address or model_destination_location("https", (address,)) is None:
            raise ExecutionError("provider_destination_denied")
        context = ssl.create_default_context()
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        super().__init__(host, port, timeout=deadline.remaining(), context=context)
        self._pinned_address = address
        self._trusted_context = context
        self._deadline = deadline

        class Response(http.client.HTTPResponse):
            def _read_status(self) -> tuple[str, int, str]:
                deadline.remaining()
                result = super()._read_status()  # type: ignore[misc]
                deadline.remaining()
                return cast(tuple[str, int, str], result)

        self.response_class = Response

    def connect(self) -> None:
        if getattr(self, "_tunnel_host", None) is not None:
            raise ExecutionError("provider_destination_denied")
        connection = socket.create_connection(
            (self._pinned_address, self.port), self._deadline.remaining()
        )
        try:
            self._deadline.track(connection)
            if str(ipaddress.ip_address(connection.getpeername()[0])) != self._pinned_address:
                raise ExecutionError("provider_destination_denied")
            # Track the SSLSocket before its handshake; wrap_socket detaches raw fd.
            self.sock = self._trusted_context.wrap_socket(
                connection, server_hostname=self.host, do_handshake_on_connect=False
            )
            self._deadline.track(self.sock)
            self.sock.do_handshake()
            self._deadline.remaining()
        except BaseException:
            connection.close()
            raise


class PinnedHTTPConnection(http.client.HTTPConnection):
    """Plain-HTTP counterpart for loopback-local destinations only."""

    def __init__(self, host: str, port: int, address: str, deadline: NetworkDeadline) -> None:
        parsed = ipaddress.ip_address(address)
        if str(parsed) != address or model_destination_location("http", (address,)) != "local":
            raise ExecutionError("provider_destination_denied")
        super().__init__(host, port, timeout=deadline.remaining())
        self._pinned_address = address
        self._deadline = deadline

        class Response(http.client.HTTPResponse):
            def _read_status(self) -> tuple[str, int, str]:
                deadline.remaining()
                result = super()._read_status()  # type: ignore[misc]
                deadline.remaining()
                return cast(tuple[str, int, str], result)

        self.response_class = Response

    def connect(self) -> None:
        if getattr(self, "_tunnel_host", None) is not None:
            raise ExecutionError("provider_destination_denied")
        connection = socket.create_connection(
            (self._pinned_address, self.port), self._deadline.remaining()
        )
        try:
            self._deadline.track(connection)
            if str(ipaddress.ip_address(connection.getpeername()[0])) != self._pinned_address:
                raise ExecutionError("provider_destination_denied")
            self.sock = connection
        except BaseException:
            connection.close()
            raise
