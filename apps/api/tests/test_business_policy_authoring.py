"""Explicit authoring through real HTTP/Access/PG; no production switch or runtime DB."""
from dataclasses import replace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from business_fixtures import structurally_ready_blueprint
from business_policy_fixtures import replace_grants, secured_policy  # noqa: F401
from test_access_http import access_request, bearer
from test_business_policy_application import create_request
from test_business_policy_authorized_replay import facts
from test_business_policy_composition import formal_app
from test_business_policy_schema import POLICY, ROLE, USER

from agent_platform_api.business.domain import Blueprint, ResourceKind
from agent_platform_api.business.errors import ModelingError
from agent_platform_api.business.policy_authoring import BusinessPolicyAuthoring
from agent_platform_api.business.policy_catalog import BusinessPolicyModelingCatalog
from agent_platform_api.business.policy_commands import RevisePolicy, SetPolicyState
from agent_platform_api.business.proposals import Interview
from agent_platform_api.business.service import ModelingService
from agent_platform_api.persistence.role_repository import PostgresBusinessRoleRepository
from agent_platform_api.role.domain import RoleStatus

pytestmark = pytest.mark.integration


@pytest.fixture
def authoring(secured_policy, monkeypatch):  # noqa: F811
    f = secured_policy
    f.app = formal_app(f, monkeypatch)
    original = f.app.state.modeling_service
    assert original.policy_authoring is None
    f.guard = BusinessPolicyAuthoring(BusinessPolicyModelingCatalog(
        original.resolver.catalog, f.pg.dsn, f.access))
    f.model = ModelingService(original.repository, catalog=original.resolver.catalog,
                              policy_authoring=f.guard)
    f.app.state.modeling_service = f.model  # Explicit test composition only.
    f.business = f.model.create(Blueprint.model_validate({
        **structurally_ready_blueprint("（虚构）策略建模").model_dump(),
        "schema_version": "4", "runtime_definition": {}}), actor_id=USER, trace_id=uuid4()).id
    f.grants = tuple(replace(p, resource_ids=(f.business,)) if p.resource_type in (
        "business_definition", "business_policy_management") else p for p in f.grants)
    grant = next(p for p in f.grants if p.resource_type == "business_definition")
    f.grants += tuple(replace(grant, id=uuid4(), action=a) for a in ("propose", "confirm", "bind"))
    replace_grants(f, f.grants)
    result = f.service.command("writer", f.business, "create", create_request(f))
    f.policy = result.receipt.policy_id
    f.service.command("writer", f.business, "enable", SetPolicyState(
        expected_etag=1, idempotency_key=uuid4(), confirmed=True), f.policy)
    f.cap = dict(id=str(uuid4()), version="1", name="（虚构）查询", kind="Query",
                 semantics="read", side_effects="none", intent="sync",
                 authorization=dict(resource_id=str(f.policy), version="1"))
    return f


def call(f, suffix, body, expected=200, method="POST"):
    status, value = access_request(f.app, method, f"/v1/businesses/{f.business}{suffix}",
                                   body, bearer("writer"))
    assert status == expected, (status, value)
    return value


def propose(f, operations=None, expected=201):
    return call(f, "/proposals", dict(expected_revision=f.model.get(f.business).revision,
        interview=dict(statement="（虚构）显式提案", operations=operations if operations is not None
            else [dict(kind="set_capabilities", value=[f.cap])])), expected)


def confirm(f, proposal, expected=200):
    return call(f, f"/proposals/{proposal['id']}/confirm",
                dict(expected_revision=proposal["base_revision"]), expected)


def unchanged(f):
    return (f.model.get(f.business), f.model.history(f.business), facts(f),
            f.store.policy_snapshot(), f.model.versions(f.business))


@pytest.mark.parametrize("schema", ["4", "5"])
def test_metadata_cancel_confirmation_and_explicit_reselection(authoring, schema):
    f = authoring
    if schema == "5":
        confirm(f, propose(f, [dict(kind="set_plugin_runtime", value=dict(bindings=[]))]))
    need = dict(kind=ResourceKind.POLICY.value, description="（虚构）metadata only")
    confirm(f, propose(f, [dict(kind="detect_need", value=need)]))
    call(f, "/bindings", dict(expected_revision=f.model.get(f.business).revision,
        requirement_id=str(f.model.get(f.business).blueprint.requirements[0].id),
        resource_id=str(f.policy), version="1"))
    assert f.model.get(f.business).blueprint.capabilities == ()
    before = unchanged(f)
    with f.access.authenticated("writer"):
        from agent_platform_api.business.resource_context import modeling_resource_context
        with modeling_resource_context(f.business, USER, uuid4()):
            assert f.guard.catalog.get_version(ResourceKind.POLICY, f.policy, "1") is not None
    assert unchanged(f) == before  # Cancel chooser before POST: no writes.
    pending = propose(f)
    assert unchanged(f) == before
    call(f, f"/proposals/{pending['id']}/reject", {})
    assert unchanged(f) == before  # Original rejected status/audit deliberately retained.
    assert f.model.get_proposal(f.business, pending["id"]).status == "rejected"
    confirm(f, propose(f))
    old = f.model.history(f.business)
    body = create_request(f)
    f.service.command("writer", f.business, "revise", RevisePolicy(**{
        **body.model_dump(), "expected_etag": 2}), f.policy)
    assert f.model.get(f.business).blueprint.capabilities[0].authorization.version == "1"
    propose(f, expected=422)
    f.cap["authorization"]["version"] = "2"
    pending, before = propose(f), unchanged(f)
    changed = {**before[0].blueprint.model_dump(mode="json"), "capabilities": [f.cap]}
    call(f, "/draft", dict(expected_revision=before[0].revision, blueprint=changed), 422, "PUT")
    assert unchanged(f) == before
    confirm(f, pending)
    assert f.model.get(f.business).blueprint.capabilities[0].authorization.version == "2"
    assert f.model.history(f.business)[:len(old)] == old
    assert not f.model.readiness(f.business).test_ready  # B2 resolver is not enabled.
    assert facts(f) == before[2] and f.store.policy_snapshot() == before[3]


