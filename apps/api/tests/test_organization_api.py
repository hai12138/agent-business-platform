from __future__ import annotations

import asyncio
import json
from collections.abc import Mapping
from typing import cast
from uuid import uuid4

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from agent_platform_api.main import create_app
from agent_platform_api.organization.in_memory import InMemoryOrganizationRepository
from agent_platform_api.organization.service import OrganizationService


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


def test_organization_http_contract_enforces_hierarchy_and_membership_rules() -> None:
    app = create_app(organization_service=OrganizationService(InMemoryOrganizationRepository()))
    status, company = request(
        app,
        "POST",
        "/v1/organizations",
        {"name": "Example Company", "code": "EXAMPLE"},
    )
    assert status == 201
    company_id = cast(str, cast(dict[str, object], company)["id"])

    status, root = request(
        app,
        "POST",
        f"/v1/organizations/{company_id}/units",
        {"name": "Company", "code": "ROOT", "sort_order": 0, "parent_id": None},
    )
    assert status == 201
    root_id = cast(str, cast(dict[str, object], root)["id"])
    status, child = request(
        app,
        "POST",
        f"/v1/organizations/{company_id}/units",
        {"name": "Engineering", "code": "ENG", "sort_order": 10, "parent_id": root_id},
    )
    assert status == 201
    child_id = cast(str, cast(dict[str, object], child)["id"])

    status, path = request(app, "GET", f"/v1/organization-units/{child_id}/path")
    assert status == 200
    assert [unit["code"] for unit in cast(list[dict[str, object]], path)] == ["ROOT", "ENG"]

    status, _ = request(
        app,
        "PATCH",
        f"/v1/organization-units/{root_id}/parent",
        {"parent_id": child_id},
    )
    assert status == 409

    platform_user_id = str(uuid4())
    status, _ = request(
        app,
        "POST",
        "/v1/organization-memberships",
        {
            "platform_user_id": platform_user_id,
            "organization_unit_id": child_id,
            "membership_type": "member",
            "is_primary": True,
        },
    )
    assert status == 201
    status, _ = request(
        app,
        "POST",
        "/v1/organization-memberships",
        {
            "platform_user_id": platform_user_id,
            "organization_unit_id": root_id,
            "membership_type": "member",
            "is_primary": True,
        },
    )
    assert status == 409

    status, _ = request(
        app,
        "PATCH",
        f"/v1/organization-units/{child_id}/lifecycle",
        {"status": "disabled"},
    )
    assert status == 200
    status, memberships = request(
        app,
        "GET",
        f"/v1/platform-users/{platform_user_id}/organization-memberships",
    )
    assert status == 200
    assert len(cast(list[object], memberships)) == 1

    status, _ = request(
        app,
        "POST",
        "/v1/external-organization-bindings",
        {
            "source": "hr",
            "external_id": "shared-id",
            "organization_id": company_id,
        },
    )
    assert status == 201
    status, _ = request(
        app,
        "POST",
        "/v1/external-organization-bindings",
        {
            "source": "hr",
            "external_id": "shared-id",
            "organization_unit_id": root_id,
        },
    )
    assert status == 409

    status, _ = request(app, "DELETE", f"/v1/organization-units/{root_id}")
    assert status == 409
    assert "/v1/organization-units/{unit_id}/descendants" in app.openapi()["paths"]


def test_membership_change_routes_return_stable_conflict_codes() -> None:
    app = create_app(organization_service=OrganizationService(InMemoryOrganizationRepository()))
    _, company = request(app, "POST", "/v1/organizations", {"name": "Example", "code": "EX"})
    company_id = cast(str, cast(dict[str, object], company)["id"])
    unit_ids = []
    for code in ("A", "B"):
        _, unit = request(
            app,
            "POST",
            f"/v1/organizations/{company_id}/units",
            {"name": code, "code": code, "sort_order": 0, "parent_id": None},
        )
        unit_ids.append(cast(str, cast(dict[str, object], unit)["id"]))
    user_id = str(uuid4())
    _, membership = request(
        app,
        "POST",
        "/v1/organization-memberships",
        {
            "platform_user_id": user_id,
            "organization_unit_id": unit_ids[0],
            "membership_type": "employee",
            "is_primary": False,
        },
    )
    membership_id = cast(str, cast(dict[str, object], membership)["id"])
    status, body = request(
        app,
        "POST",
        f"/v1/organization-memberships/{membership_id}/primary",
        {"replaces_primary_membership_id": str(uuid4())},
    )
    assert (status, cast(dict[str, object], body)["code"]) == (409, "primary_membership_changed")
    status, body = request(
        app,
        "POST",
        f"/v1/organization-memberships/{membership_id}/transfer",
        {"organization_unit_id": unit_ids[1]},
    )
    assert status == 201 and cast(dict[str, object], body)["organization_unit_id"] == unit_ids[1]
    status, body = request(app, "POST", f"/v1/organization-memberships/{membership_id}/end", {})
    assert (status, cast(dict[str, object], body)["code"]) == (409, "membership_not_active")
    status, _ = request(app, "POST", f"/v1/organization-memberships/{uuid4()}/end", {})
    assert status == 404
