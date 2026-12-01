from collections.abc import Iterator
from uuid import uuid4

import pytest
from tenant_fixtures import stub_business
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_capability_invocation import action_command

from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import (
    DataScope,
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.capability.authorization import (
    CapabilityAuthorization,
    capability_resource_id,
)
from agent_platform_api.capability.egress import EgressPolicy
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_machine import PostgresMachineDirectory
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.egress_migrations import EgressMigrationRunner
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.role_repository import PostgresBusinessRoleRepository
from agent_platform_api.role.service import BusinessRoleService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def authority_database(database: str) -> Iterator[str]:  # noqa: F811
    runner = EgressMigrationRunner(database)
    runner.up()
    try:
        yield database
    finally:
        runner.down()


def test_current_machine_grant_and_tightened_egress_are_rechecked(authority_database: str) -> None:
    dsn = authority_database
    identities = IdentityService(PostgresIdentityRepository(dsn))
    owner = identities.create_platform_user()
    identities.register_identity_provider(name="Synthetic", issuer="https://s4.example.test")
    identities.bind_identity(
        platform_user_id=owner.id, issuer="https://s4.example.test", subject="owner"
    )
    access = PostgresAccessRepository(dsn)
    access.bootstrap(owner.id, trusted_issuer="https://s4.example.test")
    machine = identities.create_service_identity(name="Integration worker")
    role = BusinessRoleService(PostgresBusinessRoleRepository(dsn)).create_role(
        code="s4-worker", name="Worker"
    )
    machines = PostgresMachineDirectory(dsn)
    assignment = machines.assign_role(machine.id, role.id, owner.id)
    command = action_command().model_copy(
        update={"service_identity_id": machine.id, "initiated_by": owner.id}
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
    authority = CapabilityAuthorization(
        access,
        PostgresPrincipalDirectory(dsn),
        AuthorizationService(CasbinAuthorizationEngine()),
        egress,
    )
    with pytest.raises(AccessDeniedError):
        authority.require_execution(command)
    policies = tuple(
        EgressPolicy(
            id=uuid4(),
            revision=1,
            scope=scope,
            environment="TEST",
            business_id=command.business_id if scope != "platform" else None,
            deployment_id=command.deployment_id if scope == "deployment" else None,
            destinations=(command.contract.provider.source_id,),
            classifications=("Internal",),
        )
        for scope in ("platform", "business", "deployment")
    )
    stub_business(dsn, command.business_id)
    for policy in policies:
        egress.save(policy, expected=None, actor_id=owner.id, trace_id=command.trace_id)
    assert authority.require_execution(command).allowed
    # The role grant for version 1 does not grant version 2.
    with pytest.raises(AccessDeniedError):
        authority.require_execution(
            command.model_copy(
                update={"capability": command.capability.model_copy(update={"version": 2})}
            )
        )
    egress.save(
        policies[2].model_copy(update={"revision": 2, "classifications": ("Public",)}),
        expected=1,
        actor_id=owner.id,
        trace_id=command.trace_id,
    )
    with pytest.raises(AccessDeniedError):
        authority.require_execution(command)
    egress.save(
        policies[2].model_copy(update={"revision": 3}),
        expected=2,
        actor_id=owner.id,
        trace_id=command.trace_id,
    )
    assert authority.require_execution(command).allowed
    machines.revoke_assignment(assignment.id, owner.id)
    with pytest.raises(AccessDeniedError):
        authority.require_execution(command)
    with pytest.raises(AccessDeniedError):
        authority.require_execution(command.model_copy(update={"service_identity_id": owner.id}))
    assert len(egress.events()) == 5
