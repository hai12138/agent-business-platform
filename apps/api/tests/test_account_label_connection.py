"""Offline connection order, fixed origin and shared-deadline regression tests."""

import http.client
import io
import socket
import ssl
import threading
import time
from types import SimpleNamespace
from typing import Any, cast

import pytest
from test_provider_destination import BlockedSocket

from agent_platform_api.account_labels.connection import AccountHTTPSConnection, account_tls_context
from agent_platform_api.provider_execution.deadline import NetworkDeadline


class Deadline:
    def __init__(self) -> None:
        self.events: list[object] = []
        self.expired = False

    def remaining(self) -> float:
        if self.expired:
            raise TimeoutError("expired")
        return 1.0

    def resolve(self, call: Any) -> Any:
        self.events.append("dns")
        return call()

    def track(self, sock: Any) -> None:
        self.events.append(("track", sock.name))


@pytest.fixture
def wire(monkeypatch: pytest.MonkeyPatch) -> Any:
    deadline = Deadline()
    state = SimpleNamespace(
        deadline=deadline, failure="", contexts=[], sockets=[], peer="127.0.0.1"
    )

    class Socket:
        def __init__(self, name: str) -> None:
            self.name, self.closed = name, False
            state.sockets.append(self)

        def connect(self, address: object) -> None:
            deadline.events.append(("connect", address))
            if state.failure == "connect":
                raise OSError("synthetic")

        def getpeername(self) -> tuple[str, int]:
            return ("127.0.0.2" if state.failure == "peer" else state.peer, 19445)

        def do_handshake(self) -> None:
            deadline.events.append("handshake")
            if state.failure == "handshake":
                raise OSError("synthetic")

        def close(self) -> None:
            self.closed = True

    original = ssl.create_default_context

    def context() -> ssl.SSLContext:
        result = original()
        state.contexts.append(result)

        def wrap(raw: object, **kwargs: object) -> Any:
            deadline.events.append(("wrap", kwargs))
            return Socket("tls")

        monkeypatch.setattr(result, "wrap_socket", wrap)
        return result

    monkeypatch.delenv("SSLKEYLOGFILE", raising=False)
    monkeypatch.setattr(ssl, "create_default_context", context)
    monkeypatch.setattr(socket, "socket", lambda *_a: Socket("raw"))
    monkeypatch.setattr(socket, "getaddrinfo", lambda *_a, **_k: [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 19445)),
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.2", 19445)),
    ])
    return state


def test_tls_verification_and_registration_before_every_blocking_step(wire: Any) -> None:
    connection = AccountHTTPSConnection(
        "localhost", 19445, wire.deadline, context=account_tls_context()
    )
    connection.connect()
    context = wire.contexts[0]
    assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname
    assert context.minimum_version >= ssl.TLSVersion.TLSv1_2
    assert wire.deadline.events == [
        "dns", ("track", "raw"), ("connect", ("127.0.0.1", 19445)),
        ("wrap", {"server_hostname": "localhost", "do_handshake_on_connect": False}),
        ("track", "tls"), "handshake",
    ]
    connection.close()
    assert wire.sockets[-1].closed


@pytest.mark.parametrize("failure", ["connect", "peer", "handshake"])
def test_failure_closes_owned_sockets_without_retry(wire: Any, failure: str) -> None:
    wire.failure = failure
    connection = AccountHTTPSConnection(
        "localhost", 19445, wire.deadline, context=account_tls_context()
    )
    with pytest.raises((OSError, ValueError)):
        connection.connect()
    assert all(sock.closed for sock in wire.sockets)
    assert sum(isinstance(e, tuple) and e[0] == "connect" for e in wire.deadline.events) == 1
    assert connection.sock is None


@pytest.mark.parametrize("mode", ["dual", "ipv6_only", "failure"])
def test_one_deterministic_address_without_connect_fallback(
    wire: Any, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    ipv6 = (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("::1", 19445, 0, 0))
    ipv4 = (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 19445))
    answers = [ipv6] if mode == "ipv6_only" else [ipv6, ipv4]
    monkeypatch.setattr(socket, "getaddrinfo", lambda *_a, **_k: answers)
    families = []
    create_socket = socket.socket

    def create(family: int, kind: int, protocol: int) -> Any:
        families.append(family)
        return create_socket(family, kind, protocol)

    monkeypatch.setattr(socket, "socket", create)
    wire.peer = "::1" if mode == "ipv6_only" else "127.0.0.1"
    connection = AccountHTTPSConnection(
        "localhost", 19445, wire.deadline, context=account_tls_context()
    )
    if mode == "failure":
        wire.failure = "connect"
        with pytest.raises(OSError):
            connection.connect()
    else:
        connection.connect()
    assert families == [socket.AF_INET6 if mode == "ipv6_only" else socket.AF_INET]
    expected = ipv6[4] if mode == "ipv6_only" else ipv4[4]
    assert [event for event in wire.deadline.events if isinstance(event, tuple)
            and event[0] == "connect"] == [("connect", expected)]
    assert wire.deadline.events.count("dns") == 1
    connection.close()


