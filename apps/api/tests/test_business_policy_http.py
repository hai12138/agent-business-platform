import pytest
from business_policy_fixtures import secured_policy  # noqa: F401
from fastapi import FastAPI
from test_business_policy_application import create_request
from test_business_policy_authorized_replay import facts
from test_business_policy_schema import BUSINESS, POLICY
from test_security_directory_http import response

from agent_platform_api.authorization.http import AccessMiddleware
from agent_platform_api.business.policy_api import router
from agent_platform_api.business.policy_http import policy_error
from agent_platform_api.business.policy_reads import BusinessPolicyReads

pytestmark = pytest.mark.integration
ROOT = f"/v1/businesses/{BUSINESS}/permission-policies"


def composed(f):
    app = FastAPI()
    app.state.access_application = f.access
    app.state.business_policy_reads = BusinessPolicyReads(f.pg.dsn, f.access)
    app.include_router(router)
    app.add_middleware(AccessMiddleware, access=f.access)
    return app


def test_six_real_http_reads_closed_shapes_and_no_domain_effects(secured_policy):  # noqa: F811
    f, body = secured_policy, create_request(secured_policy)
    receipt = f.service.command("writer", BUSINESS, "create", body).receipt
    app, before = composed(f), facts(f)
    paths = [ROOT, f"{ROOT}/{POLICY}", f"{ROOT}/{POLICY}/versions",
             f"{ROOT}/{POLICY}/versions/1", f"{ROOT}/{POLICY}/impact",
             f"{ROOT}/commands/{body.idempotency_key}"]
    for path in paths:
        status, data, headers = response(app, path, token="writer")
        assert status == 200
        assert headers[b"cache-control"] == b"no-store" and headers[b"pragma"] == b"no-cache"
        assert b"application/json" in headers[b"content-type"]
        if "items" in data:
            assert data["next_offset"] is None and data["limit"] == 20 and data["offset"] == 0
            assert "total" not in data
        if "selected" in data:
            assert data["selected"]["version"] == 1 and not data["head"]["enabled"]
            assert "workflow_operation" not in data["selected"]["definition"]
        if "/commands/" in path:
            assert data == receipt.model_dump(mode="json") and len(data) == 9
    assert facts(f) == before


@pytest.mark.parametrize("status", [401, 403, 404, 422, 503])
def test_errors_are_static_closed_private_and_not_original_decisions(secured_policy, status):  # noqa: F811
    import json
    f, app = secured_policy, composed(secured_policy)
    before = facts(f)
    path = ROOT
    if status == 404:
        path += f"/{POLICY}/versions/99"
    if status == 422:
        path += "?actor=hidden-input"
    if status == 503:
        del app.state.business_policy_reads
    code, data, headers = response(app, path,
        token=None if status == 401 else "admin" if status == 403 else "writer")
    assert code == status and data == json.loads(policy_error(status).body)
    if status == 401:
        assert headers[b"www-authenticate"] == b"Bearer"
    assert headers[b"cache-control"] == b"no-store"
    assert facts(f) == before
