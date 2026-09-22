from uuid import uuid4

from agent_platform_api.business.domain import ResourceKind
from agent_platform_api.business.resources import (
    RegistryResource,
    ResourceResolver,
    StaticResourceCatalog,
)


def test_resolution_distinguishes_missing_ambiguous_candidate_and_confirmed() -> None:
    first, second = uuid4(), uuid4()
    registry = StaticResourceCatalog(
        (
            RegistryResource(id=first, kind=ResourceKind.ROLE, name="Reviewer", version="1"),
            RegistryResource(id=second, kind=ResourceKind.ROLE, name="Reviewer", version="2"),
        )
    )
    resolver = ResourceResolver(registry)
    assert resolver.search(ResourceKind.ROLE, "Missing").state == "missing_dependency"
    result = resolver.search(ResourceKind.ROLE, "Reviewer")
    assert result.state == "ambiguous_candidate"
    assert {r.id for r in result.candidates} == {first, second}
    selected = resolver.confirm(ResourceKind.ROLE, first, "1")
    assert selected.state == "confirmed_binding"
    assert selected.resource is not None
    assert selected.resource.id == first
    assert resolver.confirm(ResourceKind.ROLE, first, "outdated").state == "missing_dependency"
