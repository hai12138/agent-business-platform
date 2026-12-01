import json
from collections.abc import Iterator
from urllib.parse import urlsplit
from urllib.request import urlopen
from uuid import uuid4

import pytest
from capability_fixtures import ControlledContractTest
from tenant_fixtures import stub_business
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_capability_current_authority import authority_database as authority_database
from test_capability_http_action import action_server as action_server
from test_capability_invocation import action_command

from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import (
    DataScope,
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.capability.authorization import (
    CapabilityAuthorization,
    capability_resource_id,
)
from agent_platform_api.capability.contracts import (
    CapabilityReference,
    ProviderReference,
    ResultVerification,
    ValueSchema,
)
from agent_platform_api.capability.domain import CapabilityKind
from agent_platform_api.capability.egress import EgressPolicy
from agent_platform_api.capability.errors import CapabilityConflict
from agent_platform_api.capability.invocation import InvocationLedger
from agent_platform_api.capability.runtime import CapabilityRuntime
from agent_platform_api.capability.service import CapabilityRegistry
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.integrations.configuration import RestBinding
from agent_platform_api.integrations.credentials import EnvironmentCredentialResolver
from agent_platform_api.integrations.dispatcher import GovernedProviderFactory, NetworkPermit
from agent_platform_api.integrations.registry import IntegrationRegistry
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_machine import PostgresMachineDirectory
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.capability_migrations import CapabilityMigrationRunner
from agent_platform_api.persistence.capability_repository import PostgresCapabilityRepository
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.integration_migrations import IntegrationMigrationRunner
from agent_platform_api.persistence.integration_repository import PostgresIntegrationRepository
from agent_platform_api.persistence.invocation_migrations import InvocationMigrationRunner
from agent_platform_api.persistence.invocation_repository import PostgresInvocationRepository
from agent_platform_api.persistence.role_repository import PostgresBusinessRoleRepository
from agent_platform_api.role.service import BusinessRoleService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def capability_runtime_database(authority_database: str) -> Iterator[str]:  # noqa: F811
    runners: tuple[
        CapabilityMigrationRunner | IntegrationMigrationRunner | InvocationMigrationRunner, ...
    ] = (
        CapabilityMigrationRunner(authority_database),
        IntegrationMigrationRunner(authority_database),
        InvocationMigrationRunner(authority_database),
    )
    for runner in runners:
        runner.up()
    try:
        yield authority_database
    finally:
        for runner in reversed(runners):
            runner.down()


@pytest.mark.parametrize(
    "scenario", ["verified", "unknown", "revoked", "disabled", "unapproved_destination"]
)
def test_governed_real_http_action_rechecks_dispatch_and_never_duplicates(
    capability_runtime_database: str,
    action_server: str,
    monkeypatch: pytest.MonkeyPatch,
    scenario: str,  # noqa: F811
) -> None:
    dsn = capability_runtime_database
    identities = IdentityService(PostgresIdentityRepository(dsn))
    owner = identities.create_platform_user()
    identities.register_identity_provider(name="Synthetic", issuer="https://s4.example.test")
    identities.bind_identity(
        platform_user_id=owner.id, issuer="https://s4.example.test", subject="owner"
    )
    access = PostgresAccessRepository(dsn)
    access.bootstrap(owner.id, trusted_issuer="https://s4.example.test")
    machine = identities.create_service_identity(name="Runtime worker")
    role = BusinessRoleService(PostgresBusinessRoleRepository(dsn)).create_role(
        code="s4-worker", name="Worker"
    )
    machines = PostgresMachineDirectory(dsn)
    assignment = machines.assign_role(machine.id, role.id, owner.id)
    integrations = IntegrationRegistry(PostgresIntegrationRepository(dsn))
    source = integrations.create_source(
        name="Controlled REST", kind="rest", actor_id=owner.id, trace_id=uuid4()
    )
    credential = uuid4()
    binding = RestBinding(
        id=uuid4(),
        revision=1,
        source_id=source.id,
        environment="TEST",
        origin=action_server,
        path="/uncertain" if scenario == "unknown" else "/apply",
        method="POST",
        approved_addresses=("127.0.0.1",),
        authentication="bearer",
        credential_ref=credential,
    )
    integrations.bind(binding, actor_id=owner.id, trace_id=uuid4())
    registry = CapabilityRegistry(PostgresCapabilityRepository(dsn), ControlledContractTest())
    capability = registry.detect(
        name="External effect",
        kind=CapabilityKind.ACTION,
        source_id=source.id,
        actor_id=owner.id,
        trace_id=uuid4(),
    )
    command = action_command()
    contract = command.contract.model_copy(
        update={
            "provider": ProviderReference(source_id=source.id, binding_id=binding.id, revision=1),
            "output_schema": ValueSchema(
                type="object",
                properties={"verified": ValueSchema(type="boolean")},
                required=("verified",),
            ),
            "verification": ResultVerification(field_path=("verified",), expected=True),
        }
    )
    registry.configure(capability.id, 1, contract, actor_id=owner.id, trace_id=uuid4())
    registry.review(capability.id, 1, actor_id=owner.id, trace_id=uuid4())
    registry.test(capability.id, 1, actor_id=owner.id, trace_id=uuid4())
    registry.publish(capability.id, 1, actor_id=owner.id, trace_id=uuid4())
    command = command.model_copy(
        update={
            "capability": CapabilityReference(capability_id=capability.id, version=1),
            "contract": contract,
            "service_identity_id": machine.id,
            "initiated_by": owner.id,
        }
    )
    grant = PermissionPolicy(
        uuid4(),
        role.id,
        PermissionDomain.BUSINESS,
        "action",
        "enterprise_capability",
        DecisionEffect.ALLOW,
        DataScope.EXPLICIT_RESOURCES,
        "TEST",
        (capability_resource_id(command.capability),),
        command.business_id,
        command.business_version_id,
    )
    access.replace_role_policies(
        PermissionDomain.BUSINESS,
        role.id,
        (grant,),
        expected_version=access.policy_snapshot().version,
        actor_id=owner.id,
    )
    egress = PostgresEgressRepository(dsn)
    stub_business(dsn, command.business_id)
    for scope in ("platform", "business", "deployment"):
        egress.save(
            EgressPolicy(
                id=uuid4(),
                revision=1,
                scope=scope,
                environment="TEST",
                business_id=command.business_id if scope != "platform" else None,
                deployment_id=command.deployment_id if scope == "deployment" else None,
                destinations=(source.id,),
                classifications=("Internal",),
            ),
            expected=None,
            actor_id=owner.id,
            trace_id=command.trace_id,
        )
    authority = CapabilityAuthorization(
        access,
        PostgresPrincipalDirectory(dsn),
        AuthorizationService(CasbinAuthorizationEngine()),
        egress,
    )
    monkeypatch.setenv("S4_TEST_PROVIDER_TOKEN", "synthetic-provider-only")
    permits = (
        NetworkPermit(
            source_id=source.id,
            environment="TEST",
            host="127.0.0.1",
            port=urlsplit(action_server).port or 80,
            addresses=("127.0.0.1",),
        ),
    )
    factory = GovernedProviderFactory(
        integrations,
        EnvironmentCredentialResolver({(credential, "TEST"): ("bearer", "S4_TEST_PROVIDER_TOKEN")}),
        permits=() if scenario == "unapproved_destination" else permits,
        protected_databases=("s1_identity_test",),
    )
    runtime = CapabilityRuntime(
        InvocationLedger(PostgresInvocationRepository(dsn)), registry, authority, factory
    )
    if scenario == "unapproved_destination":
        with pytest.raises(CapabilityConflict, match="destination_not_approved"):
            runtime.enqueue(command)
        return
    queued = runtime.enqueue(command)
    if scenario == "revoked":
        machines.revoke_assignment(assignment.id, owner.id)
    if scenario == "disabled":
        registry.disable(capability.id, 1, actor_id=owner.id, trace_id=uuid4())
    completed = runtime.dispatch(queued.id)
    expected = (
        "rejected"
        if scenario in ("revoked", "disabled")
        else ("result_unknown" if scenario == "unknown" else "verified")
    )
    assert completed.state == expected
    assert runtime.dispatch(queued.id) == completed
    with urlopen(action_server + "/state", timeout=2) as response:
        assert json.load(response) == {"effects": 0 if expected == "rejected" else 1}
