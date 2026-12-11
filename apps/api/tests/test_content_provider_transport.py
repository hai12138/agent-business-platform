"""Pinned transport adapter with synthetic sockets; never contacts a provider."""

from collections.abc import Callable
from typing import Any

import pytest
from pydantic import SecretStr
from test_content_provider_broker import material

from agent_platform_api.content_provider.domain import BrokerError
from agent_platform_api.content_provider.transport import DirectEmbeddingTransport


class Reply:
    status = 200
    headers = {"Content-Type": "application/json", "Content-Length": "2"}
    body = b"{}"

    def getheader(self, name: str, default: str | None = None) -> str | None:
        return self.headers.get(name, default)

    def read(self, maximum: int) -> bytes:
        return self.body[:maximum]


class Connection:
    sends = 0
    connections = 0
    closes = 0
    after_tls: Callable[[], None] | None = None
    reply: Reply = Reply()

    def __init__(self, host: str, port: int, address: object, deadline: object) -> None:
        assert (host, port, address) == ("provider.example.test", 443, ("8.8.8.8",))

    def connect(self) -> None:
        type(self).connections += 1
        callback = type(self).after_tls
        if callback is not None:
            callback()

    def request(self, method: str, path: str, **kwargs: Any) -> None:
        type(self).sends += 1
        assert (method, path) == ("POST", "/v1/embeddings")
        assert kwargs["headers"]["Authorization"] == "Bearer synthetic-key"
        assert kwargs["body"] == b"{}"

    def getresponse(self) -> Reply:
        return type(self).reply

    def close(self) -> None:
        type(self).closes += 1


@pytest.fixture
def connection(monkeypatch: pytest.MonkeyPatch) -> type[Connection]:
    Connection.sends = Connection.connections = Connection.closes = 0
    Connection.after_tls = None
    Connection.reply = Reply()
    monkeypatch.setattr(
        "agent_platform_api.content_provider.transport.PinnedHTTPSConnection", Connection
    )
    monkeypatch.setattr(
        "agent_platform_api.content_provider.transport.socket.getaddrinfo",
        lambda *a, **k: [(2, 1, 6, "", ("8.8.8.8", 443))],
    )
    return Connection


def send(before_send: Callable[[], float] = lambda: 10.0) -> bytes:
    return DirectEmbeddingTransport().send(
        material(), b"{}", SecretStr("synthetic-key"), before_send=before_send
    )


def test_tls_finishes_then_current_authority_precedes_exactly_one_send(
    connection: type[Connection],
) -> None:
    calls = []

    def current() -> float:
        calls.append(connection.connections)
        return 10.0

    assert send(current) == b"{}"
    assert calls == [0, 1]
    assert connection.sends == connection.closes == 1


@pytest.mark.parametrize("phase", ["dns", "tls"])
def test_revoked_during_dns_or_tls_never_sends(
    connection: type[Connection], monkeypatch: pytest.MonkeyPatch, phase: str
) -> None:
    enabled = True

    def revoke() -> None:
        nonlocal enabled
        enabled = False

    if phase == "dns":

        def dns(
            *args: object, **kwargs: object
        ) -> list[tuple[int, int, int, str, tuple[str, int]]]:
            revoke()
            return [(2, 1, 6, "", ("8.8.8.8", 443))]

        monkeypatch.setattr("agent_platform_api.content_provider.transport.socket.getaddrinfo", dns)
    else:
        connection.after_tls = revoke

    def current() -> float:
        if not enabled:
            raise BrokerError("content_provider_denied")
        return 10.0

    with pytest.raises(BrokerError):
        send(current)
    assert connection.sends == 0 and connection.closes == 1


@pytest.mark.parametrize("remaining", [0.0, -1.0, float("inf"), float("nan")])
def test_invalid_or_expired_initial_lifetime_has_no_connection(
    connection: type[Connection], remaining: float
) -> None:
    with pytest.raises(BrokerError):
        send(lambda: remaining)
    assert connection.connections == connection.sends == 0


def test_expiry_after_tls_has_zero_request_bytes(connection: type[Connection]) -> None:
    def current() -> float:
        return 1.0 if connection.connections == 0 else 0.0

    with pytest.raises(BrokerError):
        send(current)
    assert connection.connections == connection.closes == 1 and connection.sends == 0


@pytest.mark.parametrize("address", ["127.0.0.1", "::1", "169.254.169.254", "8.8.4.4"])
def test_dns_rebinding_or_unapproved_ip_rejected(
    connection: type[Connection], monkeypatch: pytest.MonkeyPatch, address: str
) -> None:
    monkeypatch.setattr(
        "agent_platform_api.content_provider.transport.socket.getaddrinfo",
        lambda *a, **k: [(2, 1, 6, "", (address, 443))],
    )
    with pytest.raises(BrokerError):
        send()
    assert connection.connections == connection.sends == 0


@pytest.mark.parametrize(
    "problem",
    ["redirect", "non_json", "compression", "oversize", "truncated", "invalid_length", "empty"],
)
def test_bad_http_response_never_retries(connection: type[Connection], problem: str) -> None:
    reply = Reply()
    reply.headers = dict(reply.headers)
    if problem == "redirect":
        reply.status = 302
    elif problem == "non_json":
        reply.headers["Content-Type"] = "text/html"
    elif problem == "compression":
        reply.headers["Content-Encoding"] = "gzip"
    elif problem == "oversize":
        reply.headers["Content-Length"] = "4194305"
    elif problem == "truncated":
        reply.headers["Content-Length"] = "3"
    elif problem == "invalid_length":
        reply.headers["Content-Length"] = "2,2"
    else:
        reply.body = b""
    connection.reply = reply
    with pytest.raises(BrokerError):
        send()
    assert connection.sends == connection.closes == 1
