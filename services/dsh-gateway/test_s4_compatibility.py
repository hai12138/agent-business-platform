"""S4 real public authorization/ledger + isolated DSH adapter. No S4 domain edits."""

from dataclasses import asdict
from uuid import uuid4

import pytest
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
    ResultVerification,
    ValueSchema,
)
from agent_platform_api.capability.domain import CapabilityKind
from agent_platform_api.capability.egress import EgressPolicy
from agent_platform_api.capability.invocation import InvocationLedger
from agent_platform_api.capability.runtime import CapabilityRuntime
from agent_platform_api.capability.service import CapabilityRegistry
from agent_platform_api.dsh.adapter import ToolBinding
from agent_platform_api.dsh.provider import DshCapabilityProvider
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_machine import PostgresMachineDirectory
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.capability_repository import (
    PostgresCapabilityRepository,
)
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository
from agent_platform_api.persistence.identity_repository import (
    PostgresIdentityRepository,
)
from agent_platform_api.persistence.invocation_repository import (
    PostgresInvocationRepository,
)
from agent_platform_api.persistence.role_repository import (
    PostgresBusinessRoleRepository,
)
from agent_platform_api.role.service import BusinessRoleService
from capability_fixtures import ControlledContractTest, query_contract
from test_access_postgres import database as database
from test_capability_current_authority import authority_database as authority_database
from test_capability_invocation import action_command
from test_capability_runtime import (
    capability_runtime_database as capability_runtime_database,
)


@pytest.mark.parametrize("mode", ["query", "action"])
def test_s4_authorized_runtime_uses_gateway_without_changing_domain(
    capability_runtime_database,
    gateway_factory,
    mode,
):
    dsn = capability_runtime_database
    identities = IdentityService(PostgresIdentityRepository(dsn))
    owner = identities.create_platform_user()
    identities.register_identity_provider(
        name="Gate fixture", issuer="https://dsh.example.test"
    )
    identities.bind_identity(
        platform_user_id=owner.id, issuer="https://dsh.example.test", subject="owner"
    )
    access = PostgresAccessRepository(dsn)
    access.bootstrap(owner.id, trusted_issuer="https://dsh.example.test")
    machine = identities.create_service_identity(name="Gate runtime")
    role = BusinessRoleService(PostgresBusinessRoleRepository(dsn)).create_role(
        code="gate", name="Gate"
    )
    machines = PostgresMachineDirectory(dsn)
    machines.assign_role(machine.id, role.id, owner.id)
    registry = CapabilityRegistry(
        PostgresCapabilityRepository(dsn), ControlledContractTest()
    )
    source, trace = uuid4(), uuid4()
    candidate = registry.detect(
        name="Gate conformance",
        kind=CapabilityKind(mode.capitalize()),
        source_id=source,
        actor_id=owner.id,
        trace_id=trace,
    )
    base = query_contract(source) if mode == "query" else action_command().contract
    output_name = "value" if mode == "query" else "accepted"
    output_type = "string" if mode == "query" else "boolean"
    contract = base.model_copy(
        update={
            "provider": base.provider.model_copy(update={"source_id": source}),
            "input_schema": ValueSchema(
                type="object",
                properties={"value": ValueSchema(type="string")},
                required=("value",),
            ),
            "output_schema": ValueSchema(
                type="object",
                properties={output_name: ValueSchema(type=output_type)},
                required=(output_name,),
            ),
            "verification": None
            if mode == "query"
            else ResultVerification(field_path=("accepted",), expected=True),
        }
    )
    registry.configure(candidate.id, 1, contract, actor_id=owner.id, trace_id=trace)
    registry.review(candidate.id, 1, actor_id=owner.id, trace_id=trace)
    registry.test(candidate.id, 1, actor_id=owner.id, trace_id=trace)
    registry.publish(candidate.id, 1, actor_id=owner.id, trace_id=trace)
    command = action_command().model_copy(
        update={
            "capability": CapabilityReference(capability_id=candidate.id, version=1),
            "contract": contract,
            "service_identity_id": machine.id,
            "initiated_by": owner.id,
            "input": {"value": "real-dsh"},
            "trace_id": trace,
        }
    )
    grant = PermissionPolicy(
        uuid4(),
        role.id,
        PermissionDomain.BUSINESS,
        mode,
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
    for scope in ("platform", "business", "deployment"):
        egress.save(
            EgressPolicy(
                id=uuid4(),
                revision=1,
                scope=scope,
                environment="TEST",
                business_id=command.business_id if scope != "platform" else None,
                deployment_id=command.deployment_id if scope == "deployment" else None,
                destinations=(contract.provider.source_id,),
                classifications=("Internal",),
            ),
            expected=None,
            actor_id=owner.id,
            trace_id=trace,
        )
    authority = CapabilityAuthorization(
        access,
        PostgresPrincipalDirectory(dsn),
        AuthorizationService(CasbinAuthorizationEngine()),
        egress,
    )
    binding = ToolBinding(str(candidate.id), "1", mode, f"conformance_{mode}")
    endpoint, key = gateway_factory([asdict(binding)])
    ledger = InvocationLedger(PostgresInvocationRepository(dsn))

    class Factory:
        def resolve(self, selected):
            assert selected.digest() == contract.digest()
            return provider

    runtime = CapabilityRuntime(ledger, registry, authority, Factory())
    provider = DshCapabilityProvider(
        endpoint,
        key,
        binding=binding,
        contract_digest=contract.digest(),
        authorize_invocation=runtime.require_current,
    )
    queued = runtime.enqueue(command)
    final = runtime.dispatch(queued.id)
    assert final.state == "verified"
    assert final.output == (
        {"value": "real-dsh"} if mode == "query" else {"accepted": True}
    )
    assert runtime.dispatch(queued.id) == final
    second = runtime.enqueue(
        command.model_copy(update={"idempotency_key": "revocation-check"})
    )
    access.replace_role_policies(
        PermissionDomain.BUSINESS,
        role.id,
        (),
        expected_version=access.policy_snapshot().version,
        actor_id=owner.id,
    )
    assert runtime.dispatch(second.id).state == "rejected"
