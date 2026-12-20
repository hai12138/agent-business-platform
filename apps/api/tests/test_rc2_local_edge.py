"""Pure ASGI/socket-double tests; no listener or retained engine is contacted."""

import asyncio
import socket
import time
from typing import Any, cast
from unittest.mock import Mock
from uuid import uuid4

import psycopg
import pytest
from starlette.types import Message, Scope

from agent_platform_api.knowledge_engine import rc2_local_edge as edge
from agent_platform_api.knowledge_engine.rc2_provisioning import ProvisioningPlan

ORIGIN = "https://localhost:19448"


@pytest.fixture(autouse=True)
def no_io(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*args: Any, **kwargs: Any) -> None:
        pytest.fail("pure edge test attempted actual database/socket I/O")

    monkeypatch.setattr(psycopg, "connect", forbidden)
    original_socket = socket.socket

    def network_socket_guard(*args: Any, **kwargs: Any) -> socket.socket:
        # asyncio's local self-pipe uses AF_UNIX; all network sockets remain forbidden.
        if args and args[0] == socket.AF_UNIX:
            return original_socket(*args, **kwargs)
        pytest.fail("pure test attempted a network socket")

    monkeypatch.setattr(socket, "socket", network_socket_guard)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)


def plan() -> ProvisioningPlan:
    return ProvisioningPlan(
        uuid4(), "tenant", "OpenAI-API-Compatible", "wire-model", "https://localhost:19447/v1", 512
    )


def scope(
    method: str = "POST",
    path: str = "/api/v1/retrieval",
    body: bytes = b"{}",
    content_type: str = "application/json",
) -> Scope:
    path, _, query = path.partition("?")
    return cast(
        Scope,
        {
            "type": "http",
            "scheme": "https",
            "method": method,
            "path": path,
            "raw_path": path.encode(),
            "query_string": query.encode(),
            "headers": [
                (b"host", b"localhost:19448"),
                (b"authorization", b"Bearer synthetic-engine-token"),
                (b"content-type", content_type.encode()),
                (b"content-length", str(len(body)).encode()),
            ],
        },
    )


def call(app: edge.Rc2LocalEdge, request_scope: Scope, body: bytes = b"{}") -> list[Message]:
    async def run() -> list[Message]:
        messages: list[Message] = []

        async def receive() -> Message:
            return {"type": "http.request", "body": body, "more_body": False}

        async def send(message: Message) -> None:
            messages.append(message)

        await app(request_scope, receive, send)
        return messages

    return asyncio.run(run())


@pytest.mark.parametrize(
    "origin",
    [
        "http://localhost:19448",
        "https://127.0.0.1:19448",
        "https://0.0.0.0:19448",
        "https://example.test:19448",
        "https://localhost:443",
        "https://localhost:19448/",
        "https://localhost:19448?q=x",
        "https://user@localhost:19448",
    ],
)
def test_only_exact_localhost_tls_origin_is_accepted(origin: str) -> None:
    with pytest.raises(ValueError, match="rc2_edge_configuration"):
        edge.Rc2LocalEdge(origin, allow_data=True)


def test_no_routes_enabled_requires_an_explicit_configuration() -> None:
    with pytest.raises(ValueError, match="rc2_edge_configuration"):
        edge.Rc2LocalEdge(ORIGIN, allow_data=False)


@pytest.mark.parametrize(
    "method,path,content_type,body",
    [
        ("POST", "/api/v1/retrieval", "application/json", b'{"question":" unchanged  "}'),
        ("POST", "/api/v1/datasets", "application/json", b"{}"),
        ("POST", "/api/v1/datasets/dataset/chunks", "application/json", b"{}"),
        (
            "POST",
            "/api/v1/datasets/dataset/documents",
            "multipart/form-data; boundary=rc2-" + "a" * 64,
            b"synthetic unchanged multipart\x00",
        ),
        (
            "GET",
            "/api/v1/datasets/dataset/documents/document/chunks?page=1&page_size=20",
            "application/json",
            b"",
        ),
        ("DELETE", "/api/v1/datasets/dataset/documents", "application/json", b'{"ids":["doc1"]}'),
    ],
)
def test_finite_data_routes_preserve_exact_wire_once(
    monkeypatch: pytest.MonkeyPatch, method: str, path: str, content_type: str, body: bytes
) -> None:
    forward = Mock(return_value=b'{"code":0,"data":[]}')
    monkeypatch.setattr(edge, "_forward", forward)
    messages = call(
        edge.Rc2LocalEdge(ORIGIN, allow_data=True), scope(method, path, body, content_type), body
    )
    assert messages[0]["status"] == 200
    request = forward.call_args.args[0]
    assert (
        request.method,
        request.path,
        request.content_type,
        request.body,
        request.authorization,
    ) == (method, path, content_type, body, "Bearer synthetic-engine-token")
    assert forward.call_count == 1
    assert messages[1]["body"] == b'{"code":0,"data":[]}'
    assert b"synthetic-engine-token" not in repr(request).encode()
    assert body not in repr(request).encode() or not body


