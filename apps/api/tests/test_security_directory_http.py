import asyncio
import json
import re
from dataclasses import replace
from datetime import timedelta
from typing import cast
from urllib.parse import urlsplit
from uuid import UUID

import pytest
from fastapi import FastAPI
from starlette.types import ASGIApp, Message, Receive, Scope, Send
from test_security_directory_service import ACTOR, MACHINE, NOW, Fixture, install_time_window
from test_security_directory_service import fixture as fixture

from agent_platform_api.authorization import http
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import (
    DataScope,
    DecisionEffect,
    MembershipFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.security_directory.api import router
from agent_platform_api.security_directory.http import directory_response_send, is_directory_read
from agent_platform_api.security_directory.service import SecurityDirectory


def composed_app(
    access: AccessApplication, service: SecurityDirectory, monkeypatch: pytest.MonkeyPatch
) -> FastAPI:
    """Exercise the actual middleware at the proposed shared integration seam.

    Production _route/main wiring is intentionally owned by the coordinator. This
    exact-route shim represents that patch; it never bypasses authentication,
    application decisions, transaction completion or response buffering.
    """
    original = http._route

    def routes(method: str, path: str, body: bytes) -> http._Route:
        if is_directory_read(method, path):
            if match := re.fullmatch(
                r"/v1/(?:platform-users/([^/]+)/identity-bindings|organizations/([^/]+)/units)",
                path,
            ):
                UUID(match[1] or match[2])
            return http._Route(None)
        return original(method, path, body)

    monkeypatch.setattr(http, "_route", routes)

    class ComposedAccessMiddleware(http.AccessMiddleware):
        async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
            # Header-only shim equivalent to the pending shared no-store condition;
            # the original middleware still owns credential classification and limits.
            send = directory_response_send(
                scope.get("method", ""), http._application_path(scope), send
            )
            await super().__call__(scope, receive, send)

    app = FastAPI()
    app.state.security_directory = service
    app.include_router(router)
    app.add_middleware(ComposedAccessMiddleware, access=access)
    return app


def request(app: ASGIApp, path: str, *, token: str | None = "human") -> tuple[int, object]:
    status, body, _ = response(app, path, token=token)
    return status, body


def response(
    app: ASGIApp,
    path: str,
    *,
    token: str | None = "human",
    request_body: bytes = b"",
) -> tuple[int, object, dict[bytes, bytes]]:
    async def run() -> tuple[int, object, dict[bytes, bytes]]:
        url = urlsplit(path)
        received = False
        outgoing: list[Message] = []

        async def receive() -> Message:
            nonlocal received
            if received:
                return {"type": "http.disconnect"}
            received = True
            return {"type": "http.request", "body": request_body, "more_body": False}

        async def send(message: Message) -> None:
            outgoing.append(message)

        scope: Scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": url.path,
            "raw_path": url.path.encode(),
            "query_string": url.query.encode(),
            "root_path": "",
            "headers": [
                (b"host", b"synthetic.test"),
                *([(b"authorization", f"Bearer {token}".encode())] if token is not None else []),
            ],
            "client": ("127.0.0.1", 12345),
            "server": ("synthetic.test", 80),
        }
        await app(scope, receive, send)
        start = next(row for row in outgoing if row["type"] == "http.response.start")
        body = b"".join(row.get("body", b"") for row in outgoing)
        return cast(int, start["status"]), json.loads(body), dict(start["headers"])

    return asyncio.run(run())


@pytest.mark.parametrize("status", [200, 401, 403, 422, 503])
@pytest.mark.parametrize("kind", ["provider", "binding", "organization", "unit"])
def test_directory_no_store_covers_success_and_all_error_paths(
    fixture: Fixture,
    monkeypatch: pytest.MonkeyPatch,
    status: int,
    kind: str,
) -> None:
    paths = {
        "provider": "/v1/identity-providers",
        "binding": f"/v1/platform-users/{ACTOR}/identity-bindings",
        "organization": "/v1/organizations",
        "unit": f"/v1/organizations/{UUID(int=4)}/units",
    }
    if status != 403:
        for resource in (
            "identity_provider",
            "platform_user",
            "identity_binding",
            "organization",
            "organization_unit",
        ):
            fixture.grant(resource)
    app = composed_app(fixture.access, fixture.service, monkeypatch)
    if status == 503:
        del app.state.security_directory
    path = paths[kind] + ("?limit=0" if status == 422 else "")
    actual, _, headers = response(app, path, token=None if status == 401 else "human")
    assert actual == status
    assert headers[b"cache-control"] == b"no-store"
    assert headers[b"pragma"] == b"no-cache"


