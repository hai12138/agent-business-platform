from typing import cast
from uuid import uuid4

import pytest
from test_identity_api import request

from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.identity.in_memory import InMemoryIdentityRepository
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.main import create_app
from agent_platform_api.role.in_memory import (
    InMemoryBusinessRoleRepository,
    InMemoryPlatformRoleRepository,
)
from agent_platform_api.role.service import BusinessRoleService, PlatformRoleService


@pytest.mark.parametrize("kind", ["platform", "business"])
def test_role_http_catalog_assignment_and_lifecycle_contract(kind: str) -> None:
    identities = InMemoryIdentityRepository()
    app = create_app(
        identity_service=IdentityService(identities),
        platform_role_service=PlatformRoleService(InMemoryPlatformRoleRepository(identities)),
        business_role_service=BusinessRoleService(InMemoryBusinessRoleRepository(identities)),
    )
    user = IdentityService(identities).create_platform_user()
    root = f"/v1/{kind}-roles"
    status, body = request(app, "POST", root, {"code": "support", "name": "Support"})
    assert status == 201
    role = cast(dict[str, object], body)
    role_id = cast(str, role["id"])
    assert role["role_kind"] == kind
    assert request(app, "GET", root) == (200, [role])
    assert request(app, "GET", f"{root}/{role_id}") == (200, role)
    assert request(app, "POST", root, {"code": "support", "name": "Other"})[0] == 409
    assert request(app, "POST", root, {"code": "new", "name": "New", "permissions": []})[0] == 422
    status, body = request(
        app,
        "POST",
        f"{root}/{role_id}/assignments",
        {"platform_user_id": str(user.id)},
    )
    assert status == 201
    assignment = cast(dict[str, object], body)
    assignment_id = cast(str, assignment["id"])
    assert assignment["role_kind"] == kind
    user_root = f"/v1/platform-users/{user.id}/{kind}-roles"
    assert request(app, "GET", user_root) == (200, [role])
    assert request(app, "GET", f"{root}/{role_id}/assignments") == (200, [assignment])
    assert request(app, "PATCH", f"{root}/{role_id}/lifecycle", {"status": "disabled"})[0] == 200
    assert request(app, "DELETE", f"{root}/{role_id}")[0] == 409
    status, revoked = request(app, "DELETE", f"{root}/{role_id}/assignments/{assignment_id}")
    assert status == 200
    assert cast(dict[str, object], revoked)["status"] == "disabled"
    assert request(app, "GET", user_root) == (200, [])
    assert request(app, "GET", f"/v1/platform-users/{user.id}/{kind}-role-assignments") == (
        200,
        [revoked],
    )
    assert f"/v1/{kind}-roles/{{role_id}}/assignments" in app.openapi()["paths"]
    delete_contract = app.openapi()["paths"][f"/v1/{kind}-roles/{{role_id}}"]["delete"]
    assert "409" in delete_contract["responses"]
    assert "204" not in delete_contract["responses"]


def test_role_api_unconfigured_is_unavailable_without_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("PLATFORM_DATABASE_URL", raising=False)
    app = create_app()
    assert request(app, "GET", "/v1/platform-roles")[0] == 503
    assert request(app, "GET", "/v1/business-roles")[0] == 503


@pytest.mark.parametrize("kind", ["platform", "business"])
def test_role_http_rejects_ineligible_targets_and_foreign_catalog_ids(kind: str) -> None:
    repository = InMemoryIdentityRepository()
    identities = IdentityService(repository)
    platform = PlatformRoleService(InMemoryPlatformRoleRepository(repository))
    business = BusinessRoleService(InMemoryBusinessRoleRepository(repository))
    app = create_app(
        identities,
        platform_role_service=platform,
        business_role_service=business,
    )
    roles = platform if kind == "platform" else business
    foreign = business if kind == "platform" else platform
    user = identities.create_platform_user()
    machine = identities.create_service_identity(name="machine")
    role = roles.create_role(code="local", name="Local")
    other = foreign.create_role(code="local", name="Local")
    root = f"/v1/{kind}-roles/{role.id}"
    assert request(app, "GET", f"/v1/{kind}-roles/{other.id}")[0] == 404
    assert request(app, "GET", f"/v1/{kind}-roles/{uuid4()}")[0] == 404
    assert request(app, "DELETE", root)[0] == 409
    identities.set_platform_user_status(user.id, LifecycleStatus.DISABLED)
    assert request(app, "POST", f"{root}/assignments", {"platform_user_id": str(user.id)})[0] == 403
    assert (
        request(app, "POST", f"{root}/assignments", {"platform_user_id": str(machine.id)})[0] == 404
    )
    identities.set_platform_user_status(user.id, LifecycleStatus.ENABLED)
    assert request(app, "PATCH", f"{root}/lifecycle", {"status": "unknown"})[0] == 422
    assert request(app, "PATCH", f"{root}/lifecycle", {"status": "disabled"})[0] == 200
    assert request(app, "POST", f"{root}/assignments", {"platform_user_id": str(user.id)})[0] == 409
    assert request(app, "GET", f"{root}/assignments") == (200, [])
    assert request(app, "POST", f"{root}/assignments", {"subject": "external-sub"})[0] == 422
    assert request(app, "POST", "/v1/permission-decisions", {})[0] == 404
