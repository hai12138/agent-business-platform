"""Owned PG catalog qualification; external authentication alone is synthetic."""
from contextlib import contextmanager
from dataclasses import replace
from unittest.mock import Mock
from uuid import uuid4

import psycopg
import pytest
from business_policy_fixtures import ISSUER, replace_grants, secured_policy  # noqa: F401
from test_business_policy_application import create_request
from test_business_policy_authorized_replay import facts
from test_business_policy_composition import formal_app
from test_business_policy_schema import BUSINESS, OTHER, POLICY, ROLE, USER

from agent_platform_api.authentication import AuthenticatedExternalIdentity, AuthenticationError
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import DataScope, DecisionEffect, Subject, SubjectKind
from agent_platform_api.business.domain import ResourceKind as K
from agent_platform_api.business.policy_catalog import BusinessPolicyModelingCatalog
from agent_platform_api.business.policy_commands import RevisePolicy, SetPolicyState
from agent_platform_api.business.policy_repository import PolicyReadUnavailable
from agent_platform_api.business.resource_context import modeling_resource_context
from agent_platform_api.business.resources import RegistryResource, StaticResourceCatalog
from agent_platform_api.capability.egress import EgressPolicy
from agent_platform_api.events.context import event_context
from agent_platform_api.model_governance.domain import ModelConfiguration
from agent_platform_api.persistence.access_machine import PostgresMachineDirectory
from agent_platform_api.persistence.role_repository import PostgresBusinessRoleRepository
from agent_platform_api.role.domain import RoleStatus

pytestmark = pytest.mark.integration


@contextmanager
def scope(f, business=BUSINESS, token="writer"):
    with f.access.authenticated(token) as subject:
        with modeling_resource_context(business, subject.id, uuid4()):
            yield


def enabled(f):
    f.service.command("writer", BUSINESS, "enable", SetPolicyState(
        expected_etag=1, idempotency_key=uuid4(), confirmed=True), POLICY)


def catalog(f):
    # Even an explicit lower-priority synthetic collision must never supply policy data.
    fallback = StaticResourceCatalog((RegistryResource(
        id=POLICY, kind=K.POLICY, name="（虚构）fallback forbidden", version="1"),))
    return BusinessPolicyModelingCatalog(fallback, f.pg.dsn, f.access)


def test_current_selection_and_independent_history(secured_policy):  # noqa: F811
    f, c = secured_policy, catalog(secured_policy)
    with scope(f):
        original = c.reads.detail(BUSINESS, POLICY, 1).selected
        assert c.search(K.POLICY, "") == () and c.get_version(K.POLICY, POLICY, "1") is None
    enabled(f)
    with scope(f):
        found, = c.search(K.POLICY, "")
        assert found.version == "1" and found.name == original.definition.name
        assert not found.published and not found.access_verified and not found.validity_verified
        assert found.evidence_origin == "authoritative" and found.coverage == ()
        assert c.search(K.POLICY, str(POLICY)) == (found,)
        assert c.search(K.POLICY, "'; SELECT secret --") == ()
        for bad in ("01", " 1", "1.0", "0", "-1", "latest", "current", "*", "1\n"):
            assert c.get_version(K.POLICY, POLICY, bad) is None
    body = create_request(f)
    f.service.command("writer", BUSINESS, "revise", RevisePolicy(**{
        **body.model_dump(), "expected_etag": 2}), POLICY)
    before = facts(f)
    with scope(f):
        assert c.get_version(K.POLICY, POLICY, "1") is None
        assert c.get_version(K.POLICY, POLICY, "2").version == "2"
        assert c.reads.detail(BUSINESS, POLICY, 1).selected == original
    assert facts(f) == before
    f.service.command("writer", BUSINESS, "disable", SetPolicyState(
        expected_etag=3, idempotency_key=uuid4(), confirmed=True), POLICY)
    with scope(f):
        assert c.search(K.POLICY, "") == () and c.get(K.POLICY, POLICY) is None
        assert c.reads.detail(BUSINESS, POLICY, 1).selected == original


@pytest.mark.parametrize("change", ["management", "business", "role_read", "deny",
                                   "disabled_role", "stale_role", "assignment"])
def test_current_authority_and_role_eligibility(secured_policy, change):  # noqa: F811
    f, c = secured_policy, catalog(secured_policy)
    enabled(f)
    with scope(f):
        assert c.get(K.POLICY, POLICY) is not None
    if change in ("disabled_role", "stale_role"):
        roles = PostgresBusinessRoleRepository(f.pg.dsn)
        roles.set_role_status(ROLE, RoleStatus.DISABLED)
        if change == "stale_role":
            roles.set_role_status(ROLE, RoleStatus.ACTIVE)
    elif change == "assignment":
        f.roles.revoke_assignment(f.role.id, f.assignment.id)
    else:
        kind = {"business": "business_definition", "role_read": "business_role"}.get(
            change, "business_policy_management")
        grant = next(p for p in f.grants if p.resource_type == kind and p.action == "read")
        replace_grants(f, [*f.grants, replace(grant, effect=DecisionEffect.DENY)]
                       if change == "deny" else [p for p in f.grants if p != grant])
    before = facts(f)
    with scope(f):
        assert c.search(K.POLICY, "") == () and c.get_version(K.POLICY, POLICY, "1") is None
    assert facts(f) == before


