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


@pytest.mark.parametrize("addresses", [[], ["127.0.0.1"], ["1.1.1.1", "8.8.8.8"], ["169.254.1.1"]])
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
                config, resolve,
                connection_factory=lambda *args: cast(http.client.HTTPSConnection, DelayedTLS())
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
                config, wire.credential,
                connection_factory=lambda *args: cast(http.client.HTTPSConnection, InspectTLS())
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
        self, mode: str = "r", buffering: int | None = None, *,
        encoding: str | None = None, errors: str | None = None, newline: str | None = None,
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
            config, wire.credential,
            connection_factory=lambda *a: cast(http.client.HTTPSConnection, DelayedTLS())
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