def test_directory_privacy_does_not_reclassify_credentials_or_change_other_responses() -> None:
    sent: list[Message] = []

    async def send(message: Message) -> None:
        sent.append(message)

    assert directory_response_send("POST", "/v1/identity-providers", send) is send
    assert directory_response_send("GET", "/v1/platform-users", send) is send
    assert directory_response_send("GET", "/v1/model-registry/id/credential", send) is send
    assert not http._credential_path("/v1/identity-providers")
    assert http._CREDENTIAL_REQUEST_LIMIT < http._REQUEST_LIMIT
    message: Message = {
        "type": "http.response.start",
        "status": 200,
        "headers": [
            (b"Cache-Control", b"public, max-age=86400"),
            (b"Pragma", b"cache"),
            (b"content-type", b"application/json"),
        ],
    }
    wrapped = directory_response_send(
        "GET", "/v1/platform-users/not-a-uuid/identity-bindings", send
    )
    async def deliver() -> None:
        await wrapped(message)

    asyncio.run(deliver())
    assert dict(sent[0]["headers"]) == {
        b"cache-control": b"no-store",
        b"pragma": b"no-cache",
        b"content-type": b"application/json",
    }
    assert message["headers"][0] == (b"Cache-Control", b"public, max-age=86400")


@pytest.mark.parametrize("body_size,expected", [(16_385, 200), (1_048_577, 413)])
def test_directory_privacy_retains_existing_noncredential_body_limit(
    fixture: Fixture,
    monkeypatch: pytest.MonkeyPatch,
    body_size: int,
    expected: int,
) -> None:
    fixture.grant("identity_provider")
    app = composed_app(fixture.access, fixture.service, monkeypatch)
    status, _, headers = response(app, "/v1/identity-providers", request_body=b" " * body_size)
    assert status == expected
    assert headers[b"cache-control"] == b"no-store"


@pytest.mark.parametrize("token", [None, "invalid"])
def test_authentication_precedes_all_four_directory_reads(
    fixture: Fixture,
    monkeypatch: pytest.MonkeyPatch,
    token: str | None,
) -> None:
    app = composed_app(fixture.access, fixture.service, monkeypatch)
    for path in (
        "/v1/identity-providers",
        "/v1/organizations",
        f"/v1/platform-users/{ACTOR}/identity-bindings",
        f"/v1/organizations/{UUID(int=4)}/units",
    ):
        assert request(app, path, token=token)[0] == 401
    assert not fixture.source.calls


