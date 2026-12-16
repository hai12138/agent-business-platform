"""Resolve only an exact operator destination, pin a public address, retain normal TLS."""

import http.client
import ipaddress
import socket
import ssl
from collections.abc import Iterable
from typing import cast
from urllib.parse import urlsplit

from agent_platform_api.provider_boundary import model_destination_location

from .deadline import NetworkDeadline
from .domain import ExecutionError, ProviderAdmission

_PER_ADDRESS_SECONDS = 8.0


def _local_http(admission: ProviderAdmission, host: str | None) -> bool:
    target = urlsplit(admission.configuration.endpoint)
    return (
        target.scheme == "http"
        and admission.configuration.protocol == "openai-compatible/1"
        and host is not None
    )


def ordered_addresses(addresses: Iterable[str]) -> tuple[str, ...]:
    """IPv4 first, then IPv6, each ascending: deterministic, never an IPv6 address first."""
    parsed = sorted(
        {ipaddress.ip_address(value) for value in addresses},
        key=lambda item: (item.version, int(item)),
    )
    return tuple(str(item) for item in parsed)


def permitted_destination(
    scheme: str, resolved: Iterable[str], approved: Iterable[str], plaintext_public: bool = False
) -> tuple[str, ...]:
    """The addresses a call may use, in connection order; ValueError when not allowed.

    What was approved decides the rule. An approved local (private/loopback) destination must
    still resolve to a subset of the approved addresses. An approved cloud (public) destination
    may rotate (CDNs do): the dispatch-time resolution must be entirely public."""
    found = set(resolved)
    if not found:
        raise ValueError("no address")
    approved_location = model_destination_location(scheme, approved, plaintext_public)
    if approved_location == "local":
        if (
            not found <= set(approved)
            or model_destination_location(scheme, found, plaintext_public) is None
        ):
            raise ValueError("local destination changed")
    elif approved_location == "cloud":
        if model_destination_location(scheme, found, plaintext_public) != "cloud":
            raise ValueError("cloud destination is not public")
    else:
        raise ValueError("approved destination not allowed")
    return ordered_addresses(found)


def resolve_destination(
    admission: ProviderAdmission, deadline: NetworkDeadline
) -> tuple[str, int, tuple[str, ...]]:
    target = urlsplit(admission.configuration.endpoint)
    host = target.hostname
    local = _local_http(admission, host)
    port = target.port or (80 if local else 443)
    if host is None or (target.scheme != "https" and not local):
        raise ExecutionError("provider_destination_denied")
    try:
        answers = deadline.resolve(lambda: socket.getaddrinfo(host, port, type=socket.SOCK_STREAM))
        addresses = {str(ipaddress.ip_address(row[4][0])) for row in answers}
        options = getattr(admission.configuration, "openai_compatible", None)
        plaintext = local and bool(getattr(options, "allow_plaintext_public_http", False))
        ordered = permitted_destination(
            target.scheme, addresses, admission.allowed_addresses, plaintext
        )
    except Exception:
        raise ExecutionError("provider_destination_denied") from None
    return host, port, ordered


def _addresses(value: str | Iterable[str]) -> tuple[str, ...]:
    found = (value,) if isinstance(value, str) else tuple(value)
    if not found or any(str(ipaddress.ip_address(item)) != item for item in found):
        raise ExecutionError("provider_destination_denied")
    return found


def _connect_in_order(
    addresses: tuple[str, ...], port: int, deadline: NetworkDeadline
) -> socket.socket:
    """TCP connect to the first reachable address. Falls back only on a connect-phase failure, which
    is before any request byte; every address is pinned and the peer is verified."""
    last: OSError | None = None
    for position, address in enumerate(addresses):
        remaining = deadline.remaining()
        last_one = position == len(addresses) - 1
        try:
            connection = socket.create_connection(
                (address, port), remaining if last_one else min(remaining, _PER_ADDRESS_SECONDS)
            )
        except OSError as error:
            last = error
            continue
        try:
            deadline.track(connection)
            if str(ipaddress.ip_address(connection.getpeername()[0])) != address:
                raise ExecutionError("provider_destination_denied")
        except BaseException:
            connection.close()
            raise
        return connection
    if isinstance(last, TimeoutError) and deadline.remaining() <= 0:
        raise last
    raise ExecutionError("provider_connect_failed") from None


class PinnedHTTPSConnection(http.client.HTTPSConnection):
    """Connect to the approved numeric address; certificate hostname remains the origin."""

    def __init__(
        self, host: str, port: int, address: str | Iterable[str], deadline: NetworkDeadline
    ) -> None:
        addresses = _addresses(address)
        if any(model_destination_location("https", (item,)) is None for item in addresses):
            raise ExecutionError("provider_destination_denied")
        context = ssl.create_default_context()
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        super().__init__(host, port, timeout=deadline.remaining(), context=context)
        self._pinned_addresses = addresses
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
        connection = _connect_in_order(self._pinned_addresses, self.port, self._deadline)
        try:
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

    def __init__(
        self, host: str, port: int, address: str | Iterable[str], deadline: NetworkDeadline
    ) -> None:
        addresses = _addresses(address)
        if any(model_destination_location("http", (item,)) != "local" for item in addresses):
            raise ExecutionError("provider_destination_denied")
        super().__init__(host, port, timeout=deadline.remaining())
        self._pinned_addresses = addresses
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
        connection = _connect_in_order(self._pinned_addresses, self.port, self._deadline)
        try:
            self.sock = connection
        except BaseException:
            connection.close()
            raise
