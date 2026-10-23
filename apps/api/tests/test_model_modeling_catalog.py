from contextlib import contextmanager, nullcontext
from datetime import UTC, datetime
from unittest.mock import Mock
from uuid import uuid4

import pytest

from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import ResourceKind as K
from agent_platform_api.business.resource_context import modeling_resource_context
from agent_platform_api.business.resources import RegistryResource, StaticResourceCatalog
from agent_platform_api.events.context import event_context
from agent_platform_api.model_governance.domain import MetadataError, MetadataRecord
from agent_platform_api.model_governance.modeling_catalog import ModelModelingResourceCatalog
from agent_platform_api.model_governance.service import ModelGovernanceService
from agent_platform_api.persistence.model_governance_repository import (
    PostgresModelGovernanceRepository,
)


@pytest.fixture
def catalog():
    service = Mock(spec=ModelGovernanceService)
    service.repository = Mock(spec=PostgresModelGovernanceRepository)
    service.repository.transaction.side_effect = nullcontext
    now = datetime.now(UTC)
    record = MetadataRecord(
        id=uuid4(), revision=2, selected_revision=2, actor_id=uuid4(), trace_id=uuid4(),
        reason="fixture", created_at=now, updated_at=now,
        configuration=dict(name="model", provider="fixture", model_id="synthetic",
                           endpoint="https://example.invalid", type="Chat", location="cloud",
                           environment="TEST", credential_reference="credential://unresolved"),
    )
    service.get.return_value = record
    service.repository.modeling_candidates.return_value = (record.id,)
    return ModelModelingResourceCatalog(StaticResourceCatalog(()), service)


@contextmanager
def scope():
    actor, trace = uuid4(), uuid4()
    with (event_context(actor_id=actor, actor_kind="human", trace_id=trace),
          modeling_resource_context(uuid4(), actor, trace)):
        yield actor, trace


def test_no_or_wrong_context_has_no_metadata_io(catalog):
    with modeling_resource_context(uuid4(), uuid4(), uuid4()):
        assert catalog.search(K.MODEL, "") == ()
        assert catalog.get(K.MODEL, uuid4()) is None
    with event_context(actor_id=uuid4(), actor_kind="service", trace_id=uuid4()):
        assert catalog.get_version(K.MODEL, uuid4(), "2") is None
    catalog.service.get.assert_not_called()
    catalog.service.repository.modeling_candidates.assert_not_called()


def test_minimal_authorized_current_projection_without_runtime_claim(catalog):
    with scope() as (actor, trace):
        resource, = catalog.search(K.MODEL, "model")
        assert resource.version == "2" and resource.name == "model" and resource.usable
        assert not resource.published and not resource.validity_verified
        assert not resource.access_verified and resource.coverage == ()
        assert resource.evidence_origin == "authoritative"
        assert set(resource.model_dump()) == {
            "id", "kind", "name", "version", "usable", "published", "coverage",
            "validity_verified", "access_verified", "evidence_origin",
        }
        args = catalog.service.get.call_args.args
        assert args[0:2] == ("registry", resource.id)
        assert args[2].id == actor and args[3] == trace and len(args) == 4
        assert catalog.get_version(K.MODEL, resource.id, "2") == resource
        assert catalog.get_version(K.MODEL, resource.id, "1") is None


@pytest.mark.parametrize("version", ["0", "02", "2.0", "+2", " 2", "２", "2\n", "9" * 201])
def test_noncanonical_revision_rejected_without_io(catalog, version):
    with scope():
        assert catalog.get_version(K.MODEL, uuid4(), version) is None
    catalog.service.get.assert_not_called()


@pytest.mark.parametrize("change", [dict(disabled=True), dict(selected_revision=1),
                                    dict(environment="PROD")])
def test_unavailable_current_metadata(catalog, change):
    record = catalog.service.get.return_value
    if "environment" in change:
        change = dict(configuration=record.configuration.model_copy(update=change))
    catalog.service.get.return_value = record.model_copy(update=change)
    with scope():
        assert catalog.search(K.MODEL, "") == ()
        assert catalog.get_version(K.MODEL, record.id, "2") is None


def test_revocation_missing_and_infrastructure_failure_not_hidden(catalog):
    with scope():
        assert catalog.search(K.MODEL, "")
        for error in (AccessDeniedError(), MetadataError("metadata_not_found")):
            catalog.service.get.side_effect = error
            assert catalog.search(K.MODEL, "") == ()
        catalog.service.get.side_effect = MetadataError("storage_fault")
        with pytest.raises(MetadataError, match="storage_fault"):
            catalog.get(K.MODEL, uuid4())
        catalog.service.get.side_effect = RuntimeError("disconnected")
        with pytest.raises(RuntimeError, match="disconnected"):
            catalog.search(K.MODEL, "")


def test_other_kinds_keep_exact_historical_delegate(catalog):
    resource = RegistryResource(id=uuid4(), kind=K.PLUGIN, name="plugin", version="1")
    catalog.base = StaticResourceCatalog((resource, resource.model_copy(update={"version": "2"})))
    assert len(catalog.search(K.PLUGIN, "plugin")) == 2
    assert catalog.get(K.PLUGIN, resource.id).version == "1"
    assert catalog.get_version(K.PLUGIN, resource.id, "2").version == "2"
    catalog.base = Mock(spec=["get", "search"])
    catalog.base.get.return_value = resource
    assert catalog.get_version(K.PLUGIN, resource.id, "1") == resource
    assert catalog.get_version(K.PLUGIN, resource.id, "2") is None
    catalog.service.get.assert_not_called()
