"""Real stdlib response parsing over synthetic in-memory HTTP, without sockets."""

import http.client
import io
import json
from types import SimpleNamespace
from typing import Any

import pytest
from test_account_label_connection import Deadline

from agent_platform_api.account_labels import transport
from agent_platform_api.account_labels.transport import AccountLabelTransport


@pytest.fixture
def wire(monkeypatch: pytest.MonkeyPatch) -> Any:
    state = SimpleNamespace(raw=b"", calls=[], connections=[], responses=[], slow=False)

    class Connection:
        def __init__(self, host: str, port: int, deadline: Any, **kwargs: object) -> None:
            self.closed, self.deadline = False, deadline
            state.connections.append((self, host, port, kwargs))

        def request(self, *args: object, **kwargs: object) -> None:
            state.calls.append((args, kwargs))

        def getresponse(self) -> http.client.HTTPResponse:
            deadline = self.deadline

            class Stream(io.BytesIO):
                def read1(self, size: int | None = -1) -> bytes:
                    result = super().read1(size)
                    deadline.expired = state.slow
                    return result

            sock: Any = SimpleNamespace(makefile=lambda _mode: Stream(state.raw))
            result = http.client.HTTPResponse(sock)
            state.responses.append(result)
            result.begin()
            return result

        def close(self) -> None:
            self.closed = True

    monkeypatch.setattr(transport, "AccountHTTPSConnection", Connection)
    state.client = AccountLabelTransport("trusted.invalid", 443)
    state.deadline = Deadline()
    return state


def message(body: bytes = b'{"value":1}', headers: bytes = b"", status: int = 200) -> bytes:
    return (f"HTTP/1.1 {status} Reply\r\n".encode() +
            b"Content-Type: application/json\r\n" + headers + b"\r\n" + body)


def exchange(wire: Any, **changes: Any) -> dict[str, object]:
    args = dict(method="GET", path="/admin/realms/test/users/one", body=None,
                headers={"Authorization": "Bearer synthetic"}, deadline=wire.deadline)
    return wire.client.exchange(**(args | changes))


def test_valid_unicode_and_extra_upstream_fields_are_not_rewritten(wire: Any) -> None:
    wire.raw = message(json.dumps({"username": "用戶Admin", "email": "synthetic"}).encode())
    assert exchange(wire) == {"username": "用戶Admin", "email": "synthetic"}
    assert len(wire.connections) == 1 and wire.connections[0][1:3] == ("trusted.invalid", 443)
    assert wire.calls[0][0] == ("GET", "/admin/realms/test/users/one")
    assert wire.connections[0][0].closed and wire.responses[0].isclosed()


@pytest.mark.parametrize("headers,body,status", [
    (b"Location: https://other.invalid/\r\n", b"{}", 302),
    (b"Content-Encoding: gzip\r\n", b"{}", 200),
    (b"Content-Length: 12\r\n", b"{}", 200),
    (b"Content-Length: -1\r\n", b"{}", 200),
    (b"Content-Length: 2\r\nContent-Length: 2\r\n", b"{}", 200),
    (b"Transfer-Encoding: chunked\r\nContent-Length: 2\r\n", b"{}", 200),
    (b"Transfer-Encoding: gzip\r\n", b"{}", 200),
    (b"", b'{"x":{"a":1,"a":2}}', 200),
    (b"", b'{"x":NaN}', 200),
    (b"", b'{"x":1e999}', 200),
    (b"", b'[]', 200),
    (b"", b'\xff', 200),
])
def test_invalid_responses_are_bounded_and_closed(
    wire: Any, headers: bytes, body: bytes, status: int
) -> None:
    wire.raw = message(body, headers, status)
    with pytest.raises(ValueError, match="^account_reader_response$"):
        exchange(wire)
    assert len(wire.calls) == 1 and wire.connections[0][0].closed
    assert wire.responses[0].isclosed()


@pytest.mark.parametrize("size,valid", [(65536, True), (65537, False)])
def test_body_byte_limit_includes_full_document(wire: Any, size: int, valid: bool) -> None:
    wire.raw = message(b'{"x":"' + b"x" * (size - 8) + b'"}')
    if valid:
        assert len(str(exchange(wire)["x"])) == size - 8
    else:
        with pytest.raises(ValueError):
            exchange(wire)
    assert wire.connections[0][0].closed and wire.responses[0].isclosed()


@pytest.mark.parametrize("body,valid", [
    (b"2\r\n{}\r\n0\r\n\r\n", True),
    (b"2\r\n{}XX0\r\n\r\n", False),
    (b"2\r\n{}\r\n0\r\n", False),
    (b"+2\r\n{}\r\n0\r\n\r\n", False),
    (b"2;extension=x\r\n{}\r\n0\r\n\r\n", False),
    (b"2\r\n{}\r\n0\r\nX-Trailer: value\r\n\r\n", False),
    (b"10001\r\n", False),
    (b"2\r\n{}\r\n" + b"1\r\n \r\n" * 13108 + b"0\r\n\r\n", False),
])
def test_chunk_framing_is_complete_and_unsupported_metadata_rejected(
    wire: Any, body: bytes, valid: bool
) -> None:
    wire.raw = message(body, b"Transfer-Encoding: chunked\r\n")
    if valid:
        assert exchange(wire) == {}
    else:
        with pytest.raises(ValueError):
            exchange(wire)
    assert wire.responses[0].isclosed() and wire.connections[0][0].closed


@pytest.mark.parametrize("changes", [
    {"path": "https://other.invalid/a"}, {"path": "//other.invalid/a"},
    {"path": "/a?query=x"}, {"path": "/a/../b"}, {"path": "/a/%2e%2e/b"},
    {"headers": {"Host": "other.invalid"}}, {"headers": {"Authorization": "x\r\ny"}},
    {"method": "PUT"},
])
def test_untrusted_request_shape_opens_no_connection(wire: Any, changes: Any) -> None:
    with pytest.raises(ValueError):
        exchange(wire, **changes)
    assert wire.connections == [] and wire.calls == []


def test_expired_slow_body_and_late_json_never_return_success(wire: Any, monkeypatch: Any) -> None:
    wire.deadline.expired = True
    with pytest.raises(ValueError):
        exchange(wire)
    assert wire.connections == []
    wire.deadline.expired, wire.slow = False, True
    wire.raw = message()
    with pytest.raises(ValueError):
        exchange(wire)
    assert wire.responses[-1].isclosed()
    wire.deadline.expired, wire.slow = False, False
    original = json.loads

    def late(*args: Any, **kwargs: Any) -> Any:
        value = original(*args, **kwargs)
        wire.deadline.expired = True
        return value

    monkeypatch.setattr(json, "loads", late)
    with pytest.raises(ValueError):
        exchange(wire)
    assert all(item[0].closed for item in wire.connections)
