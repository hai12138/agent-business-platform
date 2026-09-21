from __future__ import annotations

import asyncio
import json
from collections.abc import Mapping
from typing import cast

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from agent_platform_api.identity.in_memory import InMemoryIdentityRepository
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.main import create_app


def request(
    app: ASGIApp,
    method: str,
    path: str,
    payload: Mapping[str, object] | None = None,
) -> tuple[int, object | None]:
    return asyncio.run(_request(app, method, path, payload))


async def _request(
    app: ASGIApp,
    method: str,
    path: str,
    payload: Mapping[str, object] | None,
) -> tuple[int, object | None]:
    body = b"" if payload is None else json.dumps(payload).encode("utf-8")
    incoming = [{"type": "http.request", "body": body, "more_body": False}]
    outgoing: list[Message] = []

    async def receive() -> Message:
        if incoming:
            return cast(Message, incoming.pop(0))
        return {"type": "http.disconnect"}

    async def send(message: Message) -> None:
        outgoing.append(message)

    headers = [(b"host", b"test")]
    if payload is not None:
        headers.append((b"content-type", b"application/json"))
    scope: Scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "root_path": "",
        "headers": headers,
        "client": ("127.0.0.1", 12345),
        "server": ("test", 80),
    }
    await app(scope, cast(Receive, receive), cast(Send, send))
    start = next(message for message in outgoing if message["type"] == "http.response.start")
    response_body = b"".join(
        cast(bytes, message.get("body", b""))
        for message in outgoing
        if message["type"] == "http.response.body"
    )
    decoded = None if not response_body else json.loads(response_body)
    return cast(int, start["status"]), decoded


def test_identity_http_contract_resolves_and_fails_closed() -> None:
    app = create_app(IdentityService(InMemoryIdentityRepository()))

    status, provider = request(
        app,
        "POST",
        "/v1/identity-providers",
        {"name": "local-keycloak", "issuer": "https://issuer.example"},
    )
    assert status == 201
    assert cast(dict[str, object], provider)["issuer"] == "https://issuer.example"

    status, user = request(app, "POST", "/v1/platform-users")
    assert status == 201
    user_body = cast(dict[str, object], user)
    assert user_body["principal_kind"] == "human"
    user_id = cast(str, user_body["id"])

    status, binding = request(
        app,
        "POST",
        f"/v1/platform-users/{user_id}/identity-bindings",
        {"issuer": "https://issuer.example", "subject": "oidc-subject"},
    )
    assert status == 201
    binding_id = cast(str, cast(dict[str, object], binding)["id"])

    status, resolution = request(
        app,
        "POST",
        "/v1/identity-resolutions",
        {"iss": "https://issuer.example", "sub": "oidc-subject"},
    )
    assert status == 200
    assert resolution == {"platform_user_id": user_id, "principal_kind": "human"}

    status, _ = request(
        app,
        "POST",
        "/v1/identity-resolutions",
        {
            "iss": "https://issuer.example",
            "sub": "oidc-subject",
            "refresh_token": "must-not-be-accepted",
        },
    )
    assert status == 422

    status, machine = request(
        app,
        "POST",
        "/v1/service-identities",
        {"name": "document-worker"},
    )
    assert status == 201
    machine_body = cast(dict[str, object], machine)
    assert machine_body["principal_kind"] == "service"
    status, disabled_machine = request(
        app,
        "PATCH",
        f"/v1/service-identities/{cast(str, machine_body['id'])}",
        {"status": "disabled"},
    )
    assert status == 200
    assert cast(dict[str, object], disabled_machine)["status"] == "disabled"

    status, _ = request(
        app,
        "PATCH",
        f"/v1/platform-users/{user_id}",
        {"status": "disabled"},
    )
    assert status == 200
    status, error = request(
        app,
        "POST",
        "/v1/identity-resolutions",
        {"iss": "https://issuer.example", "sub": "oidc-subject"},
    )
    assert status == 403
    assert error == {"code": "principal_disabled", "detail": "principal is disabled"}

    status, _ = request(app, "DELETE", f"/v1/identity-bindings/{binding_id}")
    assert status == 204

    paths = app.openapi()["paths"]
    assert "/v1/identity-resolutions" in paths
    assert "/v1/service-identities" in paths
