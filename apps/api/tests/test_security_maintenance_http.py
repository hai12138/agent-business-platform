"""Maintenance HTTP contracts over the real router, AccessMiddleware and Casbin.

The real main.create_app owns route registration and middleware. The fixture's repository
is an explicit synthetic boundary double. These tests require the separately reviewed
catalog/facts and main/middleware patches to be installed; they never install route,
header or permission shims and do not claim PostgreSQL CAS, Outbox or migration coverage.
"""

import asyncio
import json
from dataclasses import asdict
from typing import cast
from urllib.parse import urlsplit

import pytest
from fastapi import FastAPI
from starlette.types import ASGIApp, Message, Scope
from test_security_directory_service import ACTOR
from test_security_maintenance_service import ORG_ID, PROFILE, UNIT_ID, Scenario
from test_security_maintenance_service import maintenance as maintenance

from agent_platform_api.authorization import http
from agent_platform_api.authorization.domain import DecisionEffect
from agent_platform_api.organization.api import OrganizationResponse, OrganizationUnitResponse
from agent_platform_api.security_maintenance.domain import MaintenanceNotFoundError
from agent_platform_api.security_maintenance.http import is_maintenance_path

ROUTES = {
    "profile": f"/v1/platform-users/{ACTOR}/profile",
    "organization": f"/v1/organizations/{ORG_ID}/metadata",
    "unit": f"/v1/organization-units/{UNIT_ID}/metadata",
}


def composed_app(maintenance: Scenario, monkeypatch: pytest.MonkeyPatch) -> FastAPI:
    """Use installed shared assembly with synthetic persistence and no configured DB."""
    monkeypatch.delenv("PLATFORM_DATABASE_URL", raising=False)
    from agent_platform_api.main import create_app

    app = create_app(access_application=maintenance.access)
    app.state.security_maintenance = maintenance.service
    return app


def response(
    app: ASGIApp,
    method: str,
    path: str,
    body: object = None,
    *,
    token: str | None = "human",
    raw_body: bytes | None = None,
) -> tuple[int, object, dict[bytes, bytes]]:
    async def run() -> tuple[int, object, dict[bytes, bytes]]:
        url = urlsplit(path)
        received = False
        outgoing: list[Message] = []
        payload = (
            raw_body
            if raw_body is not None
            else (b"" if body is None else json.dumps(body).encode())
        )

        async def receive() -> Message:
            nonlocal received
            if received:
                return {"type": "http.disconnect"}
            received = True
            return {"type": "http.request", "body": payload, "more_body": False}

        async def send(message: Message) -> None:
            outgoing.append(message)

        scope: Scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": method,
            "scheme": "http",
            "path": url.path,
            "raw_path": url.path.encode(),
            "query_string": url.query.encode(),
            "root_path": "",
            "headers": [
                (b"host", b"synthetic.test"),
                (b"content-type", b"application/json"),
                *([(b"authorization", f"Bearer {token}".encode())] if token is not None else []),
            ],
            "client": ("127.0.0.1", 12345),
            "server": ("synthetic.test", 80),
        }
        await app(scope, receive, send)
        start = next(message for message in outgoing if message["type"] == "http.response.start")
        content = b"".join(message.get("body", b"") for message in outgoing)
        return cast(int, start["status"]), json.loads(content), dict(start["headers"])

    return asyncio.run(run())


def command(kind: str) -> dict[str, object]:
    if kind == "profile":
        return {"expected_revision": 0, "profile": asdict(PROFILE)}
    result: dict[str, object] = {"expected_revision": 1, "name": "Renamed", "code": "renamed"}
    if kind == "unit":
        result["sort_order"] = -7
    return result


def grant(maintenance: Scenario, kind: str) -> None:
    resource = {
        "profile": "platform_user_profile",
        "organization": "organization",
        "unit": "organization_unit",
    }[kind]
    if kind == "profile":
        maintenance.grant("platform_user")
    maintenance.grant(resource)
    maintenance.grant(resource, "update")


def assert_private_error(body: object) -> None:
    serialized = json.dumps(body)
    for private in (PROFILE.name, PROFILE.username, PROFILE.phone, PROFILE.email):
        assert private is not None and private not in serialized
    assert "synthetic-private-value" not in serialized


