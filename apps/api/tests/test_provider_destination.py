"""Offline DNS, TLS sequencing and bounded blocking-I/O doubles; no outbound socket."""

import http.client
import io
import socket
import threading
import time
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any, cast

import pytest
from test_provider_http import OfflineConnection, OfflineWire, configured

from agent_platform_api.provider_boundary import ProviderBoundaryError
from agent_platform_api.provider_execution.deadline import NetworkDeadline
from agent_platform_api.provider_execution.destination import (
    PinnedHTTPSConnection,
    resolve_destination,
)
from agent_platform_api.provider_execution.domain import ExecutionError
from agent_platform_api.provider_http import ProviderHttpClient


@pytest.mark.parametrize(
    "addresses", [[], ["127.0.0.1"], ["1.1.1.1", "10.0.0.5"], ["169.254.1.1"], ["8.8.8.8", "::1"]]
)
def test_dns_must_be_entirely_admitted(
    monkeypatch: pytest.MonkeyPatch, addresses: list[str]
) -> None:
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *a, **k: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 443)) for address in addresses
        ],
    )
    admission: Any = SimpleNamespace(
        configuration=SimpleNamespace(endpoint="https://provider.invalid/test"),
        allowed_addresses=("1.1.1.1",),
    )
    deadline = NetworkDeadline(1)
    try:
        with pytest.raises(ExecutionError, match="provider_destination_denied"):
            resolve_destination(admission, deadline)
    finally:
        deadline.close()


@pytest.mark.parametrize("expiry_point", ["tls", "authority", "credential"])
def test_price_expiry_between_checks_never_sends(
    monkeypatch: pytest.MonkeyPatch, expiry_point: str
) -> None:
    from test_deepseek_protocol import configured as deepseek_configuration

    import agent_platform_api.provider_http as module

    wire = OfflineWire()
    config = deepseek_configuration()
    assert config.deepseek is not None
    cutoff = config.deepseek.price_valid_until
    now = [cutoff - timedelta(seconds=30)]

    class Clock:
        @staticmethod
        def now(_zone: Any) -> datetime:
            return now[0]

    monkeypatch.setattr(module, "datetime", Clock)
    connected = [False]

    class DelayedTLS(OfflineConnection):
        def __init__(self) -> None:
            super().__init__(wire)
            self.sock = None  # type: ignore[assignment]

        def connect(self) -> None:
            connected[0] = True
            self.sock = self
            if expiry_point == "tls":
                now[0] = cutoff

    def current() -> bool:
        if connected[0] and expiry_point == "authority":
            now[0] = cutoff
        return False

    def resolve(reference: Any) -> Any:
        value = wire.credential(reference)
        if expiry_point == "credential":
            now[0] = cutoff
        return value

    deadline = NetworkDeadline(10)
    try:
        with pytest.raises(ProviderBoundaryError, match="provider_price_unavailable") as error:
            ProviderHttpClient(
                config,
                resolve,
                connection_factory=lambda *args: cast(http.client.HTTPSConnection, DelayedTLS()),
            ).generate_with_usage(
                evidence=config.evidence,
                context_kind=config.allowed_context,
                context={},
                cancelled=current,
                network_deadline=deadline,
            )
        assert not error.value.outcome_unknown and not wire.requests and wire.closed == 1
        assert len(wire.credentials) == (1 if expiry_point == "credential" else 0)
    finally:
        deadline.close()


def test_price_cutoff_shortens_io_watchdog_before_handshake() -> None:
    from test_deepseek_protocol import configured as deepseek_configuration

    wire = OfflineWire()
    config = deepseek_configuration()
    assert config.deepseek is not None
    config = config.model_copy(
        update={
            "deepseek": config.deepseek.model_copy(
                update={"price_valid_until": datetime.now(UTC) + timedelta(seconds=1)}
            )
        }
    )
    deadline = NetworkDeadline(10)

    class InspectTLS(OfflineConnection):
        def __init__(self) -> None:
            super().__init__(wire)
            self.sock = None  # type: ignore[assignment]

        def connect(self) -> None:
            assert 0 < deadline.remaining() <= 1
            assert deadline._timer.interval <= 1
            raise TimeoutError

    try:
        with pytest.raises(ProviderBoundaryError) as error:
            ProviderHttpClient(
                config,
                wire.credential,
                connection_factory=lambda *args: cast(http.client.HTTPSConnection, InspectTLS()),
            ).generate_with_usage(
                evidence=config.evidence,
                context_kind=config.allowed_context,
                context={},
                network_deadline=deadline,
            )
        assert not error.value.outcome_unknown and not wire.credentials and not wire.requests
    finally:
        deadline.close()


