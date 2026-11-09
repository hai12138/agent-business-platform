from __future__ import annotations

import asyncio
import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import cast
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send
from test_access_postgres import DSN
from test_access_postgres import database as database

from agent_platform_api.authentication import AuthenticatedExternalIdentity, AuthenticationError
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import (
    DataScope,
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.authorization.http import (
    AccessMiddleware,
    _account_path,
    _identity_admin_unavailable,
)
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.main import create_app
from agent_platform_api.organization.service import OrganizationService
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.organization_repository import PostgresOrganizationRepository
from agent_platform_api.persistence.role_repository import (
    PostgresBusinessRoleRepository,
    PostgresPlatformRoleRepository,
)
from agent_platform_api.role.service import BusinessRoleService, PlatformRoleService

pg = pytest.mark.skipif(DSN is None, reason="isolated DB required")


class SyntheticVerifier:
    """Synthetic external IdP boundary; no mocked platform authentication/application."""

    def verify(self, token: str) -> AuthenticatedExternalIdentity:
        subject = {"admin-token": "admin", "reader-token": "reader"}.get(token)
        if subject is None:
            raise AuthenticationError()
        return AuthenticatedExternalIdentity("https://http.example.test", subject)


@dataclass(frozen=True)
class SecuredHttp:
    app: FastAPI
    access: AccessApplication
    store: PostgresAccessRepository
    identities: IdentityService
    roles: PlatformRoleService
    organizations: OrganizationService
    admin_id: UUID
    reader_id: UUID


@pytest.fixture
def secured(database: str) -> SecuredHttp:
    identities = IdentityService(PostgresIdentityRepository(database))
    admin, reader = identities.create_platform_user(), identities.create_platform_user()
    issuer = "https://http.example.test"
    identities.register_identity_provider(name="Synthetic HTTP", issuer=issuer)
    identities.bind_identity(platform_user_id=admin.id, issuer=issuer, subject="admin")
    identities.bind_identity(platform_user_id=reader.id, issuer=issuer, subject="reader")
    store = PostgresAccessRepository(database)
    store.bootstrap(admin.id, trusted_issuer=issuer)
    access = AccessApplication(
        store,
        PostgresPrincipalDirectory(database),
        SyntheticVerifier(),
        AuthorizationService(CasbinAuthorizationEngine()),
    )
    roles = PlatformRoleService(PostgresPlatformRoleRepository(database))
    organizations = OrganizationService(PostgresOrganizationRepository(database))
    app = create_app(
        identities,
        organizations,
        roles,
        BusinessRoleService(PostgresBusinessRoleRepository(database)),
        access_application=access,
    )
    return SecuredHttp(app, access, store, identities, roles, organizations, admin.id, reader.id)


def bearer(token: str) -> list[tuple[bytes, bytes]]:
    return [(b"authorization", f"Bearer {token}".encode("ascii"))]


def access_request(
    app: ASGIApp,
    method: str,
    path: str,
    payload: Mapping[str, object] | None = None,
    headers: list[tuple[bytes, bytes]] | None = None,
) -> tuple[int, object | None]:
    return asyncio.run(_access_request(app, method, path, payload, headers))


async def _access_request(
    app: ASGIApp,
    method: str,
    path: str,
    payload: Mapping[str, object] | None,
    headers: list[tuple[bytes, bytes]] | None,
) -> tuple[int, object | None]:
    body = b"" if payload is None else json.dumps(payload).encode("utf-8")
    incoming: list[Message] = [{"type": "http.request", "body": body, "more_body": False}]
    outgoing: list[Message] = []

    async def receive() -> Message:
        return incoming.pop(0) if incoming else {"type": "http.disconnect"}

    async def send(message: Message) -> None:
        outgoing.append(message)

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
        "headers": [
            (b"host", b"test"),
            (b"content-type", b"application/json"),
            *(headers or []),
        ],
        "client": ("127.0.0.1", 12345),
        "server": ("test", 80),
    }
    await app(scope, receive, send)
    start = next(item for item in outgoing if item["type"] == "http.response.start")
    encoded = b"".join(
        cast(bytes, item.get("body", b""))
        for item in outgoing
        if item["type"] == "http.response.body"
    )
    return cast(int, start["status"]), None if not encoded else json.loads(encoded)


def _canned_app(status: int, body: bytes) -> ASGIApp:
    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        await send(
            {
                "type": "http.response.start",
                "status": status,
                "headers": [(b"content-type", b"application/json")],
            }
        )
        await send({"type": "http.response.body", "body": body, "more_body": False})

    return app