def test_setup_requires_one_explicit_plan_and_cannot_read_a_foreign_instance(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    selected = plan()
    forward = Mock(return_value=b'{"code":0,"data":[]}')
    monkeypatch.setattr(edge, "_forward", forward)
    app = edge.Rc2LocalEdge(ORIGIN, allow_data=False, provisioning=selected)
    base = f"/api/v1/providers/{selected.provider_id}/instances"
    for method, path, body in [
        ("GET", base, b""),
        ("POST", base, b"{}"),
        ("GET", base + "/" + selected.instance_name, b""),
        ("GET", base + "/" + selected.instance_name + "/models", b""),
        ("GET", "/api/v1/models?type=embedding", b""),
    ]:
        assert call(app, scope(method, path, body), body)[0]["status"] == 200
    assert forward.call_count == 5
    for path in [
        base + "/workload-foreign",
        "/api/v1/models",
        "/api/v1/models?type=chat",
        "/api/v1/retrieval",
    ]:
        assert call(app, scope("GET", path, b""), b"")[0]["status"] == 403
    assert forward.call_count == 5


@pytest.mark.parametrize(
    "change",
    [
        "http",
        "foreign-host",
        "duplicate-host",
        "duplicate-auth",
        "duplicate-length",
        "transfer-encoding",
        "compressed",
        "length-short",
        "length-long",
        "no-length",
        "extra-path",
        "raw-mismatch",
        "encoded-path",
        "connect",
        "foreign-setup",
        "oversize",
        "header-control",
        "no-token",
    ],
)
def test_denied_input_never_reaches_upstream(monkeypatch: pytest.MonkeyPatch, change: str) -> None:
    forward = Mock(side_effect=AssertionError("denied request dispatched"))
    monkeypatch.setattr(edge, "_forward", forward)
    body = b"{}"
    s = scope()
    headers = dict(s["headers"])
    if change == "http":
        s["scheme"] = "http"
    elif change == "foreign-host":
        headers[b"host"] = b"localhost:19444"
    elif change == "duplicate-host":
        s["headers"].append((b"host", b"localhost:19448"))
    elif change == "duplicate-auth":
        s["headers"].append((b"Authorization", b"Bearer foreign"))
    elif change == "duplicate-length":
        s["headers"].append((b"content-length", b"2"))
    elif change == "transfer-encoding":
        headers[b"transfer-encoding"] = b"chunked"
    elif change == "compressed":
        headers[b"content-encoding"] = b"gzip"
    elif change == "length-short":
        headers[b"content-length"] = b"1"
    elif change == "length-long":
        headers[b"content-length"] = b"3"
    elif change == "no-length":
        del headers[b"content-length"]
    elif change == "extra-path":
        s = scope(path="/api/v1/providers")
    elif change == "raw-mismatch":
        s["raw_path"] = b"/api/v1/datasets"
    elif change == "encoded-path":
        s = scope(path="/api/v1/%72etrieval")
    elif change == "connect":
        s["method"] = "CONNECT"
    elif change == "foreign-setup":
        s = scope(path="/api/v1/providers/other/instances")
    elif change == "oversize":
        body = b"x" * 65537
        headers[b"content-length"] = str(len(body)).encode()
    elif change == "header-control":
        headers[b"authorization"] = b"Bearer secret\r\ninjected"
    elif change == "no-token":
        headers[b"authorization"] = b"Bearer "
    if change in {
        "foreign-host",
        "transfer-encoding",
        "compressed",
        "length-short",
        "length-long",
        "no-length",
        "oversize",
        "header-control",
        "no-token",
    }:
        s["headers"] = list(headers.items())
    assert call(edge.Rc2LocalEdge(ORIGIN, allow_data=True), s, body)[0]["status"] == 403
    forward.assert_not_called()


def test_slow_body_times_out_without_dispatch(monkeypatch: pytest.MonkeyPatch) -> None:
    forward = Mock(side_effect=AssertionError("slow body dispatched"))
    monkeypatch.setattr(edge, "_forward", forward)
    timeout = asyncio.timeout
    monkeypatch.setattr(asyncio, "timeout", lambda _: timeout(0.01))

    async def run() -> list[Message]:
        messages: list[Message] = []

        async def receive() -> Message:
            await asyncio.sleep(1)
            return {"type": "http.request", "body": b"{}"}

        async def send(message: Message) -> None:
            messages.append(message)

        await edge.Rc2LocalEdge(ORIGIN, allow_data=True)(scope(), receive, send)
        return messages

    result = asyncio.run(run())
    assert result[0]["status"] == 503
    forward.assert_not_called()


def test_unknown_forward_failure_is_sanitized_without_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    forward = Mock(side_effect=RuntimeError("synthetic-secret-and-body"))
    monkeypatch.setattr(edge, "_forward", forward)
    result = call(edge.Rc2LocalEdge(ORIGIN, allow_data=True), scope())
    assert result[0]["status"] == 503 and b"secret" not in result[1]["body"]
    assert forward.call_count == 1


@pytest.fixture
def transport(monkeypatch: pytest.MonkeyPatch) -> Any:
    clock = Mock()
    clock.remaining.return_value = 10.0
    clock.resolve.side_effect = lambda op: op()
    monkeypatch.setattr(edge, "NetworkDeadline", Mock(return_value=clock))
    monkeypatch.setattr(
        socket, "getaddrinfo", Mock(return_value=[(2, 1, 6, "", ("127.0.0.1", 19380))])
    )
    response = Mock(status=200)
    response.getheader.side_effect = lambda key, default=None: {
        "Content-Encoding": "identity",
        "Content-Type": "application/json",
    }.get(key, default)
    response.read.return_value = b'{"code":0}'
    connection = Mock()
    connection.getresponse.return_value = response
    factory = Mock(return_value=connection)
    monkeypatch.setattr(edge, "_FixedConnection", factory)
    return type(
        "Transport",
        (),
        {"clock": clock, "response": response, "connection": connection, "factory": factory},
    )()


def test_concrete_transport_uses_fixed_peer_exact_body_and_closes(transport: Any) -> None:
    request = edge._Request(
        "POST", "/api/v1/retrieval", "application/json", b'{"x": 1}', "Bearer synthetic"
    )
    assert edge._forward(request, time.monotonic() + 20) == b'{"code":0}'
    transport.factory.assert_called_once_with("127.0.0.1", transport.clock)
    transport.connection.request.assert_called_once_with(
        request.method,
        request.path,
        request.body,
        {
            "Authorization": request.authorization,
            "Accept": "application/json",
            "Content-Type": request.content_type,
        },
    )
    transport.connection.close.assert_called_once()
    transport.clock.close.assert_called_once()


@pytest.mark.parametrize(
    "problem",
    [
        "redirect",
        "oversize",
        "compressed",
        "wrong-type",
        "read-timeout",
        "dns-empty",
        "dns-nonloopback",
    ],
)
def test_concrete_transport_rejects_bad_response_or_resolution_without_retry(
    transport: Any, monkeypatch: pytest.MonkeyPatch, problem: str
) -> None:
    if problem == "redirect":
        transport.response.status = 302
    elif problem == "oversize":
        transport.response.read.return_value = b"x" * 1048577
    elif problem == "compressed":
        transport.response.getheader.side_effect = lambda *args: "gzip"
    elif problem == "wrong-type":
        transport.response.getheader.side_effect = lambda key, default=None: (
            "identity" if key == "Content-Encoding" else "text/html"
        )
    elif problem == "read-timeout":
        transport.response.read.side_effect = TimeoutError("synthetic-private-body")
    elif problem.startswith("dns-"):
        monkeypatch.setattr(
            socket,
            "getaddrinfo",
            lambda *args, **kwargs: (
                [] if problem == "dns-empty" else [(2, 1, 6, "", ("192.0.2.1", 19380))]
            ),
        )
    with pytest.raises(edge.EdgeError, match="rc2_edge_unverified"):
        edge._forward(
            edge._Request(
                "POST", "/api/v1/retrieval", "application/json", b"{}", "Bearer synthetic"
            ),
            time.monotonic() + 20,
        )
    assert transport.connection.request.call_count <= 1
    transport.clock.close.assert_called_once()
    if problem.startswith("dns-"):
        transport.factory.assert_not_called()
    else:
        transport.connection.close.assert_called_once()


@pytest.mark.parametrize(
    "path,body",
    [
        ("/api/v1/datasets/dataset/documents", b'{"ids":["a","b"]}'),
        ("/api/v1/datasets/dataset/documents", b'{"ids":[]}'),
        ("/api/v1/datasets/dataset/documents", b"{}"),
        ("/api/v1/datasets/dataset/documents", b""),
        ("/api/v1/datasets", b'{"ids":["dataset"]}'),
        ("/api/v1/datasets/dataset/documents/doc/chunks", b'{"ids":["c"]}'),
    ],
)
def test_only_one_document_delete_reaches_upstream(
    monkeypatch: pytest.MonkeyPatch, path: str, body: bytes
) -> None:
    forward = Mock(side_effect=AssertionError("denied request dispatched"))
    monkeypatch.setattr(edge, "_forward", forward)
    s = scope("DELETE", path, body)
    assert call(edge.Rc2LocalEdge(ORIGIN, allow_data=True), s, body)[0]["status"] == 403
    forward.assert_not_called()
