"""Production publication composition with genuine, tested S4 dependencies."""

import json
from collections.abc import Iterator
from dataclasses import asdict
from uuid import UUID, uuid4

import pytest
from capability_workflow_fixtures import create_workflow_fixture
from test_access_http import SyntheticVerifier
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_capability_current_authority import authority_database as authority_database
from test_capability_governed_testing import contract_test_database as contract_test_database
from test_capability_http_provider import controlled_http_source as controlled_http_source
from test_capability_modeling_catalog import bridge_database as bridge_database
from test_capability_runtime import capability_runtime_database as capability_runtime_database

from agent_platform_api.agent.capability_queries import BusinessCapabilityQueries, QueryInput
from agent_platform_api.agent.composition import build_publication_services
from agent_platform_api.agent.errors import PublicationError
from agent_platform_api.agent.publication import CapabilityMapping
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.business.domain import Blueprint, CapabilityDeclarationV4, ResourceKind
from agent_platform_api.business.proposals import Interview, SetCapabilities
from agent_platform_api.business.service import ModelingService
from agent_platform_api.capability.contracts import CapabilityReference
from agent_platform_api.capability.testing import ContractTestRun
from agent_platform_api.events.context import event_context
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.integrations.dispatcher import GovernedProviderFactory
from agent_platform_api.main import create_app
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.publication_migrations import PublicationMigrationRunner
from agent_platform_api.persistence.role_repository import (
    PostgresBusinessRoleRepository,
    PostgresPlatformRoleRepository,
)
from agent_platform_api.role.service import BusinessRoleService, PlatformRoleService
from agent_platform_api.runtime.query_models import InstancePage

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def runtime_publication_database(bridge_database: str) -> Iterator[str]:  # noqa: F811
    runner = PublicationMigrationRunner(bridge_database)
    runner.up()
    try:
        yield bridge_database
    finally:
        runner.down()