def raw_access_request(
    app: ASGIApp,
    method: str,
    path: str,
    payload: Mapping[str, object] | None = None,
    headers: list[tuple[bytes, bytes]] | None = None,
) -> tuple[int, list[tuple[bytes, bytes]], bytes]:
    return asyncio.run(_raw_access_request(app, method, path, payload, headers))


async def _raw_access_request(
    app: ASGIApp,
    method: str,
    path: str,
    payload: Mapping[str, object] | None,
    headers: list[tuple[bytes, bytes]] | None,
) -> tuple[int, list[tuple[bytes, bytes]], bytes]:
    body = b"" if payload is None else json.dumps(payload).encode("utf-8")
    incoming: list[Message] = [{"type": "http.request", "body": body, "more_body": False}]
    outgoing: list[Message] = []

    async def receive() -> Message:
        return incoming.pop(0) if incoming else {"type": "http.disconnect"}

    async def send(message: Message) -> None:
        outgoing.append(message)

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
        "headers": [
            (b"host", b"test"),
            (b"content-type", b"application/json"),
            *(headers or []),
        ],
        "client": ("127.0.0.1", 12345),
        "server": ("test", 80),
    }
    await app(scope, receive, send)
    start = next(item for item in outgoing if item["type"] == "http.response.start")
    encoded = b"".join(
        cast(bytes, item.get("body", b""))
        for item in outgoing
        if item["type"] == "http.response.body"
    )
    return (
        cast(int, start["status"]),
        cast(list[tuple[bytes, bytes]], start.get("headers", [])),
        encoded,
    )


def test_unconfigured_protected_http_fails_closed_but_documentation_remains_public() -> None:
    app = AccessMiddleware(create_app(), access=None)
    assert access_request(app, "POST", "/v1/platform-users")[0] == 503
    assert access_request(app, "GET", "/openapi.json")[0] == 200


@pg
@pytest.mark.parametrize(
    "headers",
    [
        [],
        [(b"authorization", b"Basic admin-token")],
        [(b"authorization", b"Bearer invalid")],
        [(b"authorization", b"Bearer  admin-token")],
        [(b"authorization", b"Bearer admin-token"), (b"authorization", b"Bearer reader-token")],
    ],
)
def test_http_requires_one_verified_bearer_credential(
    secured: SecuredHttp,
    headers: list[tuple[bytes, bytes]],
) -> None:
    assert access_request(secured.app, "GET", "/v1/platform-roles", headers=headers)[0] == 401


@pg
def test_real_http_denies_direct_unauthorized_mutation_and_allows_current_admin(
    secured: SecuredHttp,
) -> None:
    original = secured.roles.list_roles()
    payload = {"code": "http-created", "name": "HTTP created"}
    status, denied = access_request(
        secured.app, "POST", "/v1/platform-roles", payload, bearer("reader-token")
    )
    assert status == 403
    assert secured.roles.list_roles() == original
    assert cast(dict[str, object], denied)["decision"] == "deny"
    assert secured.store.list_audits()[-1].decision is DecisionEffect.DENY
    status, created = access_request(
        secured.app, "POST", "/v1/platform-roles", payload, bearer("admin-token")
    )
    assert status == 201
    role_id = cast(dict[str, object], created)["id"]
    assert (
        access_request(
            secured.app, "GET", f"/v1/platform-roles/{role_id}", headers=bearer("admin-token")
        )[0]
        == 200
    )


@pg
def test_http_rechecks_disabled_actor_and_rejects_unmapped_v1_paths(secured: SecuredHttp) -> None:
    secured.identities.set_platform_user_status(secured.reader_id, LifecycleStatus.DISABLED)
    assert (
        access_request(secured.app, "GET", "/v1/platform-roles", headers=bearer("reader-token"))[0]
        == 401
    )
    for method, path in (("GET", "/v1/future-admin"), ("PUT", "/v1/platform-roles")):
        assert access_request(secured.app, method, path, headers=bearer("admin-token"))[0] == 403


@pg
def test_http_response_waits_for_last_administrator_guard_before_reporting_success(
    secured: SecuredHttp,
) -> None:
    status, response = access_request(
        secured.app,
        "PATCH",
        f"/v1/platform-users/{secured.admin_id}",
        {"status": "disabled"},
        bearer("admin-token"),
    )
    assert status == 409
    assert "last_administrator" in str(response)
    assert secured.identities.get_platform_user(secured.admin_id).status is LifecycleStatus.ENABLED


