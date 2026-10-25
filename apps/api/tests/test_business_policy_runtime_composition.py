"""Default-off formal graph and incompatible reader behavior; never manual state replacement."""

import inspect
from uuid import uuid4

import pytest
from business_policy_fixtures import secured_policy  # noqa: F401
from business_policy_runtime_fixtures import runtime_policy  # noqa: F401
from test_business_policy_runtime_postgres import authorize, grant, ready

from agent_platform_api import main
from agent_platform_api.agent.authorization import BusinessCapabilityAuthorization
from agent_platform_api.agent.errors import PublicationError
from agent_platform_api.agent.runtime_dependencies import RuntimeDependencyValidator
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.persistence.business_policy_runtime_migrations import (
    BusinessPolicyRuntimeMigrationRunner,
)


def test_flags_are_explicit_and_default_off_in_every_factory():
    for factory in (
        main.create_app,
        main.create_production_app,
        main.create_development_app,
        main._create_authenticated_app,
    ):
        assert (
            inspect.signature(factory).parameters["business_policy_runtime_enabled"].default
            is False
        )
    for invalid in (True, 1, "true"):
        with pytest.raises(
            ValueError, match="policy_runtime_requires_explicit_management_composition"
        ):
            main.create_app(business_policy_runtime_enabled=invalid)


@pytest.mark.integration
def test_formal_graph_empty_migration_roundtrip_and_missing_reader_deny(runtime_policy):  # noqa: F811
    f = runtime_policy
    runner = BusinessPolicyRuntimeMigrationRunner(f.pg.dsn)
    runner.down()
    runner.up()
    f = ready(f)
    grant(f)
    assert authorize(f).allowed
    # An older compatible-off reader can retain history; it cannot admit the new reference.
    legacy = BusinessCapabilityAuthorization(
        f.access.repository, f.access.directory, f.access.authorization
    )
    with pytest.raises(AccessDeniedError):
        legacy.require(f.subject, f.capability, f.resource, uuid4())
    missing = RuntimeDependencyValidator(f.model.resolver.catalog)
    with pytest.raises(PublicationError, match="authoritative_dependencies_required"):
        missing.require(f.version)
    services = f.app.state.publication_services
    assert services.actions.authorization.policies is f.guard.policies
    assert services.testing.authorization.policies is f.guard.policies
    assert services.publications.runtime_dependencies.policies is f.guard.policies
    assert f.app.state.agent_assembly.publications is services.publications