def test_dns_timeout_returns_with_one_bounded_retained_resolver() -> None:
    entered, release = threading.Event(), threading.Event()

    def resolver() -> int:
        entered.set()
        assert release.wait(2)
        return 1

    deadline = NetworkDeadline(0.05)
    started = time.monotonic()
    try:
        with pytest.raises(TimeoutError):
            deadline.resolve(resolver)
        assert entered.is_set() and time.monotonic() - started < 1
        second = NetworkDeadline(1)
        try:
            with pytest.raises(TimeoutError, match="provider_resolver_busy"):
                second.resolve(lambda: 2)
        finally:
            second.close()
    finally:
        release.set()
        deadline.close()


class BlockedSocket(socket.socket):
    def __init__(self, prefix: bytes) -> None:
        super().__init__(socket.AF_INET, socket.SOCK_STREAM)
        self.closed_event = threading.Event()
        self.prefix = prefix
        self.closed = 0

    def settimeout(self, value: float | None) -> None:
        assert value is not None and value > 0

    def shutdown(self, _how: int) -> None:
        raise AssertionError("TLS shutdown override must never run concurrently with sending")

    def close(self) -> None:
        super().close()
        self.closed_event.set()
        self.closed += 1

    def makefile(
        self,
        mode: str = "r",
        buffering: int | None = None,
        *,
        encoding: str | None = None,
        errors: str | None = None,
        newline: str | None = None,
    ) -> Any:
        source = self

        class Reader(io.BytesIO):
            def readline(self, size: int | None = -1) -> bytes:
                line = super().readline(size)
                if not line:
                    assert source.closed_event.wait(2), (
                        "total deadline did not interrupt blocked header"
                    )
                return line

        return Reader(self.prefix)


def test_watchdog_interrupts_tcp_before_tls_close() -> None:
    left, right = socket.socketpair()

    class TLSLike(socket.socket):
        def shutdown(self, _how: int) -> None:
            raise AssertionError("would clear TLS state before TCP shutdown")

        def close(self) -> None:
            # Model the dangerous interleave: SSL close clears state, then another
            # writer attempts plaintext. The base shutdown must already forbid it.
            with pytest.raises(OSError):
                socket.socket.sendall(self, b"synthetic-private-application-data")
            super().close()

    wrapped = TLSLike(fileno=left.detach())
    try:
        NetworkDeadline._shutdown(wrapped)
        assert right.recv(1) == b""
    finally:
        right.close()


@pytest.mark.parametrize(
    "prefix",
    [
        b"HTTP/1.1 200 OK\r\nX-Slow: partial",
        b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n",
    ],
)
def test_total_deadline_interrupts_header_and_chunk_metadata(prefix: bytes) -> None:
    deadline = NetworkDeadline(0.05)
    sock: Any = BlockedSocket(prefix)
    started = time.monotonic()
    try:
        deadline.track(sock)
        connection = PinnedHTTPSConnection("provider.invalid", 443, "1.1.1.1", deadline)
        response = connection.response_class(sock, method="POST")
        try:
            response.begin()
            response.read1(100)
        except (OSError, ValueError, http.client.HTTPException):
            pass
        with pytest.raises(TimeoutError):
            deadline.remaining()
        assert sock.closed_event.is_set() and sock.closed >= 1
        assert time.monotonic() - started < 1
    finally:
        deadline.close()