@pg
def test_scoped_role_list_and_detail_agree_and_foreign_assignment_parent_is_denied(
    secured: SecuredHttp,
) -> None:
    first = secured.roles.create_role(code="first", name="First")
    hidden = secured.roles.create_role(code="hidden", name="Hidden")
    reader = secured.roles.create_role(code="scoped-reader", name="Scoped reader")
    assignment = secured.roles.assign_user(reader.id, secured.reader_id)
    policy = PermissionPolicy(
        uuid4(),
        reader.id,
        PermissionDomain.PLATFORM,
        "read",
        "platform_role",
        DecisionEffect.ALLOW,
        DataScope.EXPLICIT_RESOURCES,
        resource_ids=(first.id,),
    )
    secured.store.replace_role_policies(
        PermissionDomain.PLATFORM,
        reader.id,
        (policy,),
        expected_version=1,
        actor_id=secured.admin_id,
    )
    status, body = access_request(
        secured.app, "GET", "/v1/platform-roles", headers=bearer("reader-token")
    )
    assert status == 200
    assert [row["id"] for row in cast(list[dict[str, object]], body)] == [str(first.id)]
    assert (
        access_request(
            secured.app, "GET", f"/v1/platform-roles/{hidden.id}", headers=bearer("reader-token")
        )[0]
        == 403
    )
    assert (
        access_request(
            secured.app,
            "DELETE",
            f"/v1/platform-roles/{hidden.id}/assignments/{assignment.id}",
            headers=bearer("admin-token"),
        )[0]
        == 403
    )
    assert secured.roles.list_assignments(reader.id) == (assignment,)


@pg
def test_http_error_response_rolls_back_partial_writes_and_retains_failed_attempt(
    secured: SecuredHttp,
) -> None:
    downstream = FastAPI()

    @downstream.post("/v1/platform-roles")
    def rejected_command() -> JSONResponse:
        secured.roles.create_role(code="must-rollback", name="Must roll back")
        return JSONResponse({"detail": "Synthetic rejected operation"}, status_code=422)

    before = secured.roles.list_roles()
    app = AccessMiddleware(downstream, secured.access)
    assert access_request(app, "POST", "/v1/platform-roles", {}, bearer("admin-token"))[0] == 422
    assert secured.roles.list_roles() == before
    assert secured.store.list_audits()[-1].decision_code == "request_failed"
    assert secured.store.list_audits()[-1].decision is DecisionEffect.DENY


@pg
@pytest.mark.parametrize("failure", ["shape", "exception", "response"])
def test_unexpected_downstream_state_never_exposes_details_or_reports_success(
    secured: SecuredHttp,
    failure: str,
) -> None:
    downstream = FastAPI()

    @downstream.get("/v1/platform-roles")
    def failed_query() -> JSONResponse:
        if failure == "exception":
            raise RuntimeError("internal-connection-secret")
        return JSONResponse(
            {"internal": "internal-connection-secret"},
            status_code=503 if failure == "response" else 200,
        )

    status, result = access_request(
        AccessMiddleware(downstream, secured.access),
        "GET",
        "/v1/platform-roles",
        headers=bearer("admin-token"),
    )
    assert status == 503
    assert "internal-connection-secret" not in str(result)


@pg
def test_concurrent_http_commands_do_not_deadlock_the_event_loop(secured: SecuredHttp) -> None:
    async def perform() -> tuple[int, int]:
        first, second = await asyncio.wait_for(
            asyncio.gather(
                _access_request(
                    secured.app,
                    "POST",
                    "/v1/platform-roles",
                    {"code": "parallel-first", "name": "First"},
                    bearer("admin-token"),
                ),
                _access_request(
                    secured.app,
                    "POST",
                    "/v1/platform-roles",
                    {"code": "parallel-second", "name": "Second"},
                    bearer("admin-token"),
                ),
            ),
            timeout=15,
        )
        return first[0], second[0]

    assert asyncio.run(perform()) == (201, 201)
    assert {role.code for role in secured.roles.list_roles()} >= {
        "parallel-first",
        "parallel-second",
    }


