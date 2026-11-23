from contextlib import contextmanager, nullcontext
from unittest.mock import Mock
from uuid import uuid4

import pytest

from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import ResourceKind as K
from agent_platform_api.business.resource_context import modeling_resource_context
from agent_platform_api.business.resources import RegistryResource, StaticResourceCatalog
from agent_platform_api.capability.egress import EgressPolicy, EgressService
from agent_platform_api.capability.egress import TestEgressRequest as EgressTestRequest
from agent_platform_api.capability.egress_modeling_catalog import EgressModelingResourceCatalog
from agent_platform_api.capability.management import ManagementAuthorization
from agent_platform_api.events.context import event_context
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository


@pytest.fixture
def catalog():
    access = Mock(spec=AccessApplication)
    access.current_subject.return_value = Subject(uuid4(), SubjectKind.HUMAN)
    repo = Mock(spec=PostgresEgressRepository)
    repo.transaction.side_effect = nullcontext
    repo.policies.return_value = (
        EgressPolicy(
            id=uuid4(),
            revision=2,
            scope="platform",
            environment="TEST",
            destinations=(uuid4(),),
            classifications=("Public",),
            effect="deny",
        ),
    )
    catalog = EgressModelingResourceCatalog(StaticResourceCatalog(()), access, repo)
    catalog.authority = Mock(spec=ManagementAuthorization)
    return catalog


@contextmanager
def scope(catalog, business=None):
    actor = catalog.access.current_subject.return_value
    with (
        event_context(actor_id=actor.id, actor_kind="human", trace_id=uuid4()),
        modeling_resource_context(business or uuid4(), actor.id, uuid4()),
    ):
        yield


def test_no_trusted_context_or_wrong_current_identity_never_reads(catalog):
    assert catalog.search(K.EGRESS, "") == ()
    with scope(catalog):
        catalog.access.current_subject.return_value = Subject(uuid4(), SubjectKind.HUMAN)
        assert catalog.get(K.EGRESS, uuid4()) is None
    with scope(catalog):
        catalog.access.current_subject.return_value = Subject(
            catalog.access.current_subject.return_value.id, SubjectKind.SERVICE
        )
        assert catalog.search(K.EGRESS, "") == ()
    catalog.repository.policies.assert_not_called()


def test_minimal_projection_deny_is_referenceable_but_does_not_authorize_egress(catalog):
    (policy,) = catalog.repository.policies.return_value
    with scope(catalog):
        (resource,) = catalog.search(K.EGRESS, str(policy.id).upper())
        assert resource.name == "出域策略 " + str(policy.id) and resource.version == "2"
        assert resource.usable and not resource.access_verified and not resource.published
        assert resource.evidence_origin == "authoritative"
        assert "destinations" not in resource.model_dump() and "effect" not in resource.model_dump()
        assert catalog.get_version(K.EGRESS, policy.id, "2") == resource
        stale = catalog.get_version(K.EGRESS, policy.id, "1")
        assert stale is not None and stale.version == "1"  # platform scope follows by id
        catalog.authority.require.assert_called_with("read", "data_egress_policy", policy.id)
        allow = policy.model_copy(update={"id": uuid4(), "effect": "allow"})
        decision = EgressService().decide_test(
            EgressTestRequest(destination_id=policy.destinations[0], classifications=("Public",)),
            (allow, policy),
        )
        assert not decision.allowed and decision.code == "explicit_deny"
        assert catalog.search(K.EGRESS, "nonexistent") == ()


def test_scope_filter_current_revision_and_revocation(catalog):
    business = uuid4()
    (policy,) = catalog.repository.policies.return_value
    variants = [
        dict(scope="business", business_id=business),
        dict(scope="business", business_id=uuid4()),
        dict(scope="deployment", business_id=business, deployment_id=uuid4()),
        dict(environment="PROD"),
        dict(enabled=False),
    ]
    rows = tuple(policy.model_copy(update={"id": uuid4(), **v}) for v in variants)
    catalog.repository.policies.return_value = (policy, *rows)
    with scope(catalog, business):
        assert {r.id for r in catalog.search(K.EGRESS, "")} == {policy.id, rows[0].id}
        for row in rows[1:]:
            assert catalog.get_version(K.EGRESS, row.id, "2") is None
        catalog.repository.policies.return_value = (policy.model_copy(update={"revision": 3}),)
        assert catalog.get_version(K.EGRESS, policy.id, "2") is not None  # platform: by id
        assert catalog.get_version(K.EGRESS, policy.id, "3") is not None
        scoped = policy.model_copy(
            update={"id": uuid4(), "scope": "business", "business_id": business, "revision": 3}
        )
        catalog.repository.policies.return_value = (scoped,)
        assert catalog.get_version(K.EGRESS, scoped.id, "2") is None  # business scope stays exact
        assert catalog.get_version(K.EGRESS, scoped.id, "3") is not None
        catalog.repository.policies.return_value = (policy.model_copy(update={"revision": 3}),)
        catalog.authority.require.side_effect = AccessDeniedError()
        assert catalog.search(K.EGRESS, "") == ()
        assert catalog.get_version(K.EGRESS, policy.id, "3") is None
        catalog.authority.require.side_effect = RuntimeError("unavailable")
        with pytest.raises(RuntimeError, match="unavailable"):
            catalog.get(K.EGRESS, policy.id)


@pytest.mark.parametrize("version", ["0", "02", "+2", "２", "2\n", "1" * 201])
def test_invalid_version_no_io(catalog, version):
    with scope(catalog):
        assert catalog.get_version(K.EGRESS, uuid4(), version) is None
    catalog.repository.policies.assert_not_called()


def test_delegation_preserves_other_exact_versions(catalog):
    resource = RegistryResource(id=uuid4(), kind=K.MODEL, name="model", version="1")
    catalog.base = StaticResourceCatalog((resource, resource.model_copy(update={"version": "2"})))
    assert len(catalog.search(K.MODEL, "model")) == 2
    assert catalog.get(K.MODEL, resource.id).version == "1"
    assert catalog.get_version(K.MODEL, resource.id, "2").version == "2"
    catalog.repository.policies.assert_not_called()