def test_continuous_interim_responses_cannot_skip_deadline(monkeypatch: pytest.MonkeyPatch) -> None:
    now = [0.0]
    monkeypatch.setattr(time, "monotonic", lambda: now[0])

    class Interim:
        count = 0

        def readline(self, _size: int = -1) -> bytes:
            self.count += 1
            now[0] += 0.2
            return b"HTTP/1.1 100 Continue\r\n" if self.count % 2 else b"\r\n"

        def close(self) -> None:
            pass

    sock: Any = SimpleNamespace(makefile=lambda mode: Interim())
    deadline = NetworkDeadline(1)
    try:
        connection = PinnedHTTPSConnection("provider.invalid", 443, "1.1.1.1", deadline)
        response = connection.response_class(sock, method="POST")
        with pytest.raises(TimeoutError):
            response.begin()
        assert now[0] <= 1.4
    finally:
        deadline.close()


def test_revoke_during_tls_sends_no_request_and_resolves_no_secret() -> None:
    wire = OfflineWire()

    class DelayedTLS(OfflineConnection):
        def __init__(self) -> None:
            super().__init__(wire)
            self.sock = None  # type: ignore[assignment]

        def connect(self) -> None:
            wire.cancelled = True
            self.sock = self

    deadline = NetworkDeadline(1)
    try:
        config = configured()
        client = ProviderHttpClient(
            config,
            wire.credential,
            connection_factory=lambda *a: cast(http.client.HTTPSConnection, DelayedTLS()),
        )
        with pytest.raises(ProviderBoundaryError, match="provider_cancelled") as error:
            client.generate_with_usage(
                evidence=config.evidence,
                context_kind=config.allowed_context,
                context={},
                cancelled=lambda: wire.cancelled,
                network_deadline=deadline,
            )
        assert not error.value.outcome_unknown
        assert not wire.credentials and not wire.requests and wire.closed == 1
    finally:
        deadline.close()


def _admission(endpoint: str, allowed: tuple[str, ...], protocol: str = "deepseek-chat/1") -> Any:
    return SimpleNamespace(
        configuration=SimpleNamespace(endpoint=endpoint, protocol=protocol),
        allowed_addresses=allowed,
    )


def _resolves(monkeypatch: pytest.MonkeyPatch, *addresses: str) -> None:
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *a, **k: [
            (
                socket.AF_INET6 if ":" in item else socket.AF_INET,
                socket.SOCK_STREAM,
                6,
                "",
                (item, 443),
            )
            for item in addresses
        ],
    )


