import json
from uuid import uuid4

import pytest
from business_policy_fixtures import ISSUER, secured_policy  # noqa: F401
from test_business_policy_application import create_request
from test_business_policy_authorized_replay import facts
from test_business_policy_http import ROOT, composed
from test_business_policy_http_security import error
from test_business_policy_schema import USER
from test_security_directory_http import response

from agent_platform_api.authentication import AuthenticatedExternalIdentity
from agent_platform_api.business.policy_write_api import router
from agent_platform_api.persistence.access_machine import PostgresMachineDirectory

pytestmark = pytest.mark.integration


def write_app(f):
    app = composed(f)
    app.state.business_policy_application = f.service
    app.include_router(router)
    return app


def post(app, path, body, token="writer"):
    async def changed(scope, receive, send):
        await app({**scope, "method": "POST", "headers": [*scope["headers"],
            (b"content-type", b"application/json")]}, receive, send)
    raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    return response(changed, path, token=token, request_body=raw)


def test_four_commands_and_original_receipt_replays(secured_policy):  # noqa: F811
    f, app = secured_policy, write_app(secured_policy)
    body = create_request(f).model_dump(mode="json", exclude_none=True)
    first = post(app, ROOT, body)
    assert first[0] == 201 and first[1]["actor_id"] == str(USER)
    target = first[1]["policy_id"]
    assert not first[1]["enabled"] and first[1]["head_etag"] == 1 and len(first[1]) == 9
    commands = [(ROOT, body, first)]
    for suffix, version, enabled in (
        ("enable", 1, True), ("revisions", 2, True), ("disable", 2, False)
    ):
        etag = len(commands)
        request = {"expected_etag": etag, "idempotency_key": str(uuid4()),
                   **({"definition": body["definition"]} if suffix == "revisions"
                      else {"confirmed": True})}
        path = f"{ROOT}/{target}/{suffix}"
        result = post(app, path, request)
        assert result[0] == 200 and result[1]["head_etag"] == etag + 1
        assert result[1]["definition_version"] == version and result[1]["enabled"] is enabled
        assert result[2][b"cache-control"] == b"no-store"
        commands.append((path, request, result))
    before = facts(f)
    for path, request, result in commands:
        assert post(app, path, request) == result
        readback = response(app, ROOT + "/commands/" + request["idempotency_key"], token="writer")
        assert readback[1] == result[1]
        changed = {**request, "expected_etag": request["expected_etag"] + 10}
        if path != ROOT:
            error(post(app, path, changed), 409, "policy_idempotency_conflict")
    assert facts(f) == before
    historic = response(app, f"{ROOT}/{target}/versions/1", token="writer")[1]
    assert historic["selected"]["definition"] == body["definition"]
    schema = app.openapi()["paths"]["/v1/businesses/{business_id}/permission-policies"]
    assert schema["post"]["requestBody"]["required"]


def test_closed_dtos_and_queries_have_no_domain_effects(secured_policy):  # noqa: F811
    f, app = secured_policy, write_app(secured_policy)
    body = create_request(f).model_dump(mode="json", exclude_none=True)
    before = facts(f)
    invalid = [{**body, key: "private-failure-detail"} for key in (
        "actor_id", "actor", "roles", "owner", "authority_version", "trace_id",
        "environment", "enabled")]
    invalid += [{**body, "expected_etag": value} for value in (True, False, 0.0, "0", -1, 1)]
    invalid += [{**body, "definition": {**body["definition"], "roles": []}}, b'{', b'null', b'[]']
    for request in invalid:
        error(post(app, ROOT, request), 422, "policy_request_invalid")
    for suffix in ("?actor=hidden", "?x=1&x=2"):
        error(post(app, ROOT + suffix, body), 422, "policy_request_invalid")
    for token in (None, "invalid"):
        error(post(app, ROOT, b'{', token), 401, "authentication_required")
    del app.state.business_policy_application
    error(post(app, ROOT, body), 503, "policy_store_unavailable")
    assert facts(f) == before


def test_service_rejected_before_json_parse(secured_policy, monkeypatch):  # noqa: F811
    f, app = secured_policy, write_app(secured_policy)
    machine = f.identities.create_service_identity(name="（虚构）策略命令服务")
    PostgresMachineDirectory(f.pg.dsn).bind(machine.id, ISSUER, "machine", f.admin.id)
    original = f.access.verifier.verify
    monkeypatch.setattr(f.access.verifier, "verify", lambda token:
        AuthenticatedExternalIdentity(ISSUER, "machine") if token == "machine" else original(token))
    before = facts(f)
    paths = [ROOT, *[ROOT + "/invalid/" + s for s in ("revisions", "enable", "disable")]]
    for path in paths:
        error(post(app, path, b'{', "machine"), 403, "policy_access_denied")
    assert facts(f) == before and f.store.list_audits()[-1].decision.value == "deny"


def test_all_four_conflicts_return_safe_409_without_effects(secured_policy):  # noqa: F811
    f, app = secured_policy, write_app(secured_policy)
    body = create_request(f).model_dump(mode="json", exclude_none=True)
    target = post(app, ROOT, body)[1]["policy_id"]
    before = facts(f)
    revise = {**body, "idempotency_key": str(uuid4()), "expected_etag": 99}
    error(post(app, f"{ROOT}/{target}/revisions", revise), 409, "policy_etag_conflict")
    state = {"idempotency_key": str(uuid4()), "expected_etag": 1, "confirmed": True}
    error(post(app, f"{ROOT}/{target}/disable", state), 409, "policy_state_conflict")
    stale = json.loads(json.dumps(body))
    stale["idempotency_key"] = str(uuid4())
    stale["definition"]["any_of_roles"][0]["version"] = "stale"
    error(post(app, ROOT, stale), 409, "policy_dependency_unavailable")
    changed = {**body, "definition": {**body["definition"], "name": "（虚构）不同请求"}}
    error(post(app, ROOT, changed), 409, "policy_idempotency_conflict")
    assert facts(f) == before
