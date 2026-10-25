"""A usable formal UI prerequisite, with zero seeded management mutations."""
import json

import pytest
from test_access_http import access_request, bearer

from tools.business_policy_ui_fixture import OwnedUiApplication, browser_fixture

pytestmark = pytest.mark.integration


def test_ui_prerequisites_are_readable_and_do_not_precreate_policy_or_reference(request):
    resources = []
    fixture = browser_fixture(resources)
    try:
        f = next(fixture)
        status, businesses = access_request(f.app, "GET", "/v1/businesses", headers=bearer("writer"))
        assert status == 200
        assert [b["id"] for b in businesses] == [str(f.business)]
        status, page = access_request(f.app, "GET", f"/v1/businesses/{f.business}/permission-policies",
                                      headers=bearer("writer"))
        assert status == 200
        assert page == {"items": [], "limit": 20, "offset": 0, "next_offset": None}
        draft = f.model.get(f.business)
        assert draft.blueprint.bindings == ()
        assert draft.blueprint.requirements[-1].confirmed is True
        assert draft.blueprint.capabilities[0].authorization_requirement.scope.value == "self_owned"
        assert resources[0]["id"] == f.pg.container_id
    finally:
        fixture.close()
        for resource in resources:
            request.node.user_properties.append(("owned_postgres", json.dumps(resource)))


def test_loopback_fixture_requires_per_run_ownership_before_forwarding():
    forwarded = []

    async def app(scope, receive, send):
        forwarded.append(scope["path"])
        await send({"type": "http.response.start", "status": 204, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    guarded = OwnedUiApplication(app, "test-run-capability", "business", "actor")
    for path in ("/__owned_policy_ui__", "/v1/businesses"):
        assert access_request(guarded, "GET", path)[0] == 403
    assert forwarded == []
    headers = [(b"x-owned-policy-ui", b"test-run-capability")]
    assert access_request(guarded, "GET", "/__owned_policy_ui__", headers=headers) == (
        200, {"owner": "test-run-capability", "business": "business", "actor": "actor"})
    assert access_request(guarded, "GET", "/v1/businesses", headers=headers)[0] == 204
    assert forwarded == ["/v1/businesses"]
