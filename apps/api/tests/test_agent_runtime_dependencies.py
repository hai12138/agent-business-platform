"""Current published dependencies are not an author's catalog permission grant."""

from uuid import uuid4

import pytest
from capability_workflow_fixtures import create_workflow_fixture
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_capability_current_authority import authority_database as authority_database
from test_capability_governed_testing import contract_test_database as contract_test_database
from test_capability_http_provider import controlled_http_source as controlled_http_source
from test_capability_modeling_catalog import bridge_database as bridge_database
from test_capability_runtime import capability_runtime_database as capability_runtime_database

from agent_platform_api.agent.errors import PublicationError
from agent_platform_api.agent.runtime_dependencies import RuntimeDependencyValidator
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import ResourceKind
from agent_platform_api.capability.contracts import CapabilityReference
from agent_platform_api.events.context import event_context
from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.integrations.registry import IntegrationRegistry
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.integration_repository import PostgresIntegrationRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_existing_published_binding_needs_current_facts_not_human_catalog_permission(
    bridge_database: str,  # noqa: F811
    controlled_http_source: str,  # noqa: F811
) -> None:
    fixture = create_workflow_fixture(bridge_database, controlled_http_source)
    consumer = IdentityService(PostgresIdentityRepository(bridge_database)).create_platform_user()
    subject = Subject(consumer.id, SubjectKind.HUMAN)
    reference = CapabilityReference(capability_id=fixture.capability.id, version=1)
    validator = RuntimeDependencyValidator(
        fixture.catalog.base,
        registry=fixture.registry,
        tests=fixture.catalog.tests,
        providers=fixture.runtime.providers,
    )
    policy_snapshot = fixture.access.policy_snapshot()

    def require_existing_binding() -> None:
        with (
            event_context(actor_id=consumer.id, actor_kind="human", trace_id=uuid4()),
            fixture.access.transaction(),
        ):
            # This assertion prevents a fix that silently grants authoring visibility.
            assert (
                fixture.catalog.get_version(ResourceKind.CAPABILITY, reference.capability_id, "1")
                is None
            )
            validator.require(fixture.version)

    with pytest.raises(AccessDeniedError):
        fixture.catalog.authority.require_catalog(reference, subject, "read", "TEST", uuid4())
    require_existing_binding()

    fixture.registry.deprecate(reference.capability_id, 1, actor_id=fixture.owner, trace_id=uuid4())
    require_existing_binding()

    fixture.registry.disable(reference.capability_id, 1, actor_id=fixture.owner, trace_id=uuid4())
    with pytest.raises(PublicationError, match="authoritative_dependencies_required"):
        require_existing_binding()
    assert fixture.access.policy_snapshot() == policy_snapshot
    with pytest.raises(AccessDeniedError):
        fixture.catalog.authority.require_catalog(reference, subject, "read", "TEST", uuid4())


def test_disabled_source_immediately_rejects_an_existing_published_dependency(
    bridge_database: str,  # noqa: F811
    controlled_http_source: str,  # noqa: F811
) -> None:
    fixture = create_workflow_fixture(bridge_database, controlled_http_source)
    validator = RuntimeDependencyValidator(
        fixture.catalog.base,
        registry=fixture.registry,
        tests=fixture.catalog.tests,
        providers=fixture.runtime.providers,
    )
    policies = fixture.access.policy_snapshot()
    with fixture.access.transaction():
        validator.require(fixture.version)
    sources = IntegrationRegistry(PostgresIntegrationRepository(bridge_database))
    source = sources.source(fixture.capability.source_id)
    sources.disable_source(source.id, source.revision, actor_id=fixture.owner, trace_id=uuid4())
    with (
        pytest.raises(PublicationError, match="authoritative_dependencies_required"),
        fixture.access.transaction(),
    ):
        validator.require(fixture.version)
    # Source lifecycle does not rewrite the published capability or grant any authority.
    assert fixture.registry.get(fixture.capability.id, 1) == fixture.capability
    assert fixture.access.policy_snapshot() == policies


def test_disabled_service_identity_immediately_rejects_existing_runtime_binding(
    bridge_database: str,  # noqa: F811
    controlled_http_source: str,  # noqa: F811
) -> None:
    fixture = create_workflow_fixture(bridge_database, controlled_http_source)
    validator = RuntimeDependencyValidator(
        fixture.catalog.base,
        registry=fixture.registry,
        tests=fixture.catalog.tests,
        providers=fixture.runtime.providers,
    )
    policies = fixture.access.policy_snapshot()
    with fixture.access.transaction():
        validator.require(fixture.version)
    IdentityService(PostgresIdentityRepository(bridge_database)).set_service_identity_status(
        fixture.machine, LifecycleStatus.DISABLED
    )
    with (
        pytest.raises(PublicationError, match="authoritative_dependencies_required"),
        fixture.access.transaction(),
    ):
        validator.require(fixture.version)
    assert fixture.registry.get(fixture.capability.id, 1) == fixture.capability
    assert fixture.access.policy_snapshot() == policies


def test_forged_frozen_hash_is_rejected_without_mutating_current_authority(
    bridge_database: str,  # noqa: F811
    controlled_http_source: str,  # noqa: F811
) -> None:
    fixture = create_workflow_fixture(bridge_database, controlled_http_source)
    validator = RuntimeDependencyValidator(
        fixture.catalog.base,
        registry=fixture.registry,
        tests=fixture.catalog.tests,
        providers=fixture.runtime.providers,
    )
    policies = fixture.access.policy_snapshot()
    forged = fixture.version.model_copy(update={"integrity_hash": "0" * 64})
    with (
        pytest.raises(PublicationError, match="authoritative_dependencies_required"),
        fixture.access.transaction(),
    ):
        validator.require(forged)
    with fixture.access.transaction():
        validator.require(fixture.version)
    assert fixture.registry.get(fixture.capability.id, 1) == fixture.capability
    assert fixture.access.policy_snapshot() == policies


def test_missing_runtime_s4_ports_cannot_borrow_an_authors_catalog_visibility(
    bridge_database: str,  # noqa: F811
    controlled_http_source: str,  # noqa: F811
) -> None:
    fixture = create_workflow_fixture(bridge_database, controlled_http_source)
    policies = fixture.access.policy_snapshot()
    default = RuntimeDependencyValidator(fixture.catalog)
    with (
        event_context(actor_id=fixture.owner, actor_kind="human", trace_id=uuid4()),
        fixture.access.transaction(),
    ):
        assert (
            fixture.catalog.get_version(ResourceKind.CAPABILITY, fixture.capability.id, "1")
            is not None
        )
        with pytest.raises(PublicationError, match="authoritative_dependencies_required"):
            default.require(fixture.version)
        RuntimeDependencyValidator(
            fixture.catalog.base,
            registry=fixture.registry,
            tests=fixture.catalog.tests,
            providers=fixture.runtime.providers,
        ).require(fixture.version)
    assert fixture.access.policy_snapshot() == policies