@pg
def test_org_creation_and_membership_select_real_parent_facts_and_keep_body_contract(
    secured: SecuredHttp,
) -> None:
    headers = bearer("admin-token")
    status, body = access_request(
        secured.app,
        "POST",
        "/v1/organizations",
        {"name": "HTTP Organization", "code": "http"},
        headers,
    )
    assert status == 201
    org_id = cast(str, cast(dict[str, object], body)["id"])
    status, body = access_request(
        secured.app,
        "POST",
        f"/v1/organizations/{org_id}/units",
        {"name": "Root", "code": "root"},
        headers,
    )
    assert status == 201
    root_id = cast(str, cast(dict[str, object], body)["id"])
    status, body = access_request(
        secured.app,
        "POST",
        f"/v1/organizations/{org_id}/units",
        {"name": "Child", "code": "child", "parent_id": root_id},
        headers,
    )
    assert status == 201
    child_id = cast(str, cast(dict[str, object], body)["id"])
    assert (
        access_request(
            secured.app,
            "POST",
            "/v1/organization-memberships",
            {
                "platform_user_id": str(secured.reader_id),
                "organization_unit_id": child_id,
                "membership_type": "employee",
                "is_primary": True,
            },
            headers,
        )[0]
        == 201
    )
    assert (
        access_request(
            secured.app,
            "POST",
            "/v1/external-organization-bindings",
            {
                "source": "synthetic",
                "external_id": "external-child",
                "organization_unit_id": child_id,
            },
            headers,
        )[0]
        == 201
    )
    status, path = access_request(
        secured.app, "GET", f"/v1/organization-units/{child_id}/path", headers=headers
    )
    assert status == 200
    assert [row["id"] for row in cast(list[dict[str, object]], path)] == [root_id, child_id]
    assert (
        access_request(
            secured.app,
            "PATCH",
            f"/v1/organization-units/{root_id}/lifecycle",
            {"status": "disabled"},
            headers,
        )[0]
        == 200
    )
    assert (
        access_request(
            secured.app,
            "POST",
            f"/v1/organizations/{org_id}/units",
            {"name": "Forbidden", "code": "forbidden", "parent_id": root_id},
            headers,
        )[0]
        == 403
    )
    assert (
        access_request(
            secured.app,
            "PATCH",
            f"/v1/organization-units/{child_id}/parent",
            {"parent_id": None},
            headers,
        )[0]
        == 403
    )
    assert (
        access_request(
            secured.app,
            "PATCH",
            f"/v1/organization-units/{root_id}/lifecycle",
            {"status": "enabled"},
            headers,
        )[0]
        == 200
    )
    assert (
        access_request(
            secured.app,
            "PATCH",
            f"/v1/organization-units/{child_id}/parent",
            {"parent_id": None},
            headers,
        )[0]
        == 200
    )


@pg
def test_new_identity_binding_uses_existing_human_as_target_not_claimed_owner(
    secured: SecuredHttp,
) -> None:
    path = f"/v1/platform-users/{secured.reader_id}/identity-bindings"
    payload = {"issuer": "https://http.example.test", "subject": "second-reader"}
    status, body = access_request(secured.app, "POST", path, payload, bearer("admin-token"))
    assert status == 201
    assert cast(dict[str, object], body)["platform_user_id"] == str(secured.reader_id)
    assert (
        access_request(
            secured.app,
            "POST",
            path,
            {**payload, "owner": str(secured.admin_id)},
            bearer("admin-token"),
        )[0]
        == 422
    )
    assert (
        access_request(
            secured.app,
            "POST",
            f"/v1/platform-users/{uuid4()}/identity-bindings",
            payload,
            bearer("admin-token"),
        )[0]
        == 403
    )