@pytest.mark.parametrize("kind", ROUTES)
@pytest.mark.parametrize("expected", [200, 401, 403, 409, 422, 503])
def test_no_store_on_success_auth_conflict_validation_and_unavailable_paths(
    maintenance: Scenario, monkeypatch: pytest.MonkeyPatch, kind: str, expected: int
) -> None:
    if expected != 403:
        grant(maintenance, kind)
    app = composed_app(maintenance, monkeypatch)
    path, method = ROUTES[kind], "GET"
    payload: object = None
    if expected == 409:
        assert response(app, "PUT", path, command(kind))[0] == 200
        method, payload = "PUT", command(kind)
    elif expected == 422:
        path += "?private=synthetic-private-value"
    elif expected == 503:
        del app.state.security_maintenance
    actual, body, headers = response(
        app, method, path, payload, token=None if expected == 401 else "human"
    )
    assert actual == expected
    assert headers[b"cache-control"] == b"no-store" and headers[b"pragma"] == b"no-cache"
    if expected >= 400:
        assert_private_error(body)


@pytest.mark.parametrize("method", ["GET", "PUT"])
@pytest.mark.parametrize("token", [None, "invalid"])
def test_authentication_precedes_all_maintenance_routes_and_invalid_input(
    maintenance: Scenario, monkeypatch: pytest.MonkeyPatch, method: str, token: str | None
) -> None:
    app = composed_app(maintenance, monkeypatch)
    for path in ROUTES.values():
        status, body, headers = response(
            app,
            method,
            path + "?private=synthetic-private-value",
            {"phone": PROFILE.phone},
            token=token,
        )
        assert status == 401 and headers[b"cache-control"] == b"no-store"
        assert_private_error(body)
    assert maintenance.repository.calls == []


def test_absent_profile_has_explicit_null_shape_without_creating_profile_or_changing_identity(
    maintenance: Scenario, monkeypatch: pytest.MonkeyPatch
) -> None:
    grant(maintenance, "profile")
    before = dict(maintenance.store.user_rows)
    app = composed_app(maintenance, monkeypatch)
    status, body, _ = response(app, "GET", ROUTES["profile"])
    assert status == 200
    assert body == {
        "platform_user_id": str(ACTOR),
        "revision": 0,
        "profile": None,
        "updated_at": None,
    }
    assert maintenance.repository.profiles == {} and maintenance.store.user_rows == before


def test_put_returns_stored_profile_without_granting_get_or_expanding_basic_user_dto(
    maintenance: Scenario, monkeypatch: pytest.MonkeyPatch
) -> None:
    maintenance.grant("platform_user")
    maintenance.grant("platform_user_profile", "update")
    app = composed_app(maintenance, monkeypatch)
    before = dict(maintenance.store.user_rows)
    assert response(app, "GET", ROUTES["profile"])[0] == 403
    payload = command("profile")
    fields = cast(dict[str, object], payload["profile"])
    fields["name"] = "  Synthetic Profile  "
    fields["phone"] = " +12025550199 "
    status, receipt, headers = response(app, "PUT", ROUTES["profile"], payload)
    assert status == 200 and headers[b"cache-control"] == b"no-store"
    saved = cast(dict[str, object], receipt)
    assert set(saved) == {"platform_user_id", "revision", "profile", "updated_at"}
    assert saved["platform_user_id"] == str(ACTOR) and saved["revision"] == 1
    assert saved["profile"] == asdict(PROFILE) and saved["updated_at"] is not None
    assert response(app, "GET", ROUTES["profile"])[0] == 403
    maintenance.grant("platform_user_profile")
    assert response(app, "GET", ROUTES["profile"])[1] == receipt
    basic_status, basic, _ = response(app, "GET", f"/v1/platform-users/{ACTOR}")
    assert basic_status == 200
    assert set(cast(dict[str, object], basic)) == {
        "id",
        "principal_kind",
        "status",
        "created_at",
        "updated_at",
    }
    assert_private_error(basic)
    assert maintenance.store.user_rows == before
    assert all(
        private not in repr(maintenance.store.audits) for private in asdict(PROFILE).values()
    )