def test_an_approved_cloud_host_may_rotate_to_other_public_addresses_ipv4_first(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _resolves(monkeypatch, "2408:8720::1", "123.54.208.173", "8.8.8.8", "2408:8720::2")
    deadline = NetworkDeadline(1)
    try:
        host, port, addresses = resolve_destination(
            _admission("https://api.deepseek.com/chat/completions", ("1.71.87.129", "240e:946::1")),
            deadline,
        )
    finally:
        deadline.close()
    assert (host, port) == ("api.deepseek.com", 443)
    assert addresses == ("8.8.8.8", "123.54.208.173", "2408:8720::1", "2408:8720::2")


def test_an_approved_local_host_must_still_resolve_to_the_approved_addresses(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    admission = _admission("http://llm.intranet:8000/v1", ("192.168.1.5",), "openai-compatible/1")
    deadline = NetworkDeadline(1)
    try:
        _resolves(monkeypatch, "192.168.1.5")
        assert resolve_destination(admission, deadline)[2] == ("192.168.1.5",)
        _resolves(monkeypatch, "192.168.1.6")
        with pytest.raises(ExecutionError, match="provider_destination_denied"):
            resolve_destination(admission, deadline)
        _resolves(monkeypatch, "192.168.1.5", "8.8.8.8")
        with pytest.raises(ExecutionError, match="provider_destination_denied"):
            resolve_destination(admission, deadline)
    finally:
        deadline.close()


def test_an_approved_cloud_host_that_resolves_to_a_private_address_is_denied(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _resolves(monkeypatch, "10.1.2.3")
    deadline = NetworkDeadline(1)
    try:
        with pytest.raises(ExecutionError, match="provider_destination_denied"):
            resolve_destination(_admission("https://api.deepseek.com/x", ("8.8.8.8",)), deadline)
    finally:
        deadline.close()


class _FakeSocket:
    def __init__(self, address: str) -> None:
        self.address = address
        self.closed = False

    def settimeout(self, value: float) -> None: ...
    def getpeername(self) -> tuple[str, int]:
        return (self.address, 443)

    def close(self) -> None:
        self.closed = True

    def shutdown(self, how: int) -> None: ...


def test_connect_falls_back_to_the_next_address_only_before_any_byte(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from agent_platform_api.provider_execution.destination import PinnedHTTPConnection

    tried: list[str] = []

    def create(target: tuple[str, int], timeout: float) -> _FakeSocket:
        tried.append(target[0])
        if target[0] == "::1":
            raise OSError("Network is unreachable")
        return _FakeSocket(target[0])

    monkeypatch.setattr(socket, "create_connection", create)
    deadline = NetworkDeadline(5)
    try:
        connection = PinnedHTTPConnection("llm.intranet", 8000, ("127.0.0.1", "::1"), deadline)
        connection.connect()
        assert tried == ["127.0.0.1"]
        connection.close()
        tried.clear()
        reordered = PinnedHTTPConnection("llm.intranet", 8000, ("::1", "127.0.0.1"), deadline)
        reordered.connect()
        assert tried == ["::1", "127.0.0.1"] and isinstance(reordered.sock, _FakeSocket)
        assert reordered.sock.address == "127.0.0.1"
    finally:
        deadline.close()


def test_when_every_address_fails_to_connect_the_error_is_provider_connect_failed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from agent_platform_api.provider_execution.destination import PinnedHTTPConnection

    def refuse(target: tuple[str, int], timeout: float) -> None:
        raise ConnectionRefusedError("closed")

    monkeypatch.setattr(socket, "create_connection", refuse)
    deadline = NetworkDeadline(5)
    try:
        connection = PinnedHTTPConnection("llm.intranet", 8000, ("127.0.0.1", "::1"), deadline)
        with pytest.raises(ExecutionError, match="provider_connect_failed"):
            connection.connect()
    finally:
        deadline.close()


def test_a_connection_is_not_retried_after_the_request_started(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from agent_platform_api.provider_execution.destination import PinnedHTTPConnection

    opened: list[str] = []

    class Sock(_FakeSocket):
        def sendall(self, data: bytes) -> None:
            raise BrokenPipeError("peer reset")

    def create(target: tuple[str, int], timeout: float) -> Sock:
        opened.append(target[0])
        return Sock(target[0])

    monkeypatch.setattr(socket, "create_connection", create)
    deadline = NetworkDeadline(5)
    try:
        connection = PinnedHTTPConnection("llm.intranet", 8000, ("127.0.0.1", "::1"), deadline)
        connection.connect()
        with pytest.raises(BrokenPipeError):
            connection.request("POST", "/v1/x", body=b"{}")
        assert opened == ["127.0.0.1"]
    finally:
        deadline.close()


def test_a_public_plain_http_destination_needs_the_owner_acknowledgement(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def admission(flag: bool) -> Any:
        value = _admission("http://203.0.114.98:20090/v1", ("203.0.114.98",), "openai-compatible/1")
        value.configuration.openai_compatible = SimpleNamespace(allow_plaintext_public_http=flag)
        return value

    _resolves(monkeypatch, "203.0.114.98")
    deadline = NetworkDeadline(1)
    try:
        with pytest.raises(ExecutionError, match="provider_destination_denied"):
            resolve_destination(admission(False), deadline)
        found = resolve_destination(admission(True), deadline)
        assert found == ("203.0.114.98", 20090, ("203.0.114.98",))
        _resolves(monkeypatch, "192.168.1.5")
        with pytest.raises(ExecutionError, match="provider_destination_denied"):
            resolve_destination(admission(True), deadline)  # the public host turned private
    finally:
        deadline.close()
