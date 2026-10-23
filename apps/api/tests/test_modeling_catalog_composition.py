from unittest.mock import Mock
from uuid import uuid4

import psycopg
import pytest

from agent_platform_api import main
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.business.domain import ResourceKind as K
from agent_platform_api.business.resources import RegistryResource, StaticResourceCatalog
from agent_platform_api.capability.egress_modeling_catalog import EgressModelingResourceCatalog
from agent_platform_api.capability.modeling_catalog import EnterpriseResourceCatalog
from agent_platform_api.model_governance.modeling_catalog import ModelModelingResourceCatalog
from agent_platform_api.notification_channels.modeling_catalog import ChannelModelingResourceCatalog
from agent_platform_api.persistence.business_resources import PostgresModelingResourceCatalog
from agent_platform_api.plugins.modeling_catalog import PluginModelingResourceCatalog


@pytest.mark.parametrize("integration", [False, True])
def test_production_constructor_composes_both_catalogs_without_io(monkeypatch, integration):
    monkeypatch.setenv("PLATFORM_DATABASE_URL", "dbname=composition_only")
    connect = Mock(side_effect=AssertionError("construction must not connect"))
    monkeypatch.setattr(psycopg, "connect", connect)
    access = Mock(spec=AccessApplication)
    access.repository, access.directory, access.authorization = Mock(), Mock(), Mock()
    access.environment = "TEST"
    monkeypatch.setattr(
        main, "read_integration_settings", lambda: object() if integration else None
    )
    services = Mock()
    services.catalog = EnterpriseResourceCatalog(
        PostgresModelingResourceCatalog("dbname=composition_only"), Mock(), Mock(), Mock(), Mock()
    )
    build = Mock(return_value=services)
    monkeypatch.setattr(main, "build_capability_services", build)
    app = main.create_app(access_application=access)
    plugin = app.state.modeling_service.resolver.catalog
    assert isinstance(plugin, PluginModelingResourceCatalog)
    channel = plugin.base
    assert isinstance(channel, ChannelModelingResourceCatalog)
    egress = channel.base
    assert isinstance(egress, EgressModelingResourceCatalog)
    model = egress.base
    assert isinstance(model, ModelModelingResourceCatalog)
    assert model.service is app.state.model_governance
    assert model.service.access is access and egress.access is access
    assert egress.repository is app.state.egress_repository
    assert app.state.analyst_application.modeling.service is app.state.modeling_service
    if integration:
        assert model.base is services.catalog
        build.assert_called_once()
    else:
        assert isinstance(model.base, PostgresModelingResourceCatalog)
        build.assert_not_called()
    for kind in (K.MODEL, K.EGRESS):
        assert plugin.search(kind, "") == ()
        assert plugin.get_version(kind, uuid4(), "1") is None
    connect.assert_not_called()


def test_unconfigured_graph_never_installs_a_catalog(monkeypatch):
    monkeypatch.delenv("PLATFORM_DATABASE_URL", raising=False)
    assert not hasattr(main.create_app().state, "modeling_service")
    monkeypatch.setenv("PLATFORM_DATABASE_URL", "dbname=composition_only")
    catalog = main.create_app().state.modeling_service.resolver.catalog
    assert isinstance(catalog, PostgresModelingResourceCatalog)
    for kind in (K.MODEL, K.EGRESS):
        assert catalog.search(kind, "") == ()
        assert catalog.get(kind, uuid4()) is None


def test_enterprise_wrapper_preserves_historical_versions_through_all_layers():
    old = RegistryResource(id=uuid4(), kind=K.ROLE, name="Role", version="1")
    base = StaticResourceCatalog((old.model_copy(update={"version": "2"}), old))
    enterprise = EnterpriseResourceCatalog(base, Mock(), Mock(), Mock(), Mock())
    catalog = PluginModelingResourceCatalog(ChannelModelingResourceCatalog(
        EgressModelingResourceCatalog(ModelModelingResourceCatalog(enterprise, Mock()),
                                     Mock(), Mock()), Mock()), Mock())
    assert catalog.get_version(K.ROLE, old.id, "1") == base.resources[1]
    assert catalog.get_version(K.ROLE, old.id, "2") == base.resources[0]
    assert catalog.get_version(K.ROLE, old.id, "3") is None
    legacy = Mock(spec=["get", "search"])
    legacy.get.return_value = old
    enterprise.base = legacy
    assert enterprise.get_version(K.ROLE, old.id, "1") == old
    assert enterprise.get_version(K.ROLE, old.id, "2") is None
