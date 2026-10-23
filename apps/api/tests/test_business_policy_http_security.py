from dataclasses import replace
from uuid import uuid4

import psycopg
import pytest
from business_policy_fixtures import ISSUER, replace_grants, secured_policy  # noqa: F401
from test_business_policy_authorized_replay import facts
from test_business_policy_http import ROOT, composed
from test_business_policy_schema import BUSINESS, OTHER, POLICY, USER
from test_security_directory_http import response

from agent_platform_api.authentication import AuthenticatedExternalIdentity
from agent_platform_api.authorization.api import router as access_router
from agent_platform_api.authorization.domain import DecisionEffect, SubjectKind
from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.persistence.access_machine import PostgresMachineDirectory
from agent_platform_api.role.domain import RoleStatus

pytestmark = pytest.mark.integration


def paths(root=ROOT, identity=POLICY):
    return [root, f"{root}/{identity}", f"{root}/{identity}/versions",
            f"{root}/{identity}/versions/1", f"{root}/{identity}/impact",
            f"{root}/commands/{identity}"]


def error(result, status, code):
    actual, data, headers = result
    assert actual == status and set(data) == {"detail"}
    assert set(data["detail"]) == {"code", "message"} and data["detail"]["code"] == code
    assert headers[b"cache-control"] == b"no-store" and headers[b"pragma"] == b"no-cache"
    assert "private-failure-detail" not in str(data) and str(BUSINESS) not in str(data)
    if status == 401:
        assert headers[b"www-authenticate"] == b"Bearer"
    return data


@pytest.mark.parametrize("change", ["management", "business", "deny", "human", "binding",
                                   "assignment", "role"])
def test_every_route_rechecks_current_authority(secured_policy, change):  # noqa: F811
    f = secured_policy
    if change in ("management", "business", "deny"):
        kind = "business_definition" if change == "business" else "business_policy_management"
        grant = next(p for p in f.grants if p.resource_type == kind and p.action == "read")
        replace_grants(f, (*f.grants, replace(grant, effect=DecisionEffect.DENY))
            if change == "deny" else [p for p in f.grants if p != grant])
    elif change == "human":
        f.identities.set_platform_user_status(USER, LifecycleStatus.DISABLED)
    elif change == "binding":
        f.identities.unbind_identity(f.bindings["writer"].id)
    elif change == "assignment":
        f.roles.revoke_assignment(f.role.id, f.assignment.id)
    else:
        f.roles.set_role_status(f.role.id, RoleStatus.DISABLED)
    before, app = facts(f), composed(f)
    status = 401 if change in ("human", "binding") else 403
    for path in paths():
        error(response(app, path, token="writer"), status,
              "authentication_required" if status == 401 else "policy_access_denied")
    assert facts(f) == before


def test_real_bound_service_denied_before_invalid_input(secured_policy, monkeypatch):  # noqa: F811
    f = secured_policy
    machine = f.identities.create_service_identity(name="（虚构）策略服务身份")
    PostgresMachineDirectory(f.pg.dsn).bind(machine.id, ISSUER, "machine", f.admin.id)
    original = f.access.verifier.verify
    monkeypatch.setattr(f.access.verifier, "verify", lambda token:
        AuthenticatedExternalIdentity(ISSUER, "machine") if token == "machine" else original(token))
    with f.access.authenticated("machine") as subject:
        assert subject.id == machine.id and subject.kind is SubjectKind.SERVICE
    before, app = facts(f), composed(f)
    for path in [*paths(), ROOT + "/invalid/versions/true?actor=hidden"]:
        error(response(app, path, token="machine"), 403, "policy_access_denied")
    assert facts(f) == before and f.store.list_audits()[-1].decision == DecisionEffect.DENY


def test_parent_authority_precedes_safe_child_absence(secured_policy):  # noqa: F811
    f, other = secured_policy, ROOT.replace(str(BUSINESS), str(OTHER))
    with psycopg.connect(f.pg.dsn) as c:
        c.execute("INSERT INTO platform_business.businesses(id,owner_id) VALUES (%s,%s)",
                  (OTHER, f.other.id))
    app = composed(f)
    for path in paths(other):
        error(response(app, path, token="writer"), 403, "policy_access_denied")
    replace_grants(f, [replace(p, resource_ids=(BUSINESS, OTHER)) if p.resource_type in (
        "business_definition", "business_policy_management") else p for p in f.grants])
    before = facts(f)
    for wrong, absent in zip(paths(other)[1:], paths(identity=uuid4())[1:], strict=True):
        a = error(response(app, wrong, token="writer"), 404, "policy_not_found")
        assert a == error(response(app, absent, token="writer"), 404, "policy_not_found")
    assert response(app, other, token="writer")[1]["items"] == [] and facts(f) == before


def test_closed_inputs_authentication_and_existing_route_behavior(secured_policy):  # noqa: F811
    f, app = secured_policy, composed(secured_policy)
    invalid = [ROOT + "?" + q for q in ("actor=hidden", "limit=0", "limit=101", "limit=true",
        "limit=1.0", "limit=1&limit=2", "offset=-1", "offset=1.0", "query=" + "x" * 161)]
    invalid += [f"{ROOT}/{POLICY}/versions/{v}" for v in ("0", "-1", "true", "1.0", "latest")]
    invalid += [ROOT + "/invalid", ROOT.replace(str(BUSINESS), "invalid"),
                f"{ROOT}/{POLICY}?query=hidden", f"{ROOT}/{POLICY}/impact?query=hidden"]
    before = facts(f)
    for path in invalid:
        error(response(app, path, token="writer"), 422, "policy_request_invalid")
        for token in (None, "invalid"):
            error(response(app, path, token=token), 401, "authentication_required")
    error(response(app, ROOT, token="writer", request_body=b'{"actor":"hidden"}'),
          422, "policy_request_invalid")
    for method in ("POST", "PUT", "PATCH", "DELETE"):
        async def changed(scope, receive, send, method=method):
            await app({**scope, "method": method}, receive, send)
        error(response(changed, ROOT, token="writer"), 422 if method == "POST" else 403,
              "policy_request_invalid" if method == "POST" else "policy_access_denied")
    async def mounted(scope, receive, send):
        await app({**scope, "root_path": "/mounted"}, receive, send)
    assert response(mounted, "/mounted" + ROOT, token="writer")[0] == 200
    app.include_router(access_router)
    status, body, headers = response(app, "/v1/access/session", token=None)
    assert status == 401 and body["code"] == "authentication_required"
    assert headers[b"www-authenticate"] == b"Bearer" and isinstance(body["detail"], str)
    assert facts(f) == before
