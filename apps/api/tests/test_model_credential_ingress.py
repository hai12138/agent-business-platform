"""Actual authentication/transaction middleware; synthetic inner handler, no secret service."""

import asyncio
import json
from typing import cast
from uuid import uuid4

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Message, Scope
from test_access_http import SecuredHttp
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database

from agent_platform_api.authorization.http import AccessMiddleware, _credential_route

_ROOT = "/v1/model-registry/" + str(uuid4())


def request(
    app: ASGIApp,
    *,
    path: str = _ROOT + "/credential",
    method: str = "POST",
    token: str | None = "reader-token",
    chunks: tuple[bytes, ...] = (b"{}",),
    root_path: str = "",
    scheme: str = "https",
    query: bytes = b"",
    extra_headers: tuple[tuple[bytes, bytes], ...] = (),
) -> tuple[int, dict[str, object], dict[bytes, bytes], int]:
    messages: list[Message] = []
    reads = 0

    async def receive() -> Message:
        nonlocal reads
        piece = chunks[reads]
        reads += 1
        return {"type": "http.request", "body": piece, "more_body": reads < len(chunks)}

    async def send(message: Message) -> None:
        messages.append(message)

    scope: Scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "scheme": scheme,
        "method": method,
        "path": root_path + path,
        "raw_path": (root_path + path).encode(),
        "root_path": root_path,
        "query_string": query,
        "headers": [(b"content-type", b"application/json")]
        + ([(b"authorization", ("Bearer " + token).encode())] if token else [])
        + list(extra_headers),
        "client": ("127.0.0.1", 12345),
        "server": ("test", 443),
    }

    async def run() -> None:
        await app(scope, receive, send)

    asyncio.run(run())
    start = next(m for m in messages if m["type"] == "http.response.start")
    body = b"".join(m.get("body", b"") for m in messages if m["type"] == "http.response.body")
    return cast(int, start["status"]), json.loads(body), dict(start["headers"]), reads


def assert_private(headers: dict[bytes, bytes]) -> None:
    assert headers[b"cache-control"] == b"no-store"
    assert headers[b"pragma"] == b"no-cache"


@pytest.mark.parametrize(
    "method,suffix",
    [
        ("GET", "/credential"),
        ("POST", "/credential"),
        ("POST", "/credential/revoke"),
        ("POST", "/connection-tests"),
        ("GET", "/connection-tests/" + str(uuid4())),
    ],
)
def test_only_five_closed_routes_are_service_admitted(method: str, suffix: str) -> None:
    assert _credential_route(method, _ROOT + suffix)
    assert not _credential_route("DELETE", _ROOT + suffix)
    assert not _credential_route(method, _ROOT + suffix + "/extra")
    assert not _credential_route(method, _ROOT + suffix + "/")


def test_unconfigured_boundary_is_private_without_reading_body() -> None:
    status, body, headers, reads = request(AccessMiddleware(FastAPI(), None))
    assert (status, body, reads) == (503, {"code": "access_unavailable"}, 0)
    assert_private(headers)


@pytest.mark.integration
@pytest.mark.skipif(DSN is None, reason="isolated DB required")
@pytest.mark.parametrize(
    "mode",
    [
        "success",
        "missing_auth",
        "invalid_auth",
        "oversized",
        "chunked",
        "unknown",
        "inner_error",
        "exception",
        "mounted",
    ],
)
def test_outer_auth_body_limit_and_rewritten_errors_are_private(
    secured: SecuredHttp, mode: str
) -> None:
    calls = []
    app = FastAPI()

    @app.post("/v1/model-registry/{identity}/credential")
    async def endpoint(request: Request) -> JSONResponse:
        calls.append(await request.body())
        if mode == "exception":
            raise RuntimeError("synthetic-sensitive-handler-text")
        if mode == "inner_error":
            return JSONResponse({"detail": "synthetic-sensitive-handler-text"}, status_code=500)
        return JSONResponse({"accepted": True}, headers={"Cache-Control": "public"})

    path = _ROOT + ("/credential/unknown" if mode == "unknown" else "/credential")
    chunks = (
        (b"x" * 16385,)
        if mode == "oversized"
        else (b"x" * 8192, b"x" * 8193)
        if mode == "chunked"
        else (b"{}",)
    )
    token = (
        None
        if mode == "missing_auth"
        else "invalid-token"
        if mode == "invalid_auth"
        else "reader-token"
    )
    status, body, headers, _ = request(
        AccessMiddleware(app, secured.access),
        path=path,
        token=token,
        chunks=chunks,
        root_path="/mounted" if mode == "mounted" else "",
    )
    expected = {
        "success": 200,
        "mounted": 200,
        "missing_auth": 401,
        "invalid_auth": 401,
        "oversized": 413,
        "chunked": 413,
        "unknown": 403,
        "inner_error": 503,
        "exception": 503,
    }[mode]
    assert status == expected
    assert_private(headers)
    if expected >= 400:
        assert set(body) == {"code"}
        assert "synthetic-sensitive" not in json.dumps(body)
    if mode in ("missing_auth", "invalid_auth", "oversized", "chunked", "unknown"):
        assert calls == []


@pytest.mark.integration
@pytest.mark.skipif(DSN is None, reason="isolated DB required")
@pytest.mark.parametrize("rollback", [False, True])
def test_outer_transaction_exit_failure_never_releases_inner_response(
    secured: SecuredHttp, rollback: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    from collections.abc import Iterator
    from contextlib import contextmanager

    original = secured.access.repository.transaction
    app = FastAPI()

    @app.post("/v1/model-registry/{identity}/credential")
    async def endpoint() -> JSONResponse:
        return JSONResponse({"synthetic": "private-result"}, status_code=422 if rollback else 201)

    @contextmanager
    def failing_exit() -> Iterator[None]:
        with original():
            try:
                yield
            finally:
                raise RuntimeError("synthetic sensitive commit failure")

    monkeypatch.setattr(secured.access.repository, "transaction", failing_exit)
    status, body, headers, _ = request(AccessMiddleware(app, secured.access))
    assert (status, body) == (503, {"code": "access_unavailable"})
    assert_private(headers)


@pytest.mark.integration
@pytest.mark.skipif(DSN is None, reason="isolated DB required")
def test_exact_16k_outer_limit_is_accepted_in_chunks(secured: SecuredHttp) -> None:
    app = FastAPI()

    @app.post("/v1/model-registry/{identity}/credential")
    async def endpoint(request: Request) -> JSONResponse:
        return JSONResponse({"bytes": len(await request.body())})

    status, body, headers, reads = request(
        AccessMiddleware(app, secured.access), chunks=(b"a" * 8192, b"a" * 8192)
    )
    assert (status, body, reads) == (200, {"bytes": 16384}, 2)
    assert_private(headers)
