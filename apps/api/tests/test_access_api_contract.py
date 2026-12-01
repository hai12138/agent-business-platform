from uuid import uuid4

import pytest
from fastapi import FastAPI
from pydantic import ValidationError
from test_identity_api import request

from agent_platform_api.authentication import AuthenticationError, KeycloakIntrospectionVerifier
from agent_platform_api.authorization.api import (
    DecisionRequest,
    PolicyReplacementRequest,
    PolicyResponse,
    PolicyWrite,
    SessionResponse,
    router,
)
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import DataScope, DecisionEffect, PermissionDomain
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_repository import PostgresAccessRepository


def test_decision_request_accepts_resource_selector_but_rejects_caller_security_facts() -> None:
    resource_id = uuid4()
    selector = {"action": "read", "resource_type": "platform_user", "resource_id": resource_id}
    assert DecisionRequest.model_validate(selector).resource_id == resource_id
    for field, value in (
        ("actor_id", str(uuid4())),
        ("subject", "keycloak-sub"),
        ("platform_roles", [str(uuid4())]),
        ("environment", "production"),
        ("owner", str(uuid4())),
        ("jwt", "unverified-claims"),
    ):
        with pytest.raises(ValidationError):
            DecisionRequest.model_validate({**selector, field: value})


def test_policy_write_uses_path_role_and_new_revision_ids_not_caller_controlled_ids() -> None:
    role_id = uuid4()
    policy = PolicyWrite.model_validate(
        {"action": "read", "resource_type": "platform_user", "effect": "allow", "scope": "all"}
    )
    first = policy.to_policy(PermissionDomain.PLATFORM, role_id)
    second = policy.to_policy(PermissionDomain.PLATFORM, role_id)

    assert first.id != second.id
    assert first.role_id == role_id and first.domain is PermissionDomain.PLATFORM
    assert first.effect is DecisionEffect.ALLOW and first.scope is DataScope.ALL
    assert first.environment == "default" and first.enabled
    assert first.resource_ids == ()
    for field, value in (
        ("id", str(uuid4())),
        ("role_id", str(uuid4())),
        ("domain", "business"),
        ("enabled", False),
        ("casbin_policy", "untrusted-policy-text"),
    ):
        with pytest.raises(ValidationError):
            PolicyWrite.model_validate({**policy.model_dump(), field: value})


def test_policy_replacement_requires_nonnegative_integer_expected_version() -> None:
    assert (
        PolicyReplacementRequest.model_validate({"expected_version": 0, "policies": []}).policies
        == ()
    )
    for version in (-1, True, "1", None):
        with pytest.raises(ValidationError):
            PolicyReplacementRequest.model_validate({"expected_version": version, "policies": []})
    with pytest.raises(ValidationError):
        PolicyReplacementRequest.model_validate({"policies": []})


def test_policy_response_omits_internal_enabled_flag() -> None:
    policy = PolicyWrite.model_validate(
        {"action": "read", "resource_type": "platform_user", "effect": "allow"}
    ).to_policy(PermissionDomain.PLATFORM, uuid4())
    response = PolicyResponse.model_validate(policy).model_dump(mode="json")
    assert response["id"] == str(policy.id)
    assert response["role_id"] == str(policy.role_id) and response["domain"] == "platform"
    assert "enabled" not in response


def test_access_api_schema_exposes_strict_contracts_and_no_bootstrap_endpoint() -> None:
    app = FastAPI()
    app.include_router(router)
    schema = app.openapi()
    paths = schema["paths"]
    assert set(paths) == {
        "/v1/access/session",
        "/v1/access/decisions",
        "/v1/access/catalog",
        "/v1/access/role-policies/{role_kind}/{role_id}",
        "/v1/platform-users",
        "/v1/platform-users/{platform_user_id}",
    }
    assert set(paths["/v1/access/role-policies/{role_kind}/{role_id}"]) == {"get", "put"}
    models = schema["components"]["schemas"]
    assert models["DecisionRequest"]["additionalProperties"] is False
    assert set(models["DecisionRequest"]["properties"]) == {
        "action",
        "resource_type",
        "resource_id",
    }
    assert models["PolicyReplacementRequest"]["additionalProperties"] is False
    assert models["PolicyWrite"]["additionalProperties"] is False
    assert "profile" not in models["PlatformUserResponse"]["properties"]


@pytest.mark.parametrize(
    "path",
    ["/v1/access/session", "/v1/access/catalog", "/v1/platform-users"],
)
def test_access_routes_without_application_fail_closed_without_preview_fallback(path: str) -> None:
    app = FastAPI()
    app.include_router(router)
    assert request(app, "GET", path)[0] == 503


def test_session_response_is_only_stable_subject_and_current_policy_version() -> None:
    body = SessionResponse.model_validate(
        {"subject_id": uuid4(), "subject_type": "human", "policy_version": 1}
    ).model_dump(mode="json")
    assert set(body) == {
        "subject_id",
        "subject_type",
        "policy_version",
        "tenants",
        "all_tenants",
        "selected_tenant_id",
    }
    assert body["tenants"] is None and body["all_tenants"] is None
    with pytest.raises(ValidationError):
        SessionResponse.model_validate({**body, "refresh_token": "forbidden"})


@pytest.mark.parametrize("operation", ["catalog", "session", "replace_policy", "users"])
def test_configured_application_without_verified_request_context_cannot_access_routes(
    operation: str,
) -> None:
    # Real production objects; no authentication/service/repository collaborator is mocked.
    # An invalid DSN cannot connect even if the guard regresses, and no token is introspected.
    access = AccessApplication(
        PostgresAccessRepository("not-a-dsn"),
        PostgresPrincipalDirectory("not-a-dsn"),
        KeycloakIntrospectionVerifier(
            "https://issuer.example.test/realms/test", "api", "client", "synthetic-secret"
        ),
        AuthorizationService(CasbinAuthorizationEngine()),
    )
    app = FastAPI()
    app.state.access_application = access
    app.include_router(router)
    with pytest.raises(AuthenticationError):
        if operation == "replace_policy":
            request(
                app,
                "PUT",
                f"/v1/access/role-policies/platform/{uuid4()}",
                {"expected_version": 0, "policies": []},
            )
        else:
            path = "/v1/platform-users" if operation == "users" else f"/v1/access/{operation}"
            request(app, "GET", path)
