from dataclasses import replace
from uuid import UUID, uuid4

import pytest
from business_fixtures import structurally_ready_blueprint
from modeling_catalog_http_fixtures import scenario

from agent_platform_api.authorization.domain import DataScope, DecisionEffect
from agent_platform_api.business.version import snapshot_hash


@pytest.fixture
def case(monkeypatch):
    return scenario(monkeypatch)


def setup_business(case, *, field_reference=False):
    blueprint = structurally_ready_blueprint().model_dump(mode="json")
    policy, = case.egress.policies.return_value
    if field_reference:
        blueprint["fields"][0]["egress_policy"] = {"resource_id": str(policy.id), "version": "1"}
    status, business = case.request("POST", "/v1/businesses", {"blueprint": blueprint})
    assert status == 201, business
    base = "/v1/businesses/" + business["id"]
    status, proposal = case.request("POST", base + "/proposals", {
        "expected_revision": 1, "interview": {"statement": "Explicit requirements", "operations": [
            {"kind": "detect_need", "value": {"kind": kind, "description": kind}}
            for kind in ("model", "data_egress_policy")
        ]},
    })
    assert status == 201, proposal
    status, business = case.request("POST", base + "/proposals/" + proposal["id"] + "/confirm",
                                    {"expected_revision": 1})
    assert status == 200, business
    assert all(r["confirmed"] for r in business["blueprint"]["requirements"])
    return base, business


def bind_all(case, base, business):
    for need in business["blueprint"]["requirements"]:
        status, found = case.request("GET", base + "/resources/" + need["kind"])
        assert status == 200 and len(found["candidates"]) == 1, found
        selected = found["candidates"][0]
        status, business = case.request("POST", base + "/bindings", {
            "expected_revision": business["revision"], "requirement_id": need["id"],
            "resource_id": selected["id"], "version": selected["version"],
        })
        assert status == 200, business
    return business


def test_http_bind_readiness_freeze_and_revocation_preserve_history(case):
    base, business = setup_business(case, field_reference=True)
    before = case.request("GET", base + "/revisions")[1]
    assert case.request("GET", base + "/resources/model")[0] == 200
    assert case.request("GET", base + "/revisions")[1] == before
    business = bind_all(case, base, business)
    status, ready = case.request("GET", base + "/readiness")
    assert status == 200 and ready["test_ready"] and not ready["production_ready"], ready
    status, frozen = case.request("POST", base + "/versions",
                                  {"expected_revision": business["revision"]})
    assert status == 201 and frozen["integrity_hash"] == snapshot_hash(frozen), frozen
    assert len(case.request("GET", base + "/revisions")[1]) == 4
    assert {b["reference"]["version"] for b in frozen["blueprint"]["bindings"]} == {"1"}
    case.security.policies = tuple(
        p for p in case.security.policies if p.resource_type != "model_registry")
    case.security.version += 1
    assert not case.request("GET", base + "/readiness")[1]["test_ready"]
    assert case.request("POST", base + "/versions", {"expected_revision": 4})[0] == 422
    assert case.request("GET", base + "/versions")[1] == [frozen]


@pytest.mark.parametrize("kind", ["model", "data_egress_policy"])
def test_target_deny_explicit_scope_stale_draft_and_version_never_write(case, kind):
    base, business = setup_business(case)
    need = next(r for r in business["blueprint"]["requirements"] if r["kind"] == kind)
    selected = case.request("GET", base + "/resources/" + kind)[1]["candidates"][0]
    payload = dict(expected_revision=2, requirement_id=need["id"],
                   resource_id=selected["id"], version="1")
    before = case.request("GET", base + "/revisions")[1]
    assert case.request("POST", base + "/bindings", {**payload, "expected_revision": 1})[0] == 409
    assert case.request("POST", base + "/bindings", {**payload, "version": "01"})[0] == 422
    target = "model_registry" if kind == "model" else kind
    original = case.security.policies
    for effect, ids, visible in [(DecisionEffect.ALLOW, (uuid4(),), False),
                                 (DecisionEffect.ALLOW, (UUID(selected["id"]),), True),
                                 (DecisionEffect.DENY, (UUID(selected["id"]),), False)]:
        case.security.policies = tuple(replace(p, scope=DataScope.EXPLICIT_RESOURCES,
            resource_ids=ids, effect=effect) if p.resource_type == target else p for p in original)
        case.security.version += 1
        assert bool(case.request("GET", base + "/resources/" + kind)[1]["candidates"]) == visible
        if not visible:
            assert case.request("POST", base + "/bindings", payload)[0] == 422
    case.security.policies = original
    case.security.version += 1
    if kind == "model":
        case.models.get.return_value = case.models.get.return_value.model_copy(
            update={"revision": 2, "selected_revision": 2})
    else:
        case.egress.policies.return_value = (case.egress.policies.return_value[0].model_copy(
            update={"revision": 2}),)
    assert case.request("POST", base + "/bindings", payload)[0] == 422
    assert case.request("GET", base + "/revisions")[1] == before
    assert case.request("GET", base)[1]["blueprint"]["bindings"] == []


def test_direct_field_egress_and_analyst_business_scope(case):
    status, conversation = case.request("POST", "/v1/analyst-conversations", {
        "name": "Owned", "goal": "Bind metadata", "channel": "web", "idempotency_key": "start",
    })
    assert status == 201, conversation
    policy = case.egress.policies.return_value[0].model_copy(update={
        "scope": "business", "business_id": UUID(conversation["business_id"]),
    })
    case.egress.policies.return_value = (policy,)
    path = "/v1/analyst-conversations/" + conversation["id"] + "/resources/data_egress_policy"
    assert len(case.request("GET", path)[1]["candidates"]) == 1
    case.egress.policies.return_value = (policy.model_copy(update={"business_id": uuid4()}),)
    assert case.request("GET", path)[1]["candidates"] == []
    stored = case.state.data["conversations"][UUID(conversation["id"])]
    case.state.data["conversations"][stored.id] = stored.model_copy(update={"owner_id": uuid4()})
    assert case.request("GET", path)[0] == 403
    case.egress.policies.return_value = (
        policy.model_copy(update={"scope": "platform", "business_id": None}),)
    base, business = setup_business(case, field_reference=True)
    business = bind_all(case, base, business)
    assert case.request("GET", base + "/readiness")[1]["test_ready"]
    case.egress.policies.return_value = (policy.model_copy(update={"enabled": False}),)
    ready = case.request("GET", base + "/readiness")[1]
    assert not ready["test_ready"] and any("egress" in str(f) for f in ready["facts"])
    assert case.request("POST", base + "/versions",
                        {"expected_revision": business["revision"]})[0] == 422
    assert case.repository.frozen == []
