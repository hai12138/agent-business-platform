import json
from unittest.mock import Mock, call
from uuid import uuid4

import pytest

from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.capability.errors import CapabilityUnavailable
from agent_platform_api.integrations.application import IntegrationApplication
from agent_platform_api.integrations.credential_catalog import IntegrationCredentialCatalog
from agent_platform_api.integrations.settings import CredentialSetting
from agent_platform_api.main import app


def test_catalog_filters_kind_and_exposes_no_material_or_variable_names() -> None:
    entries = tuple(
        CredentialSetting(
            id=uuid4(), environment="TEST", kind=kind, variable="REF_" + str(index),
            name="local credential " + str(index),
        )
        for index, kind in enumerate(("bearer", "database_password", "callback_secret"))
    )
    catalog = IntegrationCredentialCatalog(entries)
    result = catalog.references("database_password", environ={"REF_1": "never-serialize"})
    assert len(result) == 1 and result[0].id == entries[1].id and result[0].available
    encoded = result[0].model_dump_json()
    assert "never-serialize" not in encoded and "REF_1" not in encoded
    assert set(json.loads(encoded)) == {"id", "name", "kind", "environment", "available", "stored"}
    for value in ({}, {"REF_1": ""}, {"REF_1": "invalid\x00value"}):
        assert not catalog.references("database_password", environ=value)[0].available


@pytest.mark.parametrize("existing", [False, True])
@pytest.mark.parametrize("allowed", [False, True])
def test_current_configuration_authority_precedes_catalog_read(
    existing: bool, allowed: bool
) -> None:
    registry, catalog = Mock(), Mock()
    service = IntegrationApplication(Mock(), registry, credentials=catalog)
    service.authority = Mock()
    source_id = uuid4() if existing else None
    if not allowed:
        service.authority.require.side_effect = AccessDeniedError()
        with pytest.raises(AccessDeniedError):
            service.credential_references("bearer", source_id)
        catalog.references.assert_not_called()
        registry.source.assert_not_called()
    else:
        assert service.credential_references("bearer", source_id) is catalog.references.return_value
        catalog.references.assert_called_once_with("bearer")
        assert service.authority.require.call_args_list == (
            [call("read", "data_source", source_id), call("update", "data_source", source_id)]
            if existing else [call("create", "data_source", None)]
        )
        if existing:
            registry.source.assert_called_once_with(source_id)


def test_missing_catalog_is_not_a_successful_empty_catalog() -> None:
    service = IntegrationApplication(Mock(), Mock())
    service.authority = Mock()
    with pytest.raises(CapabilityUnavailable, match="integration_credentials_unavailable"):
        service.credential_references("bearer", None)


def test_catalog_http_is_authenticated_bodyless_and_closed() -> None:
    schema = app.openapi()
    path = schema["paths"]["/v1/data-sources/credential-references"]
    assert set(path) == {"get"}
    assert path["get"]["security"] == [{"PlatformBearer": []}]
    assert "requestBody" not in path["get"]
    model = schema["components"]["schemas"]["CredentialReference"]
    assert model["additionalProperties"] is False
    assert set(model["properties"]) == {"id", "name", "kind", "environment", "available", "stored"}