@pg
@pytest.mark.parametrize("kind", ["platform", "business"])
def test_complete_existing_role_http_contract_remains_protected_without_changing_dtos(
    secured: SecuredHttp,
    kind: str,
) -> None:
    headers = bearer("admin-token")
    root = f"/v1/{kind}-roles"
    status, body = access_request(
        secured.app, "POST", root, {"code": "http-role", "name": "HTTP"}, headers
    )
    assert status == 201
    role = cast(dict[str, object], body)
    assert role["role_kind"] == kind
    role_path = f"{root}/{role['id']}"
    assert access_request(secured.app, "GET", role_path, headers=headers) == (200, role)
    status, body = access_request(
        secured.app,
        "POST",
        role_path + "/assignments",
        {"platform_user_id": str(secured.reader_id)},
        headers,
    )
    assert status == 201
    assignment = cast(dict[str, object], body)
    assert access_request(secured.app, "GET", role_path + "/assignments", headers=headers) == (
        200,
        [assignment],
    )
    user_root = f"/v1/platform-users/{secured.reader_id}/{kind}"
    assert access_request(secured.app, "GET", user_root + "-roles", headers=headers) == (
        200,
        [role],
    )
    assert access_request(secured.app, "GET", user_root + "-role-assignments", headers=headers) == (
        200,
        [assignment],
    )
    assert (
        access_request(
            secured.app, "PATCH", role_path + "/lifecycle", {"status": "disabled"}, headers
        )[0]
        == 200
    )
    assert (
        access_request(
            secured.app,
            "POST",
            role_path + "/assignments",
            {"platform_user_id": str(secured.admin_id)},
            headers,
        )[0]
        == 409
    )
    status, body = access_request(
        secured.app, "DELETE", role_path + f"/assignments/{assignment['id']}", headers=headers
    )
    assert status == 200 and cast(dict[str, object], body)["status"] == "disabled"
    assert access_request(secured.app, "DELETE", role_path, headers=headers)[0] == 409
    assert (
        access_request(
            secured.app, "GET", f"/v1/platform-users/{uuid4()}/{kind}-roles", headers=headers
        )[0]
        == 403
    )


@pg
def test_membership_list_filters_by_actual_owner_and_tree_list_by_actual_unit_scope(
    secured: SecuredHttp,
) -> None:
    organization = secured.organizations.create_organization(name="Scoped", code="scoped")
    root = secured.organizations.create_organization_unit(
        organization_id=organization.id, parent_id=None, name="Root", code="root", sort_order=0
    )
    left = secured.organizations.create_organization_unit(
        organization_id=organization.id, parent_id=root.id, name="Left", code="left", sort_order=0
    )
    right = secured.organizations.create_organization_unit(
        organization_id=organization.id, parent_id=root.id, name="Right", code="right", sort_order=1
    )
    membership = secured.organizations.add_membership(
        platform_user_id=secured.reader_id,
        organization_unit_id=left.id,
        membership_type="employee",
        is_primary=True,
    )
    secured.organizations.add_membership(
        platform_user_id=secured.admin_id,
        organization_unit_id=right.id,
        membership_type="employee",
        is_primary=True,
    )
    role = secured.roles.create_role(code="scope-reader", name="Scoped reader")
    secured.roles.assign_user(role.id, secured.reader_id)
    policies = (
        PermissionPolicy(
            uuid4(),
            role.id,
            PermissionDomain.PLATFORM,
            "read",
            "organization_membership",
            DecisionEffect.ALLOW,
            DataScope.SELF_OWNED,
        ),
        PermissionPolicy(
            uuid4(),
            role.id,
            PermissionDomain.PLATFORM,
            "read",
            "organization_unit",
            DecisionEffect.ALLOW,
            DataScope.ORGANIZATION_UNIT,
        ),
    )
    secured.store.replace_role_policies(
        PermissionDomain.PLATFORM, role.id, policies, expected_version=1, actor_id=secured.admin_id
    )
    headers = bearer("reader-token")
    status, rows = access_request(
        secured.app,
        "GET",
        f"/v1/platform-users/{secured.reader_id}/organization-memberships",
        headers=headers,
    )
    assert status == 200
    assert [row["id"] for row in cast(list[dict[str, object]], rows)] == [str(membership.id)]
    assert access_request(
        secured.app,
        "GET",
        f"/v1/platform-users/{secured.admin_id}/organization-memberships",
        headers=headers,
    ) == (200, [])
    status, rows = access_request(
        secured.app, "GET", f"/v1/organization-units/{root.id}/descendants", headers=headers
    )
    assert status == 200
    assert [row["id"] for row in cast(list[dict[str, object]], rows)] == [str(left.id)]
    assert (
        access_request(
            secured.app,
            "GET",
            f"/v1/platform-users/{uuid4()}/organization-memberships",
            headers=headers,
        )[0]
        == 403
    )