def test_keylog_rejected_before_context_and_tunnel_before_dns(
    wire: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SSLKEYLOGFILE", "synthetic-only")
    with pytest.raises(ValueError):
        AccountHTTPSConnection("localhost", 19445, wire.deadline, context=account_tls_context())
    assert wire.contexts == []
    monkeypatch.delenv("SSLKEYLOGFILE")
    connection = AccountHTTPSConnection(
        "localhost", 19445, wire.deadline, context=account_tls_context()
    )
    connection.set_tunnel("untrusted.invalid")
    with pytest.raises(ValueError):
        connection.connect()
    assert wire.deadline.events == []


@pytest.mark.parametrize("host,port", [("other/path", 443), ("user@host", 443), ("host", 0)])
def test_invalid_origin_fails_before_context(wire: Any, host: str, port: int) -> None:
    with pytest.raises(ValueError):
        AccountHTTPSConnection(host, port, wire.deadline, context=cast(ssl.SSLContext, None))
    assert wire.contexts == []


def test_interim_responses_and_status_read_cannot_extend_deadline() -> None:
    deadline: Any = Deadline()

    class Interim(io.BytesIO):
        def readline(self, size: int | None = -1) -> bytes:
            result = super().readline(size)
            deadline.expired = self.tell() >= 50
            return result

    stream = Interim(b"HTTP/1.1 100 Continue\r\n\r\n" * 10)
    connection = AccountHTTPSConnection("localhost", 19445, deadline, context=account_tls_context())
    sock: Any = SimpleNamespace(makefile=lambda _mode: stream)
    response = connection.response_class(sock)
    with pytest.raises(TimeoutError):
        response.begin()
    assert stream.tell() < len(stream.getvalue())
    response.close()


def test_watchdog_interrupts_incomplete_headers() -> None:
    context = account_tls_context()
    deadline = NetworkDeadline(0.05)
    sock: Any = BlockedSocket(b"HTTP/1.1 200 OK\r\nX-Slow: partial")
    connection = AccountHTTPSConnection("localhost", 19445, deadline, context=context)
    response = connection.response_class(sock)
    try:
        deadline.track(sock)
        with pytest.raises((TimeoutError, OSError, ValueError, http.client.HTTPException)):
            response.begin()
        assert sock.closed_event.is_set() and sock.closed >= 1
    finally:
        response.close()
        sock.close()
        deadline.close()


def test_dns_wait_uses_the_shared_deadline(monkeypatch: pytest.MonkeyPatch) -> None:
    release, finished = threading.Event(), threading.Event()
    attempts: list[str] = []

    def resolve(host: str, *_args: object, **_kwargs: object) -> list[Any]:
        attempts.append(host)
        try:
            release.wait(2)
            return []
        finally:
            finished.set()

    monkeypatch.setattr(socket, "getaddrinfo", resolve)
    context = account_tls_context()
    deadline = NetworkDeadline(0.05)
    connection = AccountHTTPSConnection("localhost", 19445, deadline, context=context)
    started = time.monotonic()
    try:
        with pytest.raises(TimeoutError):
            connection.connect()
        assert time.monotonic() - started < 1
        assert attempts == ["localhost"] and connection.sock is None
    finally:
        release.set()
        finished.wait(2)
        connection.close()
        deadline.close()


def test_expired_connection_starts_no_dns_or_socket(wire: Any) -> None:
    connection = AccountHTTPSConnection(
        "localhost", 19445, wire.deadline, context=account_tls_context()
    )
    wire.deadline.expired = True
    with pytest.raises(TimeoutError):
        connection.connect()
    assert wire.deadline.events == [] and wire.sockets == []


def test_context_is_prepared_outside_deadline_and_unsafe_context_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    context = account_tls_context()
    calls: list[object] = []
    monkeypatch.setattr(ssl, "create_default_context", lambda: calls.append("unexpected"))
    deadline: Any = Deadline()
    connection = AccountHTTPSConnection("localhost", 19445, deadline, context=context)
    assert calls == []
    context.check_hostname = False
    with pytest.raises(ValueError):
        AccountHTTPSConnection("localhost", 19445, deadline, context=context)
    deadline.expired = True
    with pytest.raises(TimeoutError):
        AccountHTTPSConnection("localhost", 19445, deadline, context=context)
    assert calls == []
    connection.close()


def test_watchdog_interrupts_blocked_tls_handshake(monkeypatch: pytest.MonkeyPatch) -> None:
    context = account_tls_context()
    raw: Any = BlockedSocket(b"")
    handshake_closed: list[bool] = []

    class TLS(BlockedSocket):
        def do_handshake(self) -> None:
            handshake_closed.append(self.closed_event.wait(1))

    tls: Any = TLS(b"")
    original_socket = socket.socket

    class SocketFactory:
        shutdown = staticmethod(original_socket.shutdown)

        def __call__(self, *_args: object) -> Any:
            return raw

    monkeypatch.setattr(socket, "socket", SocketFactory())
    monkeypatch.setattr(socket, "getaddrinfo", lambda *_a, **_k: [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 19445)),
    ])
    monkeypatch.setattr(raw, "connect", lambda address: None)
    monkeypatch.setattr(raw, "getpeername", lambda: ("127.0.0.1", 19445))
    monkeypatch.setattr(context, "wrap_socket", lambda *_a, **_k: tls)
    deadline = NetworkDeadline(0.05)
    connection = AccountHTTPSConnection("localhost", 19445, deadline, context=context)
    try:
        with pytest.raises(TimeoutError):
            connection.connect()
        assert handshake_closed == [True]
        assert tls.closed_event.is_set() and raw.closed_event.is_set()
        assert connection.sock is None
    finally:
        connection.close()
        raw.close()
        tls.close()
        deadline.close()