def test_missing_grants_and_service_do_not_read_directory(
    fixture: Fixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = composed_app(fixture.access, fixture.service, monkeypatch)
    assert request(app, "/v1/identity-providers")[0] == 403
    fixture.grant("identity_provider")
    assert request(app, "/v1/identity-providers", token="machine")[0] == 403
    assert not fixture.source.calls


@pytest.mark.parametrize(
    "query",
    [
        "unknown=x",
        "owner_id=x",
        "environment=TEST",
        "limit=1&limit=2",
        "offset=0&offset=0",
        "limit=0",
        "limit=101",
        "offset=10001",
        "offset=-1",
        "limit=1.5",
        "limit=",
        "limit=%2B1",
        "limit=000001",
        "limit=１２",
        "limit=1&offset=0&subject=human",
    ],
)
def test_closed_query_rejects_without_data_read(
    fixture: Fixture,
    monkeypatch: pytest.MonkeyPatch,
    query: str,
) -> None:
    fixture.grant("identity_provider")
    app = composed_app(fixture.access, fixture.service, monkeypatch)
    status, body = request(app, "/v1/identity-providers?" + query)
    assert status == 422
    assert "Invalid directory query." in str(body)
    assert not fixture.source.calls


def test_public_shapes_have_no_totals_profiles_claims_or_provider_private_values(
    fixture: Fixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for kind in (
        "platform_user",
        "identity_provider",
        "identity_binding",
        "organization",
        "organization_unit",
    ):
        fixture.grant(kind)
    app = composed_app(fixture.access, fixture.service, monkeypatch)
    before = fixture.store.snapshot
    contracts = (
        ("/v1/identity-providers", {"id", "name", "issuer", "status", "created_at", "updated_at"}),
        (
            f"/v1/platform-users/{ACTOR}/identity-bindings",
            {
                "id",
                "platform_user_id",
                "identity_provider_id",
                "subject",
                "status",
                "created_at",
                "unbound_at",
            },
        ),
        ("/v1/organizations", {"id", "name", "code", "status", "created_at", "updated_at"}),
        (
            f"/v1/organizations/{UUID(int=4)}/units",
            {
                "id",
                "organization_id",
                "parent_id",
                "name",
                "code",
                "status",
                "sort_order",
                "created_at",
                "updated_at",
                "leader_user_id",
            },
        ),
    )
    for path, fields in contracts:
        status, body = request(app, path)
        assert status == 200
        page = cast(dict[str, object], body)
        assert set(page) == {"items", "next_offset"} and page["next_offset"] is None
        rows = cast(list[dict[str, object]], page["items"])
        assert rows and all(set(row) == fields for row in rows)
    assert fixture.store.snapshot == before
    assert all(row.action == "read" for row in fixture.store.audits)
    assert request(app, f"/v1/platform-users/{MACHINE}/identity-bindings")[0] == 403


def test_sparse_http_page_does_not_leak_rejected_metadata(
    fixture: Fixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture.grant("identity_provider", scope=DataScope.EXPLICIT_RESOURCES, ids=(UUID(int=3),))
    app = composed_app(fixture.access, fixture.service, monkeypatch)
    status, body = request(app, "/v1/identity-providers?limit=2")
    assert status == 200
    page = cast(dict[str, object], body)
    assert page["next_offset"] is None
    assert [row["id"] for row in cast(list[dict[str, object]], page["items"])] == [
        str(UUID(int=3))
    ]
    assert "Provider 1" not in str(body) and "Provider 2" not in str(body)
    assert request(app, "/v1/identity-providers?limit=2&offset=1") == (
        200, {"items": [], "next_offset": None}
    )
    fixture.grant("identity_provider", effect=DecisionEffect.DENY)
    assert request(app, "/v1/identity-providers?offset=2")[0] == 403


_DIRECTORY_ROUTES = (
    ("identity_provider", "/v1/identity-providers"),
    ("identity_binding", f"/v1/platform-users/{ACTOR}/identity-bindings"),
    ("organization", "/v1/organizations"),
    ("organization_unit", f"/v1/organizations/{UUID(int=4)}/units"),
)


def _set_directory_rows(fixture: Fixture, resource: str, identities: tuple[UUID, ...]) -> None:
    """Change only stored rows/facts, never the policy used by before/after requests."""
    if resource == "identity_provider":
        template = fixture.source.provider_rows[0]
        fixture.source.provider_rows = tuple(
            replace(template, id=identity, name=f"Provider {identity.int}")
            for identity in identities
        )
        for identity in identities:
            fixture.fact(resource, identity)
    elif resource == "identity_binding":
        binding_template = fixture.source.binding_rows[0]
        fixture.source.binding_rows = tuple(
            replace(binding_template, id=identity, subject=f"synthetic-{identity.int}")
            for identity in identities
        )
        for identity in identities:
            fixture.fact(resource, identity, owner=Subject(ACTOR, SubjectKind.HUMAN))
    elif resource == "organization":
        organization_template = fixture.source.organization_rows[0]
        fixture.source.organization_rows = tuple(
            replace(
                organization_template, id=identity,
                name=f"Organization {identity.int}", code=f"org-{identity.int}",
            )
            for identity in identities
        )
        for identity in identities:
            fixture.fact(resource, identity, organization_id=identity)
    else:
        assert resource == "organization_unit"
        unit_template = fixture.source.unit_rows[0]
        fixture.source.unit_rows = tuple(
            replace(
                unit_template, id=identity,
                name=f"Unit {identity.int}", code=f"unit-{identity.int}",
            )
            for identity in identities
        )
        for identity in identities:
            fixture.fact(resource, identity, organization_id=UUID(int=4), unit_id=identity)


def _grant_directory_parent(fixture: Fixture, resource: str) -> None:
    if resource == "identity_binding":
        fixture.grant("platform_user")
    elif resource == "organization_unit":
        fixture.grant("organization")


@pytest.mark.parametrize("resource,path", _DIRECTORY_ROUTES)
@pytest.mark.parametrize("default_allowed", [False, True])
def test_denied_insertions_do_not_change_http_pages_or_termination(
    fixture: Fixture,
    monkeypatch: pytest.MonkeyPatch,
    resource: str,
    path: str,
    default_allowed: bool,
) -> None:
    visible = tuple(UUID(int=value) for value in (1000, 2000, 3000))
    denied = tuple(UUID(int=value) for value in (500, 1500, 2500, 3500))
    _grant_directory_parent(fixture, resource)
    if default_allowed:
        fixture.grant(resource)
        # These fixed denials exist before their rows do: only stored rows change below.
        fixture.grant(
            resource, effect=DecisionEffect.DENY,
            scope=DataScope.EXPLICIT_RESOURCES, ids=denied,
        )
    else:
        fixture.grant(resource, scope=DataScope.EXPLICIT_RESOURCES, ids=visible)
    _set_directory_rows(fixture, resource, visible)
    app = composed_app(fixture.access, fixture.service, monkeypatch)
    paths = tuple(f"{path}?limit=2&offset={offset}" for offset in (0, 2, 3))
    before = tuple(request(app, selected) for selected in paths)
    first, second = (cast(dict[str, object], result[1]) for result in before[:2])
    assert all(status == 200 for status, _ in before)
    assert [row["id"] for row in cast(list[dict[str, object]], first["items"])] == [
        str(identity) for identity in visible[:2]
    ]
    assert first["next_offset"] == 2
    assert [row["id"] for row in cast(list[dict[str, object]], second["items"])] == [
        str(visible[2])
    ]
    assert second["next_offset"] is None
    assert before[2] == (200, {"items": [], "next_offset": None})
    policy_before = fixture.store.snapshot
    _set_directory_rows(fixture, resource, tuple(sorted((*visible, *denied))))
    assert tuple(request(app, selected) for selected in paths) == before
    assert fixture.store.snapshot == policy_before


@pytest.mark.parametrize("resource,path", _DIRECTORY_ROUTES)
def test_empty_and_all_denied_directories_have_the_same_terminal_http_page(
    fixture: Fixture,
    monkeypatch: pytest.MonkeyPatch,
    resource: str,
    path: str,
) -> None:
    _grant_directory_parent(fixture, resource)
    fixture.grant(resource, scope=DataScope.EXPLICIT_RESOURCES, ids=(UUID(int=9000),))
    _set_directory_rows(fixture, resource, (UUID(int=500), UUID(int=1500)))
    app = composed_app(fixture.access, fixture.service, monkeypatch)
    expected: tuple[int, dict[str, object]] = (200, {"items": [], "next_offset": None})
    assert request(app, path + "?limit=1") == expected
    _set_directory_rows(fixture, resource, ())
    assert request(app, path + "?limit=1") == expected


@pytest.mark.parametrize("boundary", ["effective_from", "effective_to"])
def test_membership_time_boundary_returns_private_503_and_rolls_back_query_audits(
    fixture: Fixture,
    monkeypatch: pytest.MonkeyPatch,
    boundary: str,
) -> None:
    fixture.grant("organization", scope=DataScope.ORGANIZATION)
    transition = NOW + timedelta(seconds=1)
    fixture.facts.actor = replace(
        fixture.facts.actor,
        memberships=(
            MembershipFacts(
                UUID(int=4), UUID(int=6), (UUID(int=6),),
                effective_from=transition if boundary == "effective_from" else None,
                effective_to=transition if boundary == "effective_to" else None,
            ),
        ),
    )
    install_time_window(fixture, monkeypatch, NOW, NOW + timedelta(seconds=2))
    app = composed_app(fixture.access, fixture.service, monkeypatch)
    rolled_back, committed = fixture.store.rolled_back, fixture.store.committed
    status, body, headers = response(app, "/v1/organizations?limit=1")
    assert status == 503
    assert cast(dict[str, object], body)["code"] == "access_unavailable"
    assert "items" not in cast(dict[str, object], body)
    assert "Organization 4" not in str(body) and str(UUID(int=4)) not in str(body)
    assert headers[b"cache-control"] == b"no-store" and headers[b"pragma"] == b"no-cache"
    assert fixture.store.rolled_back == rolled_back + 1
    assert fixture.store.committed == committed
    assert fixture.store.audits and all(
        decision.decision is DecisionEffect.DENY for decision in fixture.store.audits
    )


def test_repository_cross_parent_fault_is_not_a_successful_response(
    fixture: Fixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture.grant("platform_user")
    fixture.grant("identity_binding")
    invalid_rows = (
        replace(fixture.source.binding_rows[0], platform_user_id=MACHINE, subject="private-other"),
    )
    monkeypatch.setattr(fixture.source, "read_page", lambda *_args: invalid_rows)
    app = composed_app(fixture.access, fixture.service, monkeypatch)
    rolled_back = fixture.store.rolled_back
    committed = fixture.store.committed
    status, body = request(app, f"/v1/platform-users/{ACTOR}/identity-bindings")
    assert status == 503 and "private-other" not in str(body)
    assert fixture.store.rolled_back == rolled_back + 1
    assert fixture.store.committed == committed
    assert fixture.store.audits and all(
        decision.decision is DecisionEffect.DENY for decision in fixture.store.audits
    )