@pg
def test_malformed_and_cross_organization_target_selectors_fail_closed(
    secured: SecuredHttp,
) -> None:
    first = secured.organizations.create_organization(name="First", code="first")
    second = secured.organizations.create_organization(name="Second", code="second")
    foreign = secured.organizations.create_organization_unit(
        organization_id=second.id, parent_id=None, name="Foreign", code="foreign", sort_order=0
    )
    headers = bearer("admin-token")
    assert (
        access_request(
            secured.app,
            "POST",
            f"/v1/organizations/{first.id}/units",
            {"name": "Forbidden", "code": "forbidden", "parent_id": str(foreign.id)},
            headers,
        )[0]
        == 403
    )
    assert (
        access_request(
            secured.app,
            "POST",
            f"/v1/organizations/{first.id}/units",
            {"name": "Malformed", "code": "malformed", "parent_id": "not-a-uuid"},
            headers,
        )[0]
        == 403
    )
    assert (
        access_request(
            secured.app,
            "POST",
            "/v1/external-organization-bindings",
            {
                "source": "synthetic",
                "external_id": "both",
                "organization_id": str(first.id),
                "organization_unit_id": str(foreign.id),
            },
            headers,
        )[0]
        == 403
    )


@pg
def test_account_identity_admin_unavailable_passes_through(secured: SecuredHttp) -> None:
    user_id = str(secured.admin_id)
    cases = [
        ("POST", "/v1/people", {}),
        ("GET", f"/v1/platform-users/{user_id}/account", None),
        ("PUT", f"/v1/platform-users/{user_id}/account/password", {"password": "x"}),
        ("PUT", f"/v1/platform-users/{user_id}/account/status", {"enabled": False}),
        ("POST", f"/v1/platform-users/{user_id}/account/link", {"username": "x"}),
    ]
    for method, path, payload in cases:
        app = AccessMiddleware(
            _canned_app(503, b'{"code":"identity_admin_unavailable"}'), secured.access
        )
        status, headers, body = raw_access_request(
            app, method, path, payload, bearer("admin-token")
        )
        assert status == 503
        assert json.loads(body) == {"code": "identity_admin_unavailable"}
        assert b"detail" not in body
        header_map = {key.lower(): value for key, value in headers}
        assert header_map.get(b"cache-control") == b"no-store"
        assert header_map.get(b"pragma") == b"no-cache"


@pg
@pytest.mark.parametrize(
    "status,payload",
    [
        (503, b'{"code":"other_unavailable"}'),
        (503, b'{"code":"identity_admin_unavailable","detail":"leak"}'),
        (503, b"not-json"),
        (500, b'{"code":"identity_admin_unavailable"}'),
        (502, b'{"code":"identity_admin_unavailable"}'),
    ],
)
def test_account_other_5xx_still_rewritten(
    secured: SecuredHttp, status: int, payload: bytes
) -> None:
    app = AccessMiddleware(_canned_app(status, payload), secured.access)
    result, body = access_request(app, "POST", "/v1/people", {}, bearer("admin-token"))
    assert result == 503
    assert body == {"code": "access_unavailable"}


@pg
def test_non_account_identity_admin_unavailable_still_rewritten(
    secured: SecuredHttp,
) -> None:
    app = AccessMiddleware(
        _canned_app(503, b'{"code":"identity_admin_unavailable"}'), secured.access
    )
    result, body = access_request(
        app, "GET", "/v1/platform-roles", None, bearer("admin-token")
    )
    assert result == 503
    assert isinstance(body, dict) and body.get("code") == "access_unavailable"


def test_identity_admin_unavailable_passthrough_predicate() -> None:
    user = "00000000-0000-0000-0000-000000000000"
    for path in (
        "/v1/people",
        f"/v1/platform-users/{user}/account",
        f"/v1/platform-users/{user}/account/password",
        f"/v1/platform-users/{user}/account/status",
        f"/v1/platform-users/{user}/account/link",
    ):
        assert _account_path(path)
    for path in (
        "/v1/platform-roles",
        "/v1/platform-users",
        f"/v1/platform-users/{user}",
        f"/v1/platform-users/{user}/account/extra",
        f"/v1/platform-users/{user}/accounts",
    ):
        assert not _account_path(path)
    body = b'{"code":"identity_admin_unavailable"}'
    assert _identity_admin_unavailable("/v1/people", 503, body)
    assert _identity_admin_unavailable(f"/v1/platform-users/{user}/account/status", 503, body)
    assert not _identity_admin_unavailable("/v1/platform-roles", 503, body)
    assert not _identity_admin_unavailable("/v1/people", 500, body)
    assert not _identity_admin_unavailable(
        "/v1/people", 503, b'{"code":"identity_admin_unavailable","detail":"x"}'
    )
    assert not _identity_admin_unavailable("/v1/people", 503, b"not-json")
    assert not _identity_admin_unavailable("/v1/people", 503, b"")