@pytest.mark.parametrize("missing", ["parent", "profile"])
@pytest.mark.parametrize("method", ["GET", "PUT"])
def test_parent_and_profile_rights_are_both_required_before_private_repository_access(
    maintenance: Scenario, monkeypatch: pytest.MonkeyPatch, missing: str, method: str
) -> None:
    if missing != "parent":
        maintenance.grant("platform_user")
        maintenance.grant("platform_user", "update")
    if missing != "profile":
        maintenance.grant("platform_user_profile", "read" if method == "GET" else "update")
    app = composed_app(maintenance, monkeypatch)
    status, body, _ = response(app, method, ROUTES["profile"], command("profile"))
    assert status == 403
    assert_private_error(body)
    assert maintenance.repository.calls == [] and maintenance.repository.profiles == {}


@pytest.mark.parametrize("kind", ROUTES)
@pytest.mark.parametrize("method", ["GET", "PUT"])
def test_service_actor_with_platform_rights_is_denied_before_any_maintenance_repository_call(
    maintenance: Scenario, monkeypatch: pytest.MonkeyPatch, kind: str, method: str
) -> None:
    grant(maintenance, kind)
    app = composed_app(maintenance, monkeypatch)
    status, body, headers = response(app, method, ROUTES[kind], command(kind), token="machine")
    assert status == 403 and headers[b"cache-control"] == b"no-store"
    assert_private_error(body)
    assert maintenance.repository.calls == []
    assert len(maintenance.store.audits) == 1
    assert maintenance.store.audits[0].decision is DecisionEffect.DENY
    assert maintenance.store.audits[0].decision_code == "human_required"


@pytest.mark.parametrize(
    "mutation",
    [
        "top_extra",
        "field_extra",
        "missing_email",
        "null_profile",
        "bool_revision",
        "text_revision",
        "negative_revision",
        "large_revision",
        "numeric_phone",
        "invalid_phone",
        "blank_name",
        "long_name",
        "invalid_email",
        "null_name",
    ],
)
def test_closed_profile_put_rejects_schema_and_domain_errors_without_reflecting_personal_input(
    maintenance: Scenario, monkeypatch: pytest.MonkeyPatch, mutation: str
) -> None:
    grant(maintenance, "profile")
    payload = command("profile")
    fields = cast(dict[str, object], payload["profile"])
    if mutation == "top_extra":
        payload["role_ids"] = ["synthetic-private-value"]
    elif mutation == "field_extra":
        fields["department"] = "synthetic-private-value"
    elif mutation == "missing_email":
        del fields["email"]
    elif mutation == "null_profile":
        payload["profile"] = None
    elif mutation.endswith("revision"):
        payload["expected_revision"] = {
            "bool_revision": True,
            "text_revision": "0",
            "negative_revision": -1,
            "large_revision": 1_000_000_000,
        }[mutation]
    else:
        key, value = {
            "numeric_phone": ("phone", 12025550199),
            "invalid_phone": ("phone", "synthetic-private-value"),
            "blank_name": ("name", " "),
            "long_name": ("name", "x" * 129),
            "invalid_email": ("email", "synthetic-private-value"),
            "null_name": ("name", None),
        }[mutation]
        fields[key] = value
    app = composed_app(maintenance, monkeypatch)
    status, body, headers = response(app, "PUT", ROUTES["profile"], payload)
    assert status == 422 and headers[b"cache-control"] == b"no-store"
    assert_private_error(body)
    assert maintenance.repository.calls == [] and maintenance.repository.profiles == {}
    assert maintenance.store.committed == 0 and maintenance.store.rolled_back == 1


@pytest.mark.parametrize("kind", ROUTES)
@pytest.mark.parametrize("method", ["GET", "PUT"])
def test_queries_are_closed_and_never_reflect_supplied_contact_values(
    maintenance: Scenario, monkeypatch: pytest.MonkeyPatch, kind: str, method: str
) -> None:
    grant(maintenance, kind)
    app = composed_app(maintenance, monkeypatch)
    for query in ("phone=%2B12025550199", "revision=0&revision=1", "unexpected="):
        status, body, headers = response(app, method, ROUTES[kind] + "?" + query, command(kind))
        assert status == 422 and body == {"code": "metadata_validation"}
        assert headers[b"cache-control"] == b"no-store"
        assert_private_error(body)
    assert maintenance.repository.calls == []


def test_malformed_json_validation_does_not_reflect_partial_personal_input(
    maintenance: Scenario, monkeypatch: pytest.MonkeyPatch
) -> None:
    grant(maintenance, "profile")
    app = composed_app(maintenance, monkeypatch)
    status, body, headers = response(
        app,
        "PUT",
        ROUTES["profile"],
        raw_body=b'{"profile":{"name":"synthetic-private-value",',
    )
    assert status == 422 and body == {"code": "metadata_validation"}
    assert headers[b"cache-control"] == b"no-store"
    assert_private_error(body)
    assert maintenance.repository.calls == []


