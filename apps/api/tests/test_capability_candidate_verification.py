import json
from dataclasses import replace
from urllib.parse import urlsplit
from urllib.request import urlopen
from uuid import uuid4

import pytest
from capability_fixtures import query_contract
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_capability_current_authority import authority_database as authority_database
from test_capability_governed_testing import contract_test_database as contract_test_database
from test_capability_reconciliation import reconciliation_server as reconciliation_server
from test_capability_runtime import capability_runtime_database as capability_runtime_database

from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import (
    DataScope,
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    Subject,
    SubjectKind,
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
from agent_platform_api.capability.domain import CapabilityKind, CapabilityState
from agent_platform_api.capability.egress import EgressPolicy
from agent_platform_api.capability.errors import CapabilityConflict
from agent_platform_api.capability.mapping import FieldMapping, MappingDefinition
from agent_platform_api.capability.provider import ProviderRequest
from agent_platform_api.capability.service import CapabilityRegistry
from agent_platform_api.capability.testing import ContractTesting
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.integrations.configuration import RestBinding
from agent_platform_api.integrations.credentials import EnvironmentCredentialResolver
from agent_platform_api.integrations.dispatcher import GovernedProviderFactory, NetworkPermit
from agent_platform_api.integrations.registry import IntegrationRegistry
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.capability_repository import PostgresCapabilityRepository
from agent_platform_api.persistence.capability_test_repository import (
    PostgresCapabilityTestRepository,
)
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.integration_repository import PostgresIntegrationRepository
from agent_platform_api.persistence.role_repository import PostgresPlatformRoleRepository
from agent_platform_api.role.service import PlatformRoleService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.mark.parametrize(
    "scenario",
    [
        "verified",
        "foreign_correlation",
        "query_revoked",
        "query_disabled",
        "egress_tightened",
        "query_unavailable",
        "revoked_after_readback",
    ],
)
def test_candidate_action_verifies_by_exact_published_query_without_resending_write(
    contract_test_database: str,
    reconciliation_server: str,
    scenario: str,
) -> None:
    dsn = contract_test_database
    identities = IdentityService(PostgresIdentityRepository(dsn))
    owner = identities.create_platform_user()
    issuer = "https://candidate-readback.example.test"
    identities.register_identity_provider(name="Fixture", issuer=issuer)
    identities.bind_identity(platform_user_id=owner.id, issuer=issuer, subject="owner")
    actor = Subject(owner.id, SubjectKind.HUMAN)
    access = PostgresAccessRepository(dsn)
    access.bootstrap(owner.id, trusted_issuer=issuer)
    roles = PlatformRoleService(PostgresPlatformRoleRepository(dsn))
    role = roles.create_role(code="reviewer", name="Reviewer")
    roles.assign_user(role.id, owner.id)
    integrations = IntegrationRegistry(PostgresIntegrationRepository(dsn))
    source = integrations.create_source(
        name="Read-back fixture", kind="rest", actor_id=owner.id, trace_id=uuid4()
    )
    registry = CapabilityRegistry(PostgresCapabilityRepository(dsn))
    query_source = integrations.create_source(
        name="Read-back destination", kind="rest", actor_id=owner.id, trace_id=uuid4()
    )
    query = registry.detect(
        name="Find effect",
        kind=CapabilityKind.QUERY,
        source_id=query_source.id,
        actor_id=owner.id,
        trace_id=uuid4(),
    )
    action = registry.detect(
        name="Apply effect",
        kind=CapabilityKind.ACTION,
        source_id=source.id,
        actor_id=owner.id,
        trace_id=uuid4(),
    )
    query_ref, action_ref = (
        CapabilityReference(capability_id=value.id, version=1) for value in (query, action)
    )
    grants = tuple(
        PermissionPolicy(
            uuid4(),
            role.id,
            PermissionDomain.PLATFORM,
            verb,
            "enterprise_capability",
            DecisionEffect.ALLOW,
            DataScope.EXPLICIT_RESOURCES,
            "TEST",
            (capability_resource_id(reference),),
        )
        for reference in (query_ref, action_ref)
        for verb in ("test", "publish")
    )
    access.replace_role_policies(
        PermissionDomain.PLATFORM,
        role.id,
        grants,
        expected_version=access.policy_snapshot().version,
        actor_id=owner.id,
    )
    query_binding = RestBinding(
        id=uuid4(),
        revision=1,
        source_id=query_source.id,
        environment="TEST",
        origin=reconciliation_server,
        path="/lookup-foreign"
        if scenario == "foreign_correlation"
        else ("/lookup-lost" if scenario == "query_unavailable" else "/lookup"),
        approved_addresses=("127.0.0.1",),
    )
    action_binding = query_binding.model_copy(
        update={"id": uuid4(), "source_id": source.id, "path": "/apply", "method": "POST"}
    )
    for binding in (query_binding, action_binding):
        integrations.bind(binding, actor_id=owner.id, trace_id=uuid4())
    query_definition = query_contract(query_source.id).model_copy(
        update={
            "classification": "Public",
            "provider": ProviderReference(
                source_id=query_source.id, binding_id=query_binding.id, revision=1
            ),
            "input_schema": ValueSchema(
                type="object", properties={"key": ValueSchema(type="string")}, required=("key",)
            ),
            "output_schema": ValueSchema(
                type="object",
                properties={
                    "key": ValueSchema(type="string"),
                    "applied": ValueSchema(type="boolean"),
                },
                required=("key", "applied"),
            ),
        }
    )
    action_definition = query_contract(source.id).model_copy(
        update={
            "kind": "Action",
            "side_effect": "external_write",
            "risk": "high",
            "authorization_action": "action",
            "idempotency": "provider_key",
            "provider": ProviderReference(
                source_id=source.id, binding_id=action_binding.id, revision=1
            ),
            "output_schema": ValueSchema(
                type="object",
                properties={"applied": ValueSchema(type="boolean")},
                required=("applied",),
            ),
            "verification": ResultVerification(
                field_path=("applied",),
                expected=True,
                query=query_ref,
                query_input=MappingDefinition(
                    fields=(FieldMapping(source=("invocation_id",), target="key"),)
                ),
                query_output=MappingDefinition(
                    fields=(FieldMapping(source=("applied",), target="applied"),)
                ),
                query_correlation_path=("key",),
            ),
        }
    )
    egress = PostgresEgressRepository(dsn)
    egress.save(
        EgressPolicy(
            id=uuid4(),
            revision=1,
            scope="platform",
            environment="TEST",
            destinations=(source.id, query_source.id),
            classifications=("Public", "Internal"),
        ),
        expected=None,
        actor_id=owner.id,
        trace_id=uuid4(),
    )
    tests = PostgresCapabilityTestRepository(dsn)
    service = ContractTesting(
        tests,
        registry,
        CapabilityAuthorization(
            access,
            PostgresPrincipalDirectory(dsn),
            AuthorizationService(CasbinAuthorizationEngine()),
            egress,
        ),
        GovernedProviderFactory(
            integrations,
            EnvironmentCredentialResolver({}),
            permits=(
                NetworkPermit(
                    source.id,
                    "TEST",
                    "127.0.0.1",
                    urlsplit(reconciliation_server).port or 80,
                    ("127.0.0.1",),
                ),
                NetworkPermit(
                    query_source.id,
                    "TEST",
                    "127.0.0.1",
                    urlsplit(reconciliation_server).port or 80,
                    ("127.0.0.1",),
                ),
            ),
            protected_databases=("s1_identity_test",),
        ),
    )
    registry.configure(query.id, 1, query_definition, actor_id=owner.id, trace_id=uuid4())
    registry.review(query.id, 1, actor_id=owner.id, trace_id=uuid4())
    query_test = service.prepare(
        query_ref,
        inputs={"key": "absent-fixture-effect"},
        actor=actor,
        request_id=uuid4(),
        trace_id=uuid4(),
    )
    assert service.dispatch(query_test.id).state == "passed"
    service.attach(query_test.id, actor=actor, trace_id=uuid4())
    assert (
        service.publish(query_ref, actor=actor, trace_id=uuid4()).state is CapabilityState.PUBLISHED
    )
    registry.configure(action.id, 1, action_definition, actor_id=owner.id, trace_id=uuid4())
    registry.review(action.id, 1, actor_id=owner.id, trace_id=uuid4())
    queued = service.prepare(
        action_ref, inputs={}, actor=actor, request_id=uuid4(), trace_id=uuid4()
    )
    assert queued.verification_contract == query_definition
    with pytest.raises(CapabilityConflict):
        tests.save(
            queued.model_copy(
                update={"revision": 2, "state": "dispatching", "verification_contract": None}
            ),
            1,
        )
    if scenario == "revoked_after_readback":
        claimed = tests.save(queued.model_copy(update={"revision": 2, "state": "dispatching"}), 1)
        write_result = service.providers.resolve(action_definition).execute(
            action_definition,
            ProviderRequest(
                invocation_id=queued.id,
                trace_id=queued.trace_id,
                idempotency_key=str(queued.id),
                input={},
            ),
        )
        proof = service.providers.resolve(query_definition).execute(
            query_definition,
            ProviderRequest(
                invocation_id=queued.id,
                trace_id=queued.trace_id,
                idempotency_key="verify-test." + str(queued.id),
                input={"key": str(queued.id)},
            ),
        )
        assert proof.outcome == "response" and proof.output == {
            "key": str(queued.id),
            "applied": True,
        }
    if scenario in ("query_revoked", "revoked_after_readback"):
        access.replace_role_policies(
            PermissionDomain.PLATFORM,
            role.id,
            tuple(
                replace(p, id=uuid4())
                for p in grants
                if capability_resource_id(query_ref) not in p.resource_ids
            ),
            expected_version=access.policy_snapshot().version,
            actor_id=owner.id,
        )
    if scenario == "query_disabled":
        registry.disable(query.id, 1, actor_id=owner.id, trace_id=uuid4())
    if scenario == "egress_tightened":
        egress.save(
            EgressPolicy(
                id=uuid4(),
                revision=1,
                scope="platform",
                environment="TEST",
                destinations=(query_source.id,),
                classifications=("Internal",),
                effect="deny",
            ),
            expected=None,
            actor_id=owner.id,
            trace_id=uuid4(),
        )
    result = (
        service.observe(
            claimed.id, expected_revision=claimed.revision, result=write_result, query_result=proof
        )
        if scenario == "revoked_after_readback"
        else service.dispatch(queued.id)
    )
    expected = (
        "passed"
        if scenario == "verified"
        else (
            "result_unknown"
            if scenario in ("foreign_correlation", "query_unavailable", "revoked_after_readback")
            else "rejected"
        )
    )
    assert result.state == expected
    assert service.dispatch(queued.id) == result
    with urlopen(reconciliation_server + "/state", timeout=2) as response:
        external = json.load(response)
    assert external["writes"] == (
        1
        if scenario
        in ("verified", "foreign_correlation", "query_unavailable", "revoked_after_readback")
        else 0
    )
    assert external["effects"] == external["writes"]
    assert result.output == ({"applied": True} if scenario == "verified" else {})
    assert tests.get(result.id) == result
    if scenario == "revoked_after_readback":
        assert not access.list_audits()[-1].allowed
    if scenario != "verified":
        if scenario == "foreign_correlation":
            attached = service.attach(result.id, actor=actor, trace_id=uuid4())
            assert attached.test_evidence is not None and not attached.test_evidence.passed
        with pytest.raises(CapabilityConflict):
            service.publish(action_ref, actor=actor, trace_id=uuid4())
        return
    assert result.verification_contract == query_definition
    assert result.observation is not None and result.observation.output["key"] == str(result.id)
    service.attach(result.id, actor=actor, trace_id=uuid4())
    assert (
        service.publish(action_ref, actor=actor, trace_id=uuid4()).state
        is CapabilityState.PUBLISHED
    )