def test_context_parent_service_and_graph_boundaries(secured_policy, monkeypatch):  # noqa: F811
    f, c = secured_policy, catalog(secured_policy)
    enabled(f)
    assert c.get(K.POLICY, POLICY) is None
    with event_context(actor_id=USER, actor_kind="human", trace_id=uuid4()):
        with modeling_resource_context(BUSINESS, USER, uuid4()):
            assert c.search(K.POLICY, "") == ()  # Attribution cannot forge authentication.
    with scope(f, token="other"), modeling_resource_context(BUSINESS, USER, uuid4()):
        assert c.get(K.POLICY, POLICY) is None
    with scope(f, token="admin"):
        assert c.search(K.POLICY, "") == ()  # No installation-admin inheritance.
    other_access = AccessApplication(f.store, f.access.directory, f.access.verifier,
                                     f.access.authorization, "TEST")
    with other_access.authenticated("writer"), modeling_resource_context(BUSINESS, USER, uuid4()):
        assert c.get(K.POLICY, POLICY) is None
    with psycopg.connect(f.pg.dsn) as db:
        db.execute("INSERT INTO platform_business.businesses(id,owner_id) VALUES (%s,%s)",
                   (OTHER, USER))
    replace_grants(f, [replace(p, resource_ids=(BUSINESS, OTHER)) if p.resource_type in (
        "business_definition", "business_policy_management") else p for p in f.grants])
    with scope(f, OTHER):
        assert c.search(K.POLICY, "") == ()
        assert c.get(K.POLICY, POLICY) is c.get(K.POLICY, uuid4()) is None
    machine = f.identities.create_service_identity(name="（虚构）目录机器")
    PostgresMachineDirectory(f.pg.dsn).bind(machine.id, ISSUER, "machine", f.admin.id)
    monkeypatch.setattr(f.access.verifier, "verify", lambda _: AuthenticatedExternalIdentity(
        ISSUER, "machine"))
    with scope(f, token="machine"):
        assert c.search(K.POLICY, "") == ()
    with other_access.authenticated("machine"):
        with pytest.raises(AuthenticationError):
            f.access.current_subject()
    for attr, value in (("environment", "PROD"), ("directory", Mock(_dsn="mismatch"))):
        with monkeypatch.context() as patch:
            patch.setattr(f.access, attr, value)
            with pytest.raises(ValueError, match="authenticated TEST"):
                catalog(f)


def test_actual_catalog_chain_preserves_model_egress_and_fails_closed(secured_policy, monkeypatch):  # noqa: F811
    f = secured_policy
    app = formal_app(f, monkeypatch)
    base = app.state.modeling_service.resolver.catalog
    c = BusinessPolicyModelingCatalog(base, f.pg.dsn, f.access)
    assert app.state.modeling_service.resolver.catalog is base  # B1/B2 not installed early.
    grant = next(p for p in f.grants if p.action == "read")
    replace_grants(f, [*f.grants, replace(grant, resource_type="model_registry", action="create",
                                         scope=DataScope.ALL, resource_ids=())])
    actor = Subject(USER, SubjectKind.HUMAN)
    model = app.state.model_governance.save(ModelConfiguration(name="（虚构）目录模型",
        provider="Synthetic", model_id="metadata", endpoint="https://example.invalid",
        type="Chat", location="cloud", environment="TEST"), "catalog test", actor, uuid4())
    egress = EgressPolicy(id=uuid4(), revision=1, scope="platform", environment="TEST",
                         destinations=(uuid4(),), classifications=("Public",))
    app.state.egress_repository.save(egress, expected=None, actor_id=f.admin.id, trace_id=uuid4())
    replace_grants(f, [*f.grants, *(replace(grant, resource_type=k, resource_ids=(i,))
        for k, i in (("model_registry", model.id), ("data_egress_policy", egress.id)))])
    enabled(f)
    before = facts(f)
    with scope(f):
        for kind, identity in ((K.MODEL, model.id), (K.EGRESS, egress.id), (K.ROLE, ROLE)):
            assert c.search(kind, "") == base.search(kind, "")
            assert c.get(kind, identity) == base.get(kind, identity)
            assert c.get_version(kind, identity, "1") == base.get_version(kind, identity, "1")
        assert c.get(K.MODEL, model.id) is not None and c.get(K.EGRESS, egress.id) is not None
        monkeypatch.setattr(c.reads.reader, "head", Mock(side_effect=PolicyReadUnavailable()))
        with pytest.raises(PolicyReadUnavailable):
            c.get(K.POLICY, POLICY)
    assert facts(f) == before
