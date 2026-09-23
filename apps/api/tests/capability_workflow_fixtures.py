"""Public authoring + real PostgreSQL/HTTP governance; no synthetic publication/catalog."""

from dataclasses import dataclass
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from capability_fixtures import query_contract
from test_capability_workflow_definition import capability_blueprint_payload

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
from agent_platform_api.business.domain import Blueprint, ResourceKind
from agent_platform_api.business.proposals import Interview, SetMetadata
from agent_platform_api.business.service import ModelingService
from agent_platform_api.business.version import BusinessVersion
from agent_platform_api.capability.authorization import (
    CapabilityAuthorization,
    capability_resource_id,
)
from agent_platform_api.capability.contracts import (
    CapabilityReference,
    ProviderReference,
    ValueSchema,
)
from agent_platform_api.capability.domain import Capability, CapabilityKind
from agent_platform_api.capability.egress import EgressPolicy
from agent_platform_api.capability.invocation import InvocationLedger
from agent_platform_api.capability.modeling_catalog import EnterpriseResourceCatalog
from agent_platform_api.capability.runtime import CapabilityRuntime
from agent_platform_api.capability.service import CapabilityRegistry
from agent_platform_api.capability.testing import ContractTesting
from agent_platform_api.events.context import event_context
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.integrations.configuration import RestBinding
from agent_platform_api.integrations.credentials import EnvironmentCredentialResolver
from agent_platform_api.integrations.dispatcher import GovernedProviderFactory, NetworkPermit
from agent_platform_api.integrations.registry import IntegrationRegistry
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_machine import PostgresMachineDirectory
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.business_resources import PostgresModelingResourceCatalog
from agent_platform_api.persistence.capability_repository import PostgresCapabilityRepository
from agent_platform_api.persistence.capability_test_repository import (
    PostgresCapabilityTestRepository,
)
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.integration_repository import PostgresIntegrationRepository
from agent_platform_api.persistence.invocation_repository import PostgresInvocationRepository
from agent_platform_api.persistence.role_repository import (
    PostgresBusinessRoleRepository,
    PostgresPlatformRoleRepository,
)
from agent_platform_api.role.service import BusinessRoleService, PlatformRoleService


@dataclass
class WorkflowFixture:
    owner: UUID
    machine: UUID
    machine_role: UUID
    capability: Capability
    registry: CapabilityRegistry
    catalog: EnterpriseResourceCatalog
    version: BusinessVersion
    runtime: CapabilityRuntime
    access: PostgresAccessRepository
    egress: PostgresEgressRepository

    def grant_execution(self, deployment_id: UUID) -> None:
        self.access.replace_role_policies(
            PermissionDomain.BUSINESS,
            self.machine_role,
            (
                PermissionPolicy(
                    uuid4(),
                    self.machine_role,
                    PermissionDomain.BUSINESS,
                    "query",
                    "enterprise_capability",
                    DecisionEffect.ALLOW,
                    DataScope.EXPLICIT_RESOURCES,
                    "TEST",
                    (
                        capability_resource_id(
                            CapabilityReference(capability_id=self.capability.id, version=1)
                        ),
                    ),
                    self.version.business_id,
                    self.version.id,
                ),
            ),
            expected_version=self.access.policy_snapshot().version,
            actor_id=self.owner,
        )
        for scope in ("business", "deployment"):
            self.egress.save(
                EgressPolicy(
                    id=uuid4(),
                    revision=1,
                    scope=scope,
                    environment="TEST",
                    business_id=self.version.business_id,
                    deployment_id=deployment_id if scope == "deployment" else None,
                    destinations=(self.capability.source_id,),
                    classifications=("Internal",),
                ),
                expected=None,
                actor_id=self.owner,
                trace_id=uuid4(),
            )


