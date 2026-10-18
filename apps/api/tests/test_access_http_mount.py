import pytest
from fastapi import FastAPI, Request
from test_access_configuration import configure_synthetic_environment
from test_access_http import SecuredHttp, access_request, bearer
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_account_label_http import PATH, QUERY, call, composition_harness
from test_account_label_service import OTHER
from test_identity_api import request
from test_model_credentials_api import request as account_request
from test_security_directory_service import ACTOR

from agent_platform_api.authorization.configuration import build_access_application_from_environment
from agent_platform_api.authorization.http import AccessMiddleware
from agent_platform_api.identity.in_memory import InMemoryIdentityRepository
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.main import create_app


def test_mounted_versioned_api_never_bypasses_unconfigured_protection() -> None:
    identities = IdentityService(InMemoryIdentityRepository())
    protected = AccessMiddleware(create_app(identities), access=None)
    outer = FastAPI()
    outer.mount("/proxy", protected)

    assert request(protected, "POST", "/v1/platform-users")[0] == 503
    assert request(outer, "POST", "/proxy/v1/platform-users")[0] == 503


@pytest.mark.parametrize("prefix", ["/proxy", "/proxy/nested"])
def test_mounted_configured_api_still_requires_bearer_authentication(
    monkeypatch: pytest.MonkeyPatch, prefix: str
) -> None:
    configure_synthetic_environment(monkeypatch)
    access = build_access_application_from_environment()
    assert access is not None
    identities = IdentityService(InMemoryIdentityRepository())
    outer = FastAPI()
    outer.mount(prefix, create_app(identities, access_application=access))
    assert request(outer, "POST", prefix + "/v1/platform-users")[0] == 401


@pytest.mark.parametrize(
    ("root_path", "path"),
    [
        ("/proxy", "/proxy/v1/platform-users"),
        ("/proxy", "/v1/platform-users"),
        ("/v", "/v1/platform-users"),
        ("/", "/v1/platform-users"),
    ],
)
def test_configured_asgi_root_path_obeys_whole_segment_not_text_prefix(
    root_path: str, path: str
) -> None:
    app = create_app(IdentityService(InMemoryIdentityRepository()))
    app.root_path = root_path
    app.add_middleware(AccessMiddleware, access=None)
    assert request(app, "POST", path)[0] == 503


def test_public_mounted_route_keeps_original_scope_and_remains_public() -> None:
    inner = FastAPI()

    @inner.get("/public")
    def public_context(incoming: Request) -> dict[str, str]:
        return {"path": incoming.scope["path"], "root_path": incoming.scope["root_path"]}

    outer = FastAPI()
    outer.mount("/proxy", AccessMiddleware(inner, access=None))
    assert request(outer, "GET", "/proxy/public") == (
        200,
        {"path": "/proxy/public", "root_path": "/proxy"},
    )


@pytest.mark.integration
@pytest.mark.skipif(DSN is None, reason="isolated DB required")
def test_mounted_authenticated_routes_admit_real_app_relative_operations(
    secured: SecuredHttp,
) -> None:
    outer = FastAPI()
    outer.mount("/proxy", secured.app)
    payload = {"code": "mounted-role", "name": "Mounted role"}
    assert (
        access_request(outer, "POST", "/proxy/v1/platform-roles", payload, bearer("reader-token"))[
            0
        ]
        == 403
    )
    assert (
        access_request(outer, "POST", "/proxy/v1/platform-roles", payload, bearer("admin-token"))[0]
        == 201
    )
    assert (
        access_request(outer, "GET", "/proxy/v1/platform-roles", headers=bearer("admin-token"))[0]
        == 200
    )
    assert (
        access_request(outer, "GET", "/proxy/v1/access/session", headers=bearer("admin-token"))[0]
        == 200
    )
    assert (
        access_request(outer, "GET", "/proxy/v1/future-admin", headers=bearer("admin-token"))[0]
        == 403
    )


@pytest.mark.parametrize("prefix", ["/proxy", "/proxy/nested"])
def test_mounted_account_labels_use_the_real_factory_and_current_authority(
    monkeypatch: pytest.MonkeyPatch, prefix: str
) -> None:
    h = composition_harness(monkeypatch)
    app = create_app(access_application=h.facts.access, account_labels=h.service)
    outer = FastAPI()
    outer.mount(prefix, app)
    assert call(outer, path=prefix + PATH).status == 200
    result = account_request(outer, "GET", prefix + PATH, query=QUERY)
    assert result.status == 401 and result.body == {"code": "authentication_required"}
    assert result.headers[b"cache-control"] == b"no-store"
    assert result.headers[b"pragma"] == b"no-cache"
    assert call(outer, path=prefix + PATH, method="POST").status == 403
    assert call(outer, path=prefix + PATH + "/extra").status == 403
    assert call(outer, "machine", path=prefix + PATH).status == 403
    assert call(outer, path=prefix + PATH, query=QUERY + f"&user_id={OTHER}".encode()).status == 403
    assert len(h.source.calls) == len(h.reader.calls) == 1
    assert request(outer, "GET", prefix + "/health")[0] == 200


@pytest.mark.parametrize(
    "root_path,path",
    [("/proxy", "/proxy" + PATH), ("/proxy", PATH), ("/v", PATH), ("/", PATH)],
)
def test_account_labels_root_path_preserves_the_application_route(
    monkeypatch: pytest.MonkeyPatch, root_path: str, path: str
) -> None:
    h = composition_harness(monkeypatch)
    app = create_app(access_application=h.facts.access, account_labels=h.service)
    app.root_path = root_path
    assert call(app, path=path).status == 200
    assert h.source.calls == [ACTOR]
