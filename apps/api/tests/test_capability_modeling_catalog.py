from collections.abc import Iterator
from uuid import uuid4

import pytest
from capability_workflow_fixtures import create_workflow_fixture
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_capability_current_authority import authority_database as authority_database
from test_capability_governed_testing import contract_test_database as contract_test_database
from test_capability_http_provider import controlled_http_source as controlled_http_source
from test_capability_runtime import capability_runtime_database as capability_runtime_database

from agent_platform_api.business.domain import ResourceKind
from agent_platform_api.capability.errors import CapabilityConflict
from agent_platform_api.events.context import event_context
from agent_platform_api.persistence.business_migrations import BusinessMigrationRunner
from agent_platform_api.persistence.capability_workflow_migrations import (
    CapabilityWorkflowMigrationRunner,
)
from agent_platform_api.persistence.runtime_migrations import RuntimeMigrationRunner

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def bridge_database(contract_test_database: str) -> Iterator[str]:  # noqa: F811
    runners: tuple[
        BusinessMigrationRunner | RuntimeMigrationRunner | CapabilityWorkflowMigrationRunner, ...
    ] = (
        BusinessMigrationRunner(contract_test_database),
        RuntimeMigrationRunner(contract_test_database),
        CapabilityWorkflowMigrationRunner(contract_test_database),
    )
    for runner in runners:
        runner.up()
    try:
        yield contract_test_database
    finally:
        for runner in reversed(runners):
            runner.down()


def test_real_tested_capability_freezes_exact_contract_and_current_service(
    bridge_database: str,
    controlled_http_source: str,  # noqa: F811
) -> None:
    fixture = create_workflow_fixture(bridge_database, controlled_http_source)
    assert fixture.version.readiness.evidence_origin == "authoritative"
    assert fixture.version.blueprint.schema_version == "3"
    with event_context(actor_id=fixture.owner, actor_kind="human", trace_id=uuid4()):
        resource = fixture.catalog.get_version(ResourceKind.CAPABILITY, fixture.capability.id, "1")
        assert resource is not None and resource.validity_verified and resource.access_verified
        assert resource.contract_digest == fixture.capability.contract_digest
        revised = fixture.registry.revise(
            fixture.capability.id, 1, actor_id=fixture.owner, trace_id=uuid4()
        )
        assert revised.version == 2
        assert (
            fixture.catalog.get_version(ResourceKind.CAPABILITY, fixture.capability.id, "1")
            == resource
        )
        assert (
            fixture.catalog.get_version(ResourceKind.CAPABILITY, fixture.capability.id, "2") is None
        )
        fixture.registry.deprecate(
            fixture.capability.id, 1, actor_id=fixture.owner, trace_id=uuid4()
        )
        assert (
            fixture.catalog.get_version(ResourceKind.CAPABILITY, fixture.capability.id, "1") is None
        )
        assert fixture.registry.resolve(fixture.capability.id, 1).invocable
    # An unverified ambient caller cannot manufacture a usable design-time resource.
    assert fixture.catalog.get_version(ResourceKind.CAPABILITY, fixture.capability.id, "1") is None
    with pytest.raises(CapabilityConflict):
        fixture.registry.resolve(fixture.capability.id, 1, for_binding=True)
