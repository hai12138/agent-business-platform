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


def test_existing_resource_and_binding_proposal_do_not_confirm_a_binding() -> None:
    identifier = uuid4()
    catalog = StaticResourceCatalog(
        (
            RegistryResource(
                id=identifier,
                kind=ResourceKind.MODEL,
                name="Existing model",
                version="3",
            ),
        )
    )
    resolver = ResourceResolver(catalog)
    assert resolver.existing(ResourceKind.MODEL, identifier).state == "existing_resource"
    proposed = resolver.propose_binding(ResourceKind.MODEL, identifier, "3")
    assert proposed.state == "binding_proposal"
    assert proposed.resource is not None and proposed.resource.id == identifier
    assert (
        resolver.propose_binding(ResourceKind.MODEL, identifier, "2").state == "missing_dependency"
    )
    assert len(catalog.search(ResourceKind.MODEL, "Existing")) == 1
