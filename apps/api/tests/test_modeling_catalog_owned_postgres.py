"""Opt-in: K01_OWNED_POSTGRES=1. Never opens an inherited database target."""
import os
from dataclasses import replace
from uuid import UUID, uuid4

import psycopg
import pytest
from modeling_catalog_pg_fixtures import catalog_pg
from test_modeling_catalog_http import bind_all

from agent_platform_api.authorization.domain import DataScope, DecisionEffect
from agent_platform_api.business.version import snapshot_hash

pytestmark = [pytest.mark.integration, pytest.mark.skipif(
    os.environ.get("K01_OWNED_POSTGRES") != "1", reason="explicit owned PG opt-in required")]


def setup_business(case, policy):
    from business_fixtures import structurally_ready_blueprint

    blueprint = structurally_ready_blueprint().model_dump(mode="json")
    blueprint["fields"][0]["egress_policy"] = {"resource_id": str(policy.id), "version": "1"}
    status, row = case.request("POST", "/v1/businesses", {"blueprint": blueprint})
    assert status == 201, row
    base = "/v1/businesses/" + row["id"]
    status, proposal = case.request("POST", base + "/proposals", {"expected_revision": 1,
        "interview": {"statement": "Explicit catalog needs", "operations": [
            {"kind": "detect_need", "value": {"kind": kind, "description": kind}}
            for kind in ("model", "data_egress_policy")]}})
    assert status == 201, proposal
    status, row = case.request("POST", base + "/proposals/" + proposal["id"] + "/confirm",
                               {"expected_revision": 1})
    assert status == 200 and row["revision"] == 2, row
    return base, row


def retained(case, base):
    with psycopg.connect(case.dsn) as connection:
        events = connection.execute("SELECT a.id, a.operation, a.revision, o.event_type "
            "FROM platform_business.audit a JOIN platform_business.outbox o ON o.id=a.id "
            "WHERE a.business_id=%s ORDER BY a.id", (base.rsplit("/", 1)[1],)).fetchall()
    return (case.request("GET", base)[1], case.request("GET", base + "/revisions")[1], events)


def test_owned_governance_binding_history_and_current_authority(monkeypatch):
    with catalog_pg(monkeypatch) as case:
        model, policy = case.model(), case.policy(effect="deny")
        case.model(name="Excluded production", environment="PROD")
        disabled = case.model(name="Excluded disabled")
        case.app.state.model_governance.disable(disabled.id, 1, "Test disable", case.actor, uuid4())
        base, business = setup_business(case, policy)
        other = case.policy(scope="business", business_id=uuid4())
        inactive = case.policy(enabled=False)
        deployed = case.policy(scope="deployment", business_id=UUID(business["id"]),
                               deployment_id=uuid4())
        before = retained(case, base)
        for kind, selected_id in (("model", model.id), ("data_egress_policy", policy.id)):
            status, found = case.request("GET", base + "/resources/" + kind)
            assert status == 200 and [r["id"] for r in found["candidates"]] == [str(selected_id)]
            assert not any(key in str(found) for key in ("endpoint", "credential", "destinations"))
            need = next(r for r in business["blueprint"]["requirements"] if r["kind"] == kind)
            payload = dict(expected_revision=2, requirement_id=need["id"],
                           resource_id=str(selected_id), version="1")
            assert case.request("POST", base + "/bindings",
                {**payload, "expected_revision": 1})[0] == 409
            assert case.request("POST", base + "/bindings", {**payload, "version": "01"})[0] == 422
            resource = "model_registry" if kind == "model" else kind
            for effect, ids, visible in ((DecisionEffect.ALLOW, (uuid4(),), False),
                (DecisionEffect.ALLOW, (selected_id,), True),
                (DecisionEffect.DENY, (selected_id,), False)):
                case.grant(replace(p, effect=effect, scope=DataScope.EXPLICIT_RESOURCES,
                    resource_ids=ids) if p.resource_type == resource and p.action == "read" else p
                    for p in case.rules)
                rows = case.request("GET", base + "/resources/" + kind)[1]["candidates"]
                assert bool(rows) == visible
                if not visible:
                    assert case.request("POST", base + "/bindings", payload)[0] == 422
            case.grant(case.rules)
        assert retained(case, base) == before
        assert len({other.id, inactive.id, deployed.id, policy.id}) == 4
        business = bind_all(case, base, business)
        after = retained(case, base)
        assert business["revision"] == 4 and len(after[1]) == 4
        assert len(after[2]) == len(before[2]) + 2
        assert case.request("GET", base + "/readiness")[1]["test_ready"]
        status, frozen = case.request("POST", base + "/versions", {"expected_revision": 4})
        assert status == 201 and frozen["integrity_hash"] == snapshot_hash(frozen), frozen
        assert {b["reference"]["version"] for b in frozen["blueprint"]["bindings"]} == {"1"}
        historical = case.request("GET", base + "/versions")[1]
        case.grant(p for p in case.rules
                   if not (p.resource_type == "model_registry" and p.action == "read"))
        assert case.request("GET", base + "/resources/model")[1]["candidates"] == []
        assert not case.request("GET", base + "/readiness")[1]["test_ready"]
        assert case.request("POST", base + "/versions", {"expected_revision": 4})[0] == 422
        case.grant(case.rules)
        updated = case.app.state.model_governance.save(model.configuration, "New current revision",
            case.actor, uuid4(), identity=model.id, expected=1)
        assert updated.revision == 2
        candidate, = case.request("GET", base + "/resources/model")[1]["candidates"]
        assert candidate["version"] == "2"
        assert not case.request("GET", base + "/readiness")[1]["test_ready"]
        need = next(r for r in business["blueprint"]["requirements"] if r["kind"] == "model")
        before_failed = retained(case, base)
        assert case.request("POST", base + "/bindings", dict(expected_revision=4,
            requirement_id=need["id"], resource_id=str(model.id), version="1"))[0] == 422
        assert retained(case, base) == before_failed
        assert case.request("GET", base + "/versions")[1] == historical == [frozen]
        current_policy = policy.model_copy(update={"revision": 2, "enabled": False})
        status, result = case.request("PUT", "/v1/data-egress-policies/" + str(policy.id),
            {"expected_revision": 1, "policy": current_policy.model_dump(mode="json")})
        assert status == 200, result
        need = next(r for r in business["blueprint"]["requirements"]
                    if r["kind"] == "data_egress_policy")
        assert case.request("GET", base + "/resources/data_egress_policy")[1]["candidates"] == []
        assert case.request("POST", base + "/bindings", dict(expected_revision=4,
            requirement_id=need["id"], resource_id=str(policy.id), version="1"))[0] == 422
        own = case.policy(scope="business", business_id=UUID(business["id"]))
        assert [r["id"] for r in case.request("GET", base + "/resources/data_egress_policy")[1]
                ["candidates"]] == [str(own.id)]
        assert retained(case, base) == before_failed
        assert case.request("GET", base + "/versions")[1] == [frozen]
        repository = case.app.state.model_governance.repository
        assert repository.modeling_candidates("CATALOG") == (model.id,)
        assert repository.modeling_candidates("%'; DROP TABLE registry; --") == ()
        case.target.verify()
