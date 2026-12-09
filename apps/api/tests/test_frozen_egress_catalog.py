from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest

from agent_platform_api.agent.errors import PublicationError
from agent_platform_api.agent.publication import BusinessPublicationService
from agent_platform_api.agent.runtime_dependencies import (
    FrozenEgressCatalog,
    RuntimeDependencyValidator,
)
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.business.domain import ResourceKind as K
from agent_platform_api.business.resources import (
    RegistryResource,
    ResourceResolver,
    StaticResourceCatalog,
)
from agent_platform_api.capability.egress import EgressPolicy
from agent_platform_api.capability.egress_modeling_catalog import EgressModelingResourceCatalog
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository

BUSINESS, OTHER = uuid4(), uuid4()


class Policies:
    def __init__(self, *policies: EgressPolicy) -> None:
        self.items = policies
        self.reads = 0

    def visible_policies(self) -> tuple[EgressPolicy, ...]:
        return self.policies()

    def policies(self) -> tuple[EgressPolicy, ...]:
        self.reads += 1
        return self.items


def policy(**changes: object) -> EgressPolicy:
    values: dict[str, object] = {
        "id": uuid4(),
        "revision": 9,
        "scope": "platform",
        "environment": "TEST",
        "destinations": (uuid4(),),
        "classifications": ("Public",),
        "effect": "allow",
    }
    return EgressPolicy(**(values | changes))  # type: ignore[arg-type]


def catalog(*policies: EgressPolicy) -> FrozenEgressCatalog:
    return FrozenEgressCatalog(StaticResourceCatalog(()), Policies(*policies), BUSINESS)


@pytest.mark.parametrize(
    ("changes", "visible"),
    [
        ({}, True),
        ({"effect": "deny"}, True),
        ({"scope": "business", "business_id": BUSINESS}, True),
        ({"scope": "business", "business_id": OTHER}, False),
        ({"scope": "deployment", "business_id": BUSINESS, "deployment_id": uuid4()}, False),
        ({"enabled": False}, False),
    ],
)
def test_exact_trusted_read_by_scope_environment_and_enabled(
    changes: dict[str, object], visible: bool
) -> None:
    item = policy(**changes)
    found = catalog(item).get_version(K.EGRESS, item.id, "9")
    assert (found is not None) is visible
    assert (catalog(item).get(K.EGRESS, item.id) is not None) is visible
    if visible:
        assert found is not None and found.version == "9" and found.kind == K.EGRESS


def test_prod_egress_policy_cannot_exist() -> None:
    with pytest.raises(ValueError, match="Input should be 'TEST'"):
        policy(environment="PROD")


def test_platform_policy_follows_by_id_business_scope_stays_exact_and_unknown_is_missing() -> None:
    item = policy()
    for version in ("8", "10"):
        found = catalog(item).get_version(K.EGRESS, item.id, version)
        assert found is not None and found.version == version
    scoped = policy(scope="business", business_id=BUSINESS)
    assert catalog(scoped).get_version(K.EGRESS, scoped.id, "8") is None
    assert catalog(scoped).get_version(K.EGRESS, scoped.id, "10") is None
    assert catalog(scoped).get_version(K.EGRESS, scoped.id, "9") is not None
    assert catalog(item).get_version(K.EGRESS, uuid4(), "9") is None
    assert catalog().get(K.EGRESS, item.id) is None


def test_search_never_discovers_egress_and_other_kinds_delegate_unchanged() -> None:
    role = RegistryResource(id=uuid4(), kind=K.ROLE, name="角色", version="3")
    egress = Policies(policy())
    wrapped = FrozenEgressCatalog(StaticResourceCatalog((role,)), egress, BUSINESS)
    assert wrapped.search(K.EGRESS, "") == ()
    assert egress.reads == 0
    assert [r.id for r in wrapped.search(K.ROLE, "角色")] == [role.id]
    found = wrapped.get(K.ROLE, role.id)
    assert found is not None and found.id == role.id
    found = wrapped.get_version(K.ROLE, role.id, "3")
    assert found is not None and found.version == "3"
    assert wrapped.get_version(K.ROLE, role.id, "4") is None


def modeling_catalog_without_context(item: EgressPolicy) -> EgressModelingResourceCatalog:
    access = Mock(spec=AccessApplication)
    access.current_subject.return_value = Subject(uuid4(), SubjectKind.HUMAN)
    repository = Mock(spec=PostgresEgressRepository)
    repository.transaction.side_effect = nullcontext
    repository.policies.return_value = (item,)
    return EgressModelingResourceCatalog(StaticResourceCatalog(()), access, repository)


def egress_probe(identifier: UUID, version: str):
    """Stands in for readiness: the field egress reference must be an exact usable binding."""

    def evaluate(
        _blueprint: object, resolver: ResourceResolver, _qualification: object = None
    ) -> SimpleNamespace:
        state = resolver.confirm(K.EGRESS, identifier, version).state
        return SimpleNamespace(
            test_ready=state == "confirmed_binding", evidence_origin="authoritative"
        )

    return evaluate


def service(item: EgressPolicy, egress: Policies | None) -> BusinessPublicationService:
    modeling = SimpleNamespace(
        resolver=ResourceResolver(modeling_catalog_without_context(item)), plugin_qualification=None
    )
    validator = RuntimeDependencyValidator(StaticResourceCatalog(()), egress=egress)
    return BusinessPublicationService(Mock(), modeling, Mock(), runtime_dependencies=validator)  # type: ignore[arg-type]


def frozen_version() -> SimpleNamespace:
    return SimpleNamespace(
        business_id=BUSINESS,
        blueprint=SimpleNamespace(schema_version="4", permission_policies=(), workflow=None),
    )


def test_frozen_version_with_field_egress_dependencies_is_prepared_with_the_trusted_catalog(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    item = policy()
    monkeypatch.setattr("agent_platform_api.agent.publication.evaluate", egress_probe(item.id, "9"))
    monkeypatch.setattr("agent_platform_api.agent.publication.policy_references", lambda _b: ())
    with pytest.raises(PublicationError, match="authoritative_dependencies_required"):
        service(item, None).require_frozen(frozen_version())
    service(item, Policies(item)).require_frozen(frozen_version())


@pytest.mark.parametrize(
    "changes",
    [
        {"enabled": False},
        {"scope": "business", "business_id": OTHER},
        {"scope": "business", "business_id": BUSINESS, "revision": 10},
    ],
)
def test_disabled_other_business_or_changed_revision_policy_still_fails(
    monkeypatch: pytest.MonkeyPatch, changes: dict[str, object]
) -> None:
    item = policy(**changes)
    monkeypatch.setattr("agent_platform_api.agent.publication.evaluate", egress_probe(item.id, "9"))
    monkeypatch.setattr("agent_platform_api.agent.publication.policy_references", lambda _b: ())
    with pytest.raises(PublicationError, match="authoritative_dependencies_required"):
        service(item, Policies(item)).require_frozen(frozen_version())


def test_runtime_validator_resolver_resolves_egress_only_when_configured() -> None:
    item = policy()
    version = frozen_version()
    configured = RuntimeDependencyValidator(StaticResourceCatalog(()), egress=Policies(item))
    assert configured.frozen_resolver(version).confirm(K.EGRESS, item.id, "9").state == (  # type: ignore[arg-type]
        "confirmed_binding"
    )
    unconfigured = RuntimeDependencyValidator(StaticResourceCatalog(()))
    assert unconfigured.frozen_resolver(version).confirm(K.EGRESS, item.id, "9").state == (  # type: ignore[arg-type]
        "missing_dependency"
    )