def create_workflow_fixture(dsn: str, origin: str) -> WorkflowFixture:
    identities = IdentityService(PostgresIdentityRepository(dsn))
    owner = identities.create_platform_user()
    issuer = "https://workflow-capability.example.test"
    identities.register_identity_provider(name="Synthetic", issuer=issuer)
    identities.bind_identity(platform_user_id=owner.id, issuer=issuer, subject="owner")
    access = PostgresAccessRepository(dsn)
    access.bootstrap(owner.id, trusted_issuer=issuer)
    machine = identities.create_service_identity(name="Workflow integration machine")
    machine_role = BusinessRoleService(PostgresBusinessRoleRepository(dsn)).create_role(
        code="integration", name="Integration"
    )
    PostgresMachineDirectory(dsn).assign_role(machine.id, machine_role.id, owner.id)
    roles = PlatformRoleService(PostgresPlatformRoleRepository(dsn))
    reviewer = roles.create_role(code="reviewer", name="Reviewer")
    roles.assign_user(reviewer.id, owner.id)
    integrations = IntegrationRegistry(PostgresIntegrationRepository(dsn))
    source = integrations.create_source(
        name="Fixture source", kind="rest", actor_id=owner.id, trace_id=uuid4()
    )
    binding = RestBinding(
        id=uuid4(),
        revision=1,
        source_id=source.id,
        environment="TEST",
        origin=origin,
        path="/inventory",
        method="GET",
        approved_addresses=("127.0.0.1",),
    )
    integrations.bind(binding, actor_id=owner.id, trace_id=uuid4())
    providers = GovernedProviderFactory(
        integrations,
        EnvironmentCredentialResolver({}),
        permits=(
            NetworkPermit(
                source.id, "TEST", "127.0.0.1", urlsplit(origin).port or 80, ("127.0.0.1",)
            ),
        ),
        protected_databases=("s1_identity_test",),
    )
    registry = CapabilityRegistry(PostgresCapabilityRepository(dsn))
    candidate = registry.detect(
        name="Controlled inventory",
        kind=CapabilityKind.QUERY,
        source_id=source.id,
        actor_id=owner.id,
        trace_id=uuid4(),
    )
    reference = CapabilityReference(capability_id=candidate.id, version=1)
    contract = query_contract(source.id).model_copy(
        update={
            "provider": ProviderReference(source_id=source.id, binding_id=binding.id, revision=1),
            "output_schema": ValueSchema(
                type="object",
                properties={"available": ValueSchema(type="integer")},
                required=("available",),
            ),
        }
    )
    registry.configure(candidate.id, 1, contract, actor_id=owner.id, trace_id=uuid4())
    registry.review(candidate.id, 1, actor_id=owner.id, trace_id=uuid4())
    access.replace_role_policies(
        PermissionDomain.PLATFORM,
        reviewer.id,
        tuple(
            PermissionPolicy(
                uuid4(),
                reviewer.id,
                PermissionDomain.PLATFORM,
                action,
                "enterprise_capability",
                DecisionEffect.ALLOW,
                DataScope.EXPLICIT_RESOURCES,
                "TEST",
                (capability_resource_id(reference),),
            )
            for action in ("read", "test", "publish")
        ),
        expected_version=access.policy_snapshot().version,
        actor_id=owner.id,
    )
    egress = PostgresEgressRepository(dsn)
    egress.save(
        EgressPolicy(
            id=uuid4(),
            revision=1,
            scope="platform",
            environment="TEST",
            destinations=(source.id,),
            classifications=("Internal",),
        ),
        expected=None,
        actor_id=owner.id,
        trace_id=uuid4(),
    )
    authority = CapabilityAuthorization(
        access,
        PostgresPrincipalDirectory(dsn),
        AuthorizationService(CasbinAuthorizationEngine()),
        egress,
    )
    tests = PostgresCapabilityTestRepository(dsn)
    testing = ContractTesting(tests, registry, authority, providers)
    actor = Subject(owner.id, SubjectKind.HUMAN)
    run = testing.prepare(reference, inputs={}, actor=actor, request_id=uuid4(), trace_id=uuid4())
    assert testing.dispatch(run.id).state == "passed"
    testing.attach(run.id, actor=actor, trace_id=uuid4())
    published = testing.publish(reference, actor=actor, trace_id=uuid4())
    catalog = EnterpriseResourceCatalog(
        PostgresModelingResourceCatalog(dsn), registry, tests, authority, providers
    )
    modeling = ModelingService(PostgresBusinessRepository(dsn), catalog=catalog)
    data = capability_blueprint_payload()
    data["requirements"], data["bindings"] = [], []
    data["workflow"]["nodes"][1].pop("capability_requirement_id")
    data["workflow"]["nodes"][1]["capability_need"] = "Controlled inventory"
    field = uuid4()
    data["fields"] = [
        {
            "id": str(field),
            "name": "Count",
            "field_type": "integer",
            "source": {"kind": "PlatformOwned"},
        }
    ]
    data["statuses"] = [{"id": str(uuid4()), "code": "new", "label": "New", "initial": True}]
    node = data["runtime_definition"]["capability_nodes"][0]
    node.update(
        capability=reference.model_dump(mode="json"),
        contract=contract.model_dump(mode="json"),
        service_identity_id=str(machine.id),
        result_mapping={"fields": [{"source": ["available"], "target": str(field)}]},
    )
    with event_context(actor_id=owner.id, actor_kind="human", trace_id=uuid4()):
        business = modeling.create(
            Blueprint.model_validate(data), actor_id=owner.id, trace_id=uuid4()
        )
        proposal = modeling.propose(
            business.id,
            1,
            Interview(
                statement="Analyze controlled capability",
                operations=(SetMetadata(value=business.blueprint.metadata),),
            ),
            actor_id=owner.id,
            trace_id=uuid4(),
        )
        confirmed = modeling.confirm(
            business.id, proposal.id, 1, actor_id=owner.id, trace_id=uuid4()
        )
        requirement = confirmed.blueprint.requirements[0]
        assert requirement.kind == ResourceKind.CAPABILITY
        bound = modeling.bind(
            business.id,
            confirmed.revision,
            requirement.id,
            published.id,
            "1",
            actor_id=owner.id,
            trace_id=uuid4(),
        )
        payload = bound.blueprint.model_dump(mode="json")
        payload["workflow"]["revision"] += 1
        payload["workflow"]["nodes"][1]["capability_requirement_id"] = str(requirement.id)
        saved = modeling.save(
            business.id,
            bound.revision,
            Blueprint.model_validate(payload),
            actor_id=owner.id,
            trace_id=uuid4(),
        )
        version = modeling.freeze(business.id, saved.revision, actor_id=owner.id, trace_id=uuid4())
    return WorkflowFixture(
        owner.id,
        machine.id,
        machine_role.id,
        published,
        registry,
        catalog,
        version,
        CapabilityRuntime(
            InvocationLedger(PostgresInvocationRepository(dsn)), registry, authority, providers
        ),
        access,
        egress,
    )
