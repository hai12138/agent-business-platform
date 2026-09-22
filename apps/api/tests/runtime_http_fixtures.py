"""S3 ASGI client with query-string support; existing S1 regression helpers remain unchanged."""

from collections.abc import Mapping
from urllib.parse import urlsplit

from starlette.types import ASGIApp, Receive, Scope, Send
from test_access_http import access_request


def runtime_request(
    app: ASGIApp,
    method: str,
    path: str,
    payload: Mapping[str, object] | None = None,
    headers: list[tuple[bytes, bytes]] | None = None,
) -> tuple[int, object | None]:
    target = urlsplit(path)

    async def application(scope: Scope, receive: Receive, send: Send) -> None:
        await app({**scope, "query_string": target.query.encode("ascii")}, receive, send)

    return access_request(application, method, target.path, payload, headers)