@pytest.mark.parametrize("production_graph", (False, True))
def test_published_business_query_does_not_require_consumer_catalog_management_permission(
    monkeypatch: pytest.MonkeyPatch,
    production_graph: bool,
    runtime_publication_database: str,
    controlled_http_source: str,  # noqa: F811
) -> None:
    dsn = runtime_publication_database
    fixture = create_workflow_fixture(dsn, controlled_http_source)
    assert isinstance(fixture.runtime.providers, GovernedProviderFactory)
    identities = IdentityService(PostgresIdentityRepository(dsn))
    consumer = Subject(identities.create_platform_user().id, SubjectKind.HUMAN)
    owner = Subject(fixture.owner, SubjectKind.HUMAN)
    roles = BusinessRoleService(PostgresBusinessRoleRepository(dsn))
    reader = roles.create_role(code="runtime-query-reader", name="Explicit runtime query reader")
    roles.assign_user(reader.id, owner.id)
    roles.assign_user(reader.id, consumer.id)
    modeling = ModelingService(PostgresBusinessRepository(dsn), catalog=fixture.catalog)
    declaration = CapabilityDeclarationV4.model_validate(
        {
            "id": str(uuid4()),
            "version": "1",
            "name": "Current exact-version instances",
            "kind": "Query",
            "semantics": "Read platform collection, independently authorized per instance",
            "side_effects": "None",
            "intent": "sync",
            "authorization_requirement": {
                "resource_type": "business_capability",
                "action": "query",
                "scope": "all",
                "any_of_roles": [
                    {"resource_id": str(reader.id), "version": reader.updated_at.isoformat()}
                ],
            },
        }
    )
    with event_context(actor_id=owner.id, actor_kind="human", trace_id=uuid4()):
        draft = modeling.get(fixture.version.business_id)
        draft = modeling.save(
            draft.id,
            draft.revision,
            Blueprint.model_validate(
                {**draft.blueprint.model_dump(mode="json"), "schema_version": "4"}
            ),
            actor_id=owner.id,
            trace_id=uuid4(),
        )
        proposal = modeling.propose(
            draft.id,
            draft.revision,
            Interview(
                statement="Add explicit exact-version collection query",
                operations=(SetCapabilities(value=(declaration,)),),
            ),
            actor_id=owner.id,
            trace_id=uuid4(),
        )
        draft = modeling.confirm(
            draft.id, proposal.id, draft.revision, actor_id=owner.id, trace_id=uuid4()
        )
        version = modeling.freeze(draft.id, draft.revision, actor_id=owner.id, trace_id=uuid4())
    platform_roles = PlatformRoleService(PostgresPlatformRoleRepository(dsn))
    publisher = platform_roles.create_role(code="runtime-query-publisher", name="TEST publisher")
    platform_roles.assign_user(publisher.id, owner.id)
    fixture.access.replace_role_policies(
        PermissionDomain.PLATFORM,
        publisher.id,
        tuple(
            PermissionPolicy(
                uuid4(),
                publisher.id,
                PermissionDomain.PLATFORM,
                action,
                "business_publication",
                DecisionEffect.ALLOW,
                environment="TEST",
            )
            for action in ("test", "publish")
        ),
        expected_version=fixture.access.policy_snapshot().version,
        actor_id=owner.id,
    )
    fixture.access.replace_role_policies(
        PermissionDomain.BUSINESS,
        reader.id,
        (
            PermissionPolicy(
                uuid4(),
                reader.id,
                PermissionDomain.BUSINESS,
                "query",
                "business_capability",
                DecisionEffect.ALLOW,
                environment="TEST",
                business_id=version.business_id,
                business_version_id=version.id,
            ),
        ),
        expected_version=fixture.access.policy_snapshot().version,
        actor_id=owner.id,
    )
    access = AccessApplication(
        fixture.access,
        PostgresPrincipalDirectory(dsn),
        SyntheticVerifier(),
        AuthorizationService(CasbinAuthorizationEngine()),
    )
    if production_graph:
        # Actual API factory and real governed provider construction: no catalog replacement.
        monkeypatch.setenv("PLATFORM_DATABASE_URL", dsn)
        monkeypatch.setenv("PLATFORM_CAPABILITY_RUNTIME", "enabled")
        monkeypatch.setenv(
            "PLATFORM_INTEGRATION_SETTINGS",
            json.dumps(
                {"network_permits": [asdict(p) for p in fixture.runtime.providers.permits]},
                default=str,
            ),
        )
        application = create_app(access_application=access)
        services = application.state.publication_services
    else:
        services = build_publication_services(dsn, modeling, access)
    publications = services.publications
    candidate = publications.prepare(
        CapabilityMapping(
            business_id=version.business_id,
            business_version_id=version.id,
            capability_id=declaration.id,
            operation="instances",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    tested = services.testing.query(candidate.id, subject=owner, trace_id=uuid4())
    assert tested.state == "passed"
    publication = publications.publish(candidate.id, subject=owner, trace_id=uuid4())
    assert publication.test_id == tested.id
    reference = CapabilityReference(capability_id=fixture.capability.id, version=1)
    policies = fixture.access.policy_snapshot()
    with pytest.raises(AccessDeniedError):
        fixture.catalog.authority.require_catalog(reference, consumer, "read", "TEST", uuid4())
    with event_context(actor_id=consumer.id, actor_kind="human", trace_id=uuid4()):
        assert (
            fixture.catalog.get_version(ResourceKind.CAPABILITY, reference.capability_id, "1")
            is None
        )
        assert publications.resolve_available(publication.id) == candidate
    queries = BusinessCapabilityQueries(
        publications, services.testing.queries, services.testing.authorization
    )
    result = queries.query(publication.id, QueryInput(), subject=consumer, trace_id=uuid4())
    # Empty is an authorized collection projection, not a grant to any S3 instance.
    assert isinstance(result, InstancePage) and result.items == ()
    assert fixture.access.policy_snapshot() == policies

    fixture.registry.deprecate(reference.capability_id, 1, actor_id=owner.id, trace_id=uuid4())
    with event_context(actor_id=consumer.id, actor_kind="human", trace_id=uuid4()):
        assert (
            fixture.catalog.get_version(ResourceKind.CAPABILITY, reference.capability_id, "1")
            is None
        )
        assert publications.resolve_available(publication.id) == candidate
    deprecated_result = queries.query(
        publication.id, QueryInput(), subject=consumer, trace_id=uuid4()
    )
    assert isinstance(deprecated_result, InstancePage) and deprecated_result.items == ()

    fixture.registry.disable(reference.capability_id, 1, actor_id=owner.id, trace_id=uuid4())
    with (
        event_context(actor_id=consumer.id, actor_kind="human", trace_id=uuid4()),
        pytest.raises(PublicationError, match="authoritative_dependencies_required"),
    ):
        publications.resolve_available(publication.id)
    with pytest.raises(PublicationError, match="authoritative_dependencies_required"):
        queries.query(publication.id, QueryInput(), subject=consumer, trace_id=uuid4())
    assert publications.repository.publication(publication.id) == publication
    assert modeling.version(version.business_id, version.id) == version
    assert modeling.version(fixture.version.business_id, fixture.version.id) == fixture.version
    assert fixture.access.policy_snapshot() == policies


@pytest.mark.parametrize("invalid", ("permit", "test_reference", "test_contract"))
def test_production_wrapped_catalog_keeps_current_runtime_gates(
    runtime_publication_database: str,
    controlled_http_source: str,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    invalid: str,
) -> None:
    from agent_platform_api.integrations.credentials import EnvironmentCredentialResolver
    from agent_platform_api.persistence.capability_test_repository import (
        PostgresCapabilityTestRepository,
    )

    dsn = runtime_publication_database
    fixture = create_workflow_fixture(dsn, controlled_http_source)
    assert isinstance(fixture.runtime.providers, GovernedProviderFactory)
    access = AccessApplication(
        fixture.access,
        PostgresPrincipalDirectory(dsn),
        SyntheticVerifier(),
        AuthorizationService(CasbinAuthorizationEngine()),
    )
    monkeypatch.setenv("PLATFORM_DATABASE_URL", dsn)
    monkeypatch.setenv("PLATFORM_CAPABILITY_RUNTIME", "enabled")
    monkeypatch.setenv(
        "PLATFORM_INTEGRATION_SETTINGS",
        json.dumps(
            {
                "network_permits": [asdict(p) for p in fixture.runtime.providers.permits],
            },
            default=str,
        ),
    )

    def no_credentials(*args: object, **kwargs: object) -> None:
        pytest.fail("dependency validation must not resolve credentials or call a provider")

    monkeypatch.setattr(EnvironmentCredentialResolver, "resolve", no_credentials)
    application = create_app(access_application=access)
    validator = application.state.publication_services.publications.runtime_dependencies
    policies = fixture.access.policy_snapshot()
    with fixture.access.transaction():
        validator.require(fixture.version)
    if invalid == "permit":
        application.state.capability_services.providers.permits = ()
    else:
        original = PostgresCapabilityTestRepository.get

        def mismatched_run(
            self: PostgresCapabilityTestRepository, identifier: UUID
        ) -> ContractTestRun:
            run = original(self, identifier)
            if invalid == "test_reference":
                return run.model_copy(
                    update={
                        "capability": CapabilityReference(
                            capability_id=uuid4(),
                            version=1,
                        )
                    }
                )
            return run.model_copy(
                update={
                    "contract": run.contract.model_copy(
                        update={"timeout_seconds": run.contract.timeout_seconds + 1},
                    )
                }
            )

        monkeypatch.setattr(PostgresCapabilityTestRepository, "get", mismatched_run)
    with (
        fixture.access.transaction(),
        pytest.raises(
            PublicationError,
            match="authoritative_dependencies_required",
        ),
    ):
        validator.require(fixture.version)
    assert fixture.access.policy_snapshot() == policies
