from uuid import uuid4

from agent_platform_api.business.domain import ResourceKind
from agent_platform_api.business.resources import (
    RegistryResource,
    ResourceResolver,
    StaticResourceCatalog,
)


def test_exact_version_resolution_does_not_retarget_an_existing_binding_to_latest() -> None:
    identifier = uuid4()
    catalog = StaticResourceCatalog(
        (
            RegistryResource(
                id=identifier, kind=ResourceKind.CAPABILITY, name="Earlier", version="1"
            ),
            RegistryResource(
                id=identifier, kind=ResourceKind.CAPABILITY, name="Later", version="2"
            ),
        )
    )
    resolver = ResourceResolver(catalog)
    first = resolver.confirm(ResourceKind.CAPABILITY, identifier, "1")
    second = resolver.confirm(ResourceKind.CAPABILITY, identifier, "2")
    assert first.resource is not None and first.resource.name == "Earlier"
    assert second.resource is not None and second.resource.name == "Later"
    assert resolver.confirm(ResourceKind.CAPABILITY, identifier, "3").resource is None
