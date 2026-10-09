"""Real adapter composition with simulated DNS/TLS sockets, synthetic content/keys and PG."""

import asyncio
import io
import json
import socket
import ssl
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from threading import get_ident
from typing import Any
from uuid import uuid4

import pytest
from test_access_postgres import DSN
from test_analyst_provider_postgres import Case
from test_connection_provider_postgres import ConnectionCase
from test_deepseek_protocol import response
from test_provider_dispatch_snapshot import write_real_selection, write_selection

from agent_platform_api.analyst.domain import ProviderAnalystTurn
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.main import create_app
from agent_platform_api.provider_execution.runtime import (
    ProviderRuntime,
    ProviderRuntimeConfiguration,
)
from agent_platform_api.provider_execution.snapshot import OperatorSnapshotReader
from agent_platform_api.provider_execution.transport import AdmittedHTTPStransport

pytest_plugins = ("test_connection_provider_postgres",)
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


class SimulatedTLS:
    """The actual HTTPConnection/Response and adapter run above this socket-only double."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.requests = 0
        self.handshakes = 0
        self.closed = 0
        self.threads: list[int] = []
        self.on_handshake: Callable[[], None] = lambda: None
        self.on_read: Callable[[], None] = lambda: None
        self.peer = "1.1.1.1"
        self.tls_error = False
        self.dns_addresses = [self.peer]
        body = response()
        body["choices"][0]["message"]["content"] = json.dumps(
            {"kind": "questions", "questions": ["Synthetic runtime?"]}
        )
        raw = json.dumps(body).encode()
        wire = self

        class Stream(io.BytesIO):
            def read1(self, size: int | None = -1) -> bytes:
                value = super().read1(size)
                wire.on_read()
                return value

        class Sock:
            def settimeout(self, timeout: float) -> None:
                assert timeout > 0

            def getpeername(self) -> tuple[str, int]:
                return wire.peer, 443

            def do_handshake(self) -> None:
                wire.handshakes += 1
                wire.on_handshake()
                if wire.tls_error:
                    raise ssl.SSLCertVerificationError("synthetic untrusted certificate")

            def sendall(self, data: bytes) -> None:
                if data.startswith(b"POST "):
                    wire.requests += 1

            def makefile(self, mode: str) -> Stream:
                assert mode == "rb"
                return Stream(
                    b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: "
                    + str(len(raw)).encode()
                    + b"\r\n\r\n"
                    + raw
                )

            def close(self) -> None:
                wire.closed += 1

        class Context:
            minimum_version: ssl.TLSVersion

            def wrap_socket(
                self, connection: Sock, *, server_hostname: str, do_handshake_on_connect: bool
            ) -> Sock:
                assert server_hostname == "api.deepseek.com" and not do_handshake_on_connect
                assert self.minimum_version == ssl.TLSVersion.TLSv1_2
                return connection

        def connect(address: tuple[str, int], timeout: float) -> Sock:
            assert address == ("1.1.1.1", 443) and timeout > 0
            self.threads.append(get_ident())
            return Sock()

        monkeypatch.setattr(
            socket,
            "getaddrinfo",
            lambda *a, **k: [
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 443))
                for address in self.dns_addresses
            ],
        )
        monkeypatch.setattr(socket, "create_connection", connect)
        monkeypatch.setattr(ssl, "create_default_context", Context)


def configuration(
    v: ConnectionCase, analyst: Case, path: Path, *, both: bool = True
) -> ProviderRuntimeConfiguration:
    admissions = (v.ledger.admission, analyst.admission) if both else (v.ledger.admission,)
    write_real_selection(
        path,
        {v.ledger.admission.registry_id: v.ledger.admission.id},
        {analyst.turn: analyst.admission.id} if both else {},
        {a.id: snapshot_hash(a.model_dump(mode="json")) for a in admissions},
    )
    v.ledger.source.source.secured.access.environment = "TEST"
    return ProviderRuntimeConfiguration(
        v.ledger.source.source.dsn,
        OperatorSnapshotReader(path, "synthetic_local", transport="real_provider"),
        AdmittedHTTPStransport(),
        poll_seconds=0.1,
        transport_mode="real_provider",
    )


@pytest.mark.parametrize("ledger", ["deepseek"], indirect=True)
def test_real_http_lifespan_shares_store_serially_and_preserves_receipt_kind(
    connection_case: ConnectionCase,
    provider_case: Case,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from test_access_http import _access_request

    v, analyst = connection_case, provider_case
    accepted = v.accept()
    config = configuration(v, analyst, tmp_path.resolve() / "dispatch.json")
    wire = SimulatedTLS(monkeypatch)
    monkeypatch.setenv("PLATFORM_DATABASE_URL", v.ledger.source.source.dsn)
    app = create_app(
        access_application=v.ledger.source.source.secured.access,
        model_credentials=v.service,
        provider_runtime=config,
    )
    runtime = app.state.provider_runtime
    session = v.service.store.session_id

    async def run() -> None:
        complete = asyncio.Event()
        loop = asyncio.get_running_loop()
        original = runtime.tick

        def tick() -> None:
            original()
            if wire.requests == 2:
                loop.call_soon_threadsafe(complete.set)

        monkeypatch.setattr(runtime, "tick", tick)
        async with app.router.lifespan_context(app):
            await asyncio.wait_for(complete.wait(), 10)
            status, _ = await _access_request(app, "GET", "/health", None, None)
            assert status == 200
            assert runtime.provider.credentials is app.state.model_credentials
        assert not runtime.active and runtime.stopping.is_set()

    asyncio.run(run())
    stored = v.service.repository.test(accepted.id)
    assert stored is not None and stored.result.status == "passed"
    assert stored.result.evidence_kind == "real_provider"
    assert stored.result.provider_completion_id == accepted.id
    turn = analyst.service.repository.turn(analyst.conversation, analyst.turn)
    assert isinstance(turn, ProviderAnalystTurn) and turn.status == "questions"
    assert turn.evidence_kind == "real_provider" and turn.provider_result is not None
    assert turn.provider_result.receipt.evidence_kind == "real_provider"
    for identity in (accepted.id, turn.job.id):
        receipt = v.ledger.repository.completion(identity)
        assert receipt is not None and receipt.evidence_kind == "real_provider"
    assert v.ledger.repository.usage(v.ledger.admission.id) == (1, 1)
    assert v.ledger.repository.usage(analyst.admission.id) == (1, 1)
    assert v.service.store.session_id == session
    assert wire.requests == wire.handshakes == 2 and len(set(wire.threads)) == 1
    assert wire.threads[0] != get_ident()
    type(runtime).tick(runtime)
    assert wire.requests == 2


@pytest.mark.parametrize("ledger", ["deepseek"], indirect=True)
@pytest.mark.parametrize("point", ["handshake", "read"])
@pytest.mark.parametrize("change", ["remove", "synthetic"])
def test_real_snapshot_loss_closes_before_secret_or_retains_unknown_after_send(
    connection_case: ConnectionCase,
    provider_case: Case,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    point: str,
    change: str,
) -> None:
    v = connection_case
    accepted = v.accept()
    path = tmp_path.resolve() / "dispatch.json"
    runtime = ProviderRuntime(
        configuration(v, provider_case, path, both=False),
        v.service,
        provider_case.app,
        v.ledger.source.source.secured.access,
    )
    wire = SimulatedTLS(monkeypatch)
    original = v.service.store.resolve
    resolved = []

    def resolve(binding: Any) -> Any:
        assert v.ledger.repository.usage(v.ledger.admission.id) == (1, 5)
        resolved.append(binding.generation)
        return original(binding)

    def invalidate() -> None:
        if change == "remove":
            path.unlink(missing_ok=True)
        else:
            write_selection(path, {v.ledger.admission.registry_id: v.ledger.admission.id}, {})

    monkeypatch.setattr(v.service.store, "resolve", resolve)
    if point == "handshake":
        wire.on_handshake = invalidate
    else:
        wire.on_read = invalidate
    runtime.active = True
    runtime.tick()
    stored = v.service.repository.test(accepted.id)
    receipt = v.ledger.repository.completion(accepted.id)
    assert stored is not None and stored.result.status in {"blocked", "unknown"}
    assert stored.result.evidence_kind is None and stored.result.provider_completion_id is None
    assert receipt is not None and receipt.status == (
        "blocked" if point == "handshake" else "unknown"
    )
    assert receipt.evidence_kind is None and v.ledger.repository.usage(v.ledger.admission.id) == (
        1,
        5,
    )
    assert len(resolved) == wire.requests == (0 if point == "handshake" else 1)
    runtime.tick()
    assert not runtime.provider.admitted_ids
    assert wire.requests == (0 if point == "handshake" else 1)
    runtime.active = False


@pytest.mark.parametrize("ledger", ["deepseek"], indirect=True)
@pytest.mark.parametrize("fault", ["hash", "revoked", "dns", "peer", "tls"])
def test_real_runtime_reuses_admission_dns_peer_and_tls_denials(
    connection_case: ConnectionCase,
    provider_case: Case,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    from datetime import UTC, datetime

    v = connection_case
    accepted = v.accept()
    path = tmp_path.resolve() / "dispatch.json"
    config = configuration(v, provider_case, path, both=False)
    wire = SimulatedTLS(monkeypatch)
    if fault == "hash":
        write_real_selection(
            path,
            {v.ledger.admission.registry_id: v.ledger.admission.id},
            {},
            {v.ledger.admission.id: "0" * 64},
        )
    elif fault == "revoked":
        v.ledger.repository.revoke(v.ledger.admission, uuid4(), datetime.now(UTC))
    elif fault == "dns":
        wire.dns_addresses = ["127.0.0.1"]
    elif fault == "peer":
        wire.peer = "8.8.8.8"
    else:
        wire.tls_error = True
    monkeypatch.setattr(
        v.service.store, "resolve", lambda *a: pytest.fail("denied secret resolution")
    )
    runtime = ProviderRuntime(
        config, v.service, provider_case.app, v.ledger.source.source.secured.access
    )
    runtime.active = True
    runtime.tick()
    assert wire.requests == 0
    stored = v.service.repository.test(accepted.id)
    assert stored is not None and stored.result.evidence_kind is None
    if fault in {"hash", "revoked"}:
        assert stored.result.status == "accepted"
        assert v.ledger.repository.usage(v.ledger.admission.id) == (0, 0)
    else:
        assert v.ledger.repository.usage(v.ledger.admission.id) == (1, 5)
    runtime.active = False


@pytest.mark.parametrize("ledger", ["deepseek"], indirect=True)
@pytest.mark.parametrize("fault", ["no-mode", "impostor", "reader", "missing", "keylog"])
def test_real_composition_rejects_before_private_binding_or_network(
    connection_case: ConnectionCase,
    provider_case: Case,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    v = connection_case
    path = tmp_path.resolve() / "dispatch.json"
    config = configuration(v, provider_case, path)
    wire = SimulatedTLS(monkeypatch)
    if fault == "no-mode":
        config = replace(config, transport_mode="synthetic_transport")
    elif fault == "impostor":
        v.transport.evidence_kind = "real_provider"
        config = replace(config, transport=v.transport)
    elif fault == "reader":
        config = replace(config, snapshot=OperatorSnapshotReader(path, "synthetic_local"))
    elif fault == "missing":
        path.unlink()
    else:
        monkeypatch.setenv("SSLKEYLOGFILE", "")
    monkeypatch.setattr(
        v.service.store, "resolve", lambda *a: pytest.fail("invalid config secret read")
    )
    with pytest.raises(ValueError, match="provider_(runtime_configuration|real_snapshot_required)"):
        ProviderRuntime(config, v.service, provider_case.app, v.ledger.source.source.secured.access)
    assert wire.requests == wire.handshakes == 0 and v.transport.sent == 0


@pytest.mark.parametrize("ledger", ["deepseek"], indirect=True)
def test_analyst_real_response_snapshot_loss_never_becomes_model_failure(
    connection_case: ConnectionCase,
    provider_case: Case,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    v, analyst = connection_case, provider_case
    path = tmp_path.resolve() / "dispatch.json"
    runtime = ProviderRuntime(
        configuration(v, analyst, path),
        v.service,
        analyst.app,
        v.ledger.source.source.secured.access,
    )
    wire = SimulatedTLS(monkeypatch)
    wire.on_read = lambda: path.unlink(missing_ok=True)
    runtime.active = True
    runtime.tick()  # no accepted connection test; only the explicitly selected Analyst Turn
    turn = analyst.service.repository.turn(analyst.conversation, analyst.turn)
    assert isinstance(turn, ProviderAnalystTurn) and turn.status == "generating"
    assert turn.provider_result is None and turn.evidence_kind is None and turn.proposal_id is None
    receipt = v.ledger.repository.completion(turn.job.id)
    assert receipt is not None and receipt.status == "unknown" and receipt.evidence_kind is None
    assert v.ledger.repository.usage(analyst.admission.id) == (1, 5)
    assert len(analyst.service.repository.messages(analyst.conversation)) == 1
    runtime.tick()
    assert wire.requests == 1
    runtime.active = False


def test_real_runtime_never_falls_back_to_unqualified_generic_protocol(
    connection_case: ConnectionCase,
    provider_case: Case,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    v = connection_case
    accepted = v.accept()
    runtime = ProviderRuntime(
        configuration(v, provider_case, tmp_path.resolve() / "dispatch.json"),
        v.service,
        provider_case.app,
        v.ledger.source.source.secured.access,
    )
    wire = SimulatedTLS(monkeypatch)
    monkeypatch.setattr(
        v.service.store, "resolve", lambda *a: pytest.fail("unqualified secret read")
    )
    runtime.active = True
    runtime.tick()
    assert wire.requests == wire.handshakes == 0 and not runtime.provider.admitted_ids
    stored = v.service.repository.test(accepted.id)
    assert stored is not None and stored.result.status == "accepted"
    assert v.ledger.repository.usage(v.ledger.admission.id) == (0, 0)
    runtime.active = False