@pytest.mark.parametrize("change", ["management", "business", "role", "disabled", "revised",
                                    "stale_role", "confirm"])
def test_confirmation_rechecks_current_facts_without_half_write(authoring, change):
    f, pending = authoring, propose(authoring)
    if change in ("disabled", "revised"):
        body = (SetPolicyState(expected_etag=2, idempotency_key=uuid4(), confirmed=True)
                if change == "disabled" else RevisePolicy(**{
                    **create_request(f).model_dump(), "expected_etag": 2}))
        f.service.command("writer", f.business, "disable" if change == "disabled" else "revise",
                          body, f.policy)
    elif change == "stale_role":
        PostgresBusinessRoleRepository(f.pg.dsn).set_role_status(ROLE, RoleStatus.DISABLED)
    else:
        kind = {"management": "business_policy_management", "role": "business_role"}.get(
            change, "business_definition")
        action = "confirm" if change == "confirm" else "read"
        replace_grants(f, [p for p in f.grants if (p.resource_type, p.action) != (kind, action)])
    before = unchanged(f)
    confirm(f, pending, 403 if change == "confirm" else 422)
    assert unchanged(f) == before
    assert f.model.get_proposal(f.business, pending["id"]).status == "pending"


@pytest.mark.parametrize("bad", ["01", "2", "foreign", "kind", "implicit", "provider",
                                 "ignored", "ignored_confirm"])
def test_invalid_or_implicit_selection_is_never_persisted(authoring, bad):
    f = authoring
    if bad in ("01", "2"):
        f.cap["authorization"]["version"] = bad
    elif bad == "foreign":
        f.cap["authorization"]["resource_id"] = str(POLICY)
    elif bad == "kind":
        f.cap["kind"] = "Action"
    candidate = Blueprint.model_validate({**f.model.get(f.business).blueprint.model_dump(),
                                          "capabilities": [f.cap]})
    before = unchanged(f)
    if bad.startswith("ignored"):
        omitted = Blueprint.model_validate({**before[0].blueprint.model_dump(), "metadata": {
            **candidate.metadata.model_dump(), "name": "（虚构）遗漏引用"}})
        f.model.provider = Mock(propose=Mock(return_value=omitted))
        if bad == "ignored_confirm":
            f.model.policy_authoring = None  # Seed an earlier invalid pending candidate.
            pending = propose(f)
            f.model.policy_authoring = f.guard
            confirm(f, pending, 422)
            assert unchanged(f) == before
            assert f.model.get_proposal(f.business, pending["id"]).status == "pending"
            return
        propose(f, expected=422)
    elif bad == "implicit":
        with pytest.raises(ModelingError, match="needs_confirmation"):
            f.model.create(candidate, actor_id=USER, trace_id=uuid4())
        call(f, "/draft", dict(expected_revision=before[0].revision,
            blueprint=candidate.model_dump(mode="json")), 422, "PUT")
    elif bad == "provider":
        f.model.provider = Mock(propose=Mock(return_value=candidate))
        propose(f, [dict(kind="set_metadata", value=candidate.metadata.model_dump())], 422)
    else:
        propose(f, expected=422)
    assert unchanged(f) == before and f.model.proposals(f.business) == ()
    with pytest.raises(ValueError, match="same TEST"):
        f.guard.require_same_store(Mock(_dsn="other"))
    # Old schema bytes remain a separate contract, even with the optional guard.
    for schema in ("1", "2", "3"):
        legacy = Blueprint.model_validate({**candidate.model_dump(exclude={"runtime_definition"}),
            "schema_version": schema, **({} if schema == "1" else {"runtime_definition": {}})})
        f.guard.direct(None, legacy)
        f.guard.proposal(legacy, legacy, Interview(statement="legacy", operations=[
            dict(kind="set_capabilities", value=legacy.capabilities)]))


def test_removal_inline_branch_and_unrelated_legacy_edits(authoring):
    f = authoring
    confirm(f, propose(f))
    before = unchanged(f)
    removed = {**before[0].blueprint.model_dump(mode="json"), "capabilities": []}
    call(f, "/draft", dict(expected_revision=before[0].revision, blueprint=removed), 422, "PUT")
    assert unchanged(f) == before
    pending = propose(f, [dict(kind="set_capabilities", value=[])])
    assert unchanged(f) == before
    confirm(f, pending)
    assert f.model.get(f.business).blueprint.capabilities == ()
    inline = {k: v for k, v in f.cap.items() if k != "authorization"}
    definition = create_request(f).definition.model_dump(mode="json", exclude_none=True)
    inline["authorization_requirement"] = {k: v for k, v in definition.items() if k != "name"}
    confirm(f, propose(f, [dict(kind="set_capabilities", value=[inline])]))
    assert not hasattr(f.model.get(f.business).blueprint.capabilities[0], "authorization")
    assert facts(f) == before[2] and f.store.policy_snapshot() == before[3]
    legacy = Blueprint.model_validate({**removed, "capabilities": [{**f.cap,
        "authorization": dict(resource_id=str(uuid4()), version="legacy-unresolved")} ]})
    f.guard.proposal(legacy, legacy, Interview(statement="unrelated", operations=[
        dict(kind="set_metadata", value=legacy.metadata.model_dump())]))