@pytest.mark.parametrize("kind", ["organization", "unit"])
@pytest.mark.parametrize("forbidden", ["status", "parent_id", "organization_id", "owner_id"])
def test_metadata_put_cannot_change_hierarchy_lifecycle_or_owner_fields(
    maintenance: Scenario, monkeypatch: pytest.MonkeyPatch, kind: str, forbidden: str
) -> None:
    grant(maintenance, kind)
    payload = command(kind)
    payload[forbidden] = "synthetic-private-value"
    app = composed_app(maintenance, monkeypatch)
    status, body, _ = response(app, "PUT", ROUTES[kind], payload)
    assert status == 422
    assert_private_error(body)
    assert maintenance.repository.calls == []


@pytest.mark.parametrize("kind", ["organization", "unit"])
def test_metadata_receipt_adds_revision_without_changing_existing_dto_or_target_fields(
    maintenance: Scenario, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    grant(maintenance, kind)
    app = composed_app(maintenance, monkeypatch)
    status, initial, _ = response(app, "GET", ROUTES[kind])
    assert status == 200
    initial_record = cast(dict[str, object], initial)
    status, saved, _ = response(app, "PUT", ROUTES[kind], command(kind))
    assert status == 200
    stored = cast(dict[str, object], saved)
    assert initial_record["revision"] == 1 and stored["revision"] == 2
    assert stored["name"] == "Renamed" and stored["code"] == "renamed"
    preserved = ("id", "status", "created_at") + (
        ("parent_id", "organization_id") if kind == "unit" else ()
    )
    assert all(stored[field] == initial_record[field] for field in preserved)
    legacy = OrganizationResponse if kind == "organization" else OrganizationUnitResponse
    assert "revision" not in legacy.model_fields
    assert set(stored) == set(legacy.model_fields) | {"revision"}
    assert response(app, "GET", ROUTES[kind])[1] == saved


def test_not_found_domain_error_is_generic_private_and_cannot_reflect_repository_message(
    maintenance: Scenario, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unavailable(*_args: object) -> None:
        raise MaintenanceNotFoundError("synthetic-private-value")

    grant(maintenance, "profile")
    monkeypatch.setattr(maintenance.repository, "get_profile", unavailable)
    app = composed_app(maintenance, monkeypatch)
    status, body, headers = response(app, "GET", ROUTES["profile"])
    assert status == 404 and headers[b"cache-control"] == b"no-store"
    assert_private_error(body)


@pytest.mark.parametrize("size,expected", [(16_385, 200), (1_048_577, 413)])
def test_maintenance_privacy_keeps_existing_noncredential_request_limit(
    maintenance: Scenario, monkeypatch: pytest.MonkeyPatch, size: int, expected: int
) -> None:
    grant(maintenance, "profile")
    assert not http._credential_path(ROUTES["profile"])
    app = composed_app(maintenance, monkeypatch)
    status, body, headers = response(app, "GET", ROUTES["profile"], raw_body=b" " * size)
    assert status == expected and headers[b"cache-control"] == b"no-store"
    if expected >= 400:
        assert_private_error(body)


@pytest.mark.parametrize("kind", ROUTES)
@pytest.mark.parametrize("fault", ["method", "invalid_uuid", "suffix"])
def test_privacy_covers_malformed_maintenance_paths_without_broadening_route_admission(
    maintenance: Scenario, monkeypatch: pytest.MonkeyPatch, kind: str, fault: str
) -> None:
    grant(maintenance, kind)
    app = composed_app(maintenance, monkeypatch)
    path, method = ROUTES[kind], "GET"
    if fault == "method":
        method = "POST"
    elif fault == "suffix":
        path += "/synthetic-private-value"
    else:
        parts = path.split("/")
        parts[3] = "synthetic-private-value"
        path = "/".join(parts)
    assert is_maintenance_path(path) and not http._credential_path(path)
    status, body, headers = response(app, method, path, command(kind))
    assert status == 403
    assert headers[b"cache-control"] == b"no-store" and headers[b"pragma"] == b"no-cache"
    assert_private_error(body)
    assert maintenance.repository.calls == []
