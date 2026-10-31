"""Public authoring + real PostgreSQL/HTTP governance; no synthetic publication/catalog."""

import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from capability_fixtures import query_contract
from test_capability_database_provider import FixtureDatabaseCredential, external_database_endpoint
from test_capability_http_action import SyntheticCredentials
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
from agent_platform_api.business.domain import Blueprint, DataField, Metadata, ResourceKind
from agent_platform_api.business.proposals import Interview, SetMetadata
from agent_platform_api.business.service import ModelingService
from agent_platform_api.business.version import BusinessVersion
from agent_platform_api.capability.authorization import (
    CapabilityAuthorization,
    capability_resource_id,
)
from agent_platform_api.capability.callback_types import CallbackEvent
from agent_platform_api.capability.callbacks import CallbackReceiptService
from agent_platform_api.capability.contracts import (
    CapabilityReference,
    EventContract,
    ProviderReference,
    ResultVerification,
    ValueSchema,
)
from agent_platform_api.capability.discovery import CapabilityDiscovery
from agent_platform_api.capability.domain import Capability, CapabilityKind
from agent_platform_api.capability.egress import EgressPolicy
from agent_platform_api.capability.invocation import InvocationLedger
from agent_platform_api.capability.mapping import FieldMapping, MappingDefinition
from agent_platform_api.capability.modeling_catalog import EnterpriseResourceCatalog
from agent_platform_api.capability.runtime import CapabilityRuntime
from agent_platform_api.capability.service import CapabilityRegistry
from agent_platform_api.capability.testing import ContractTesting
from agent_platform_api.events.context import event_context
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.integrations.configuration import CallbackBinding, PgBinding, RestBinding
from agent_platform_api.integrations.credentials import (
    CredentialMaterial,
    CredentialPort,
    EnvironmentCredentialResolver,
)
from agent_platform_api.integrations.dispatcher import GovernedProviderFactory, NetworkPermit
from agent_platform_api.integrations.domain import BindingConfiguration
from agent_platform_api.integrations.registry import IntegrationRegistry
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_machine import PostgresMachineDirectory
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.business_resources import PostgresModelingResourceCatalog
from agent_platform_api.persistence.callback_repository import PostgresCallbackRepository
from agent_platform_api.persistence.capability_repository import PostgresCapabilityRepository
from agent_platform_api.persistence.capability_test_repository import (
    PostgresCapabilityTestRepository,
)
from agent_platform_api.persistence.discovery_repository import PostgresDiscoveryRepository
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.integration_repository import PostgresIntegrationRepository
from agent_platform_api.persistence.invocation_repository import PostgresInvocationRepository
from agent_platform_api.persistence.role_repository import (
    PostgresBusinessRoleRepository,
    PostgresPlatformRoleRepository,
)
from agent_platform_api.role.service import BusinessRoleService, PlatformRoleService

EVENT_SECRET = "disposable-workflow-event-fixture-only"


class WorkflowEventCredentials:
    def resolve(self, credential_id: UUID, environment: str) -> CredentialMaterial:
        return CredentialMaterial(callback_secret=EVENT_SECRET)


def sign_event(body: bytes, timestamp: str) -> str:
    return hmac.new(
        EVENT_SECRET.encode(), timestamp.encode() + b"." + body, hashlib.sha256
    ).hexdigest()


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
    callbacks: CallbackReceiptService

    def grant_execution(self, deployment_id: UUID) -> None:
        self.access.replace_role_policies(
            PermissionDomain.BUSINESS,
            self.machine_role,
            (
                PermissionPolicy(
                    uuid4(),
                    self.machine_role,
                    PermissionDomain.BUSINESS,
                    {
                        CapabilityKind.ACTION: "action",
                        CapabilityKind.EVENT: "subscribe",
                        CapabilityKind.QUERY: "query",
                    }[self.capability.kind],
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

    def accept_event(self, dsn: str, invocation_id: UUID) -> None:
        invocation = self.runtime.ledger.get(invocation_id)
        body = (
            CallbackEvent(
                event_id=uuid4(),
                invocation_id=invocation_id,
                capability=invocation.command.capability,
                provider=invocation.command.contract.provider,
                environment="TEST",
                name="inventory.updated",
                output={"available": 7},
            )
            .model_dump_json()
            .encode()
        )
        timestamp = str(int(datetime.now(UTC).timestamp()))
        actor = Subject(self.machine, SubjectKind.SERVICE)
        denied = self.callbacks.receive(
            invocation_id,
            body=body,
            timestamp=timestamp,
            signature=sign_event(body, timestamp),
            actor=actor,
            trace_id=uuid4(),
            now_epoch=int(timestamp),
        )
        assert denied.state == "quarantined" and denied.code == "callback_access_denied"
        assert self.runtime.ledger.get(invocation_id).state == "awaiting_event"
        role = BusinessRoleService(PostgresBusinessRoleRepository(dsn)).create_role(
            code="callback-receiver", name="Callback receiver"
        )
        PostgresMachineDirectory(dsn).assign_role(self.machine, role.id, self.owner)
        self.access.replace_role_policies(
            PermissionDomain.BUSINESS,
            role.id,
            (
                PermissionPolicy(
                    uuid4(),
                    role.id,
                    PermissionDomain.BUSINESS,
                    "receive_event",
                    "capability_invocation",
                    DecisionEffect.ALLOW,
                    DataScope.EXPLICIT_RESOURCES,
                    "TEST",
                    (invocation_id,),
                    self.version.business_id,
                    self.version.id,
                ),
            ),
            expected_version=self.access.policy_snapshot().version,
            actor_id=self.owner,
        )
        from test_access_http import access_request, bearer

        from agent_platform_api.authentication import (
            AuthenticatedExternalIdentity,
            AuthenticationError,
        )
        from agent_platform_api.authorization.application import AccessApplication
        from agent_platform_api.main import create_app

        issuer = "https://workflow-capability.example.test"
        PostgresMachineDirectory(dsn).bind(self.machine, issuer, "callback", self.owner)

        class CallbackIdentityVerifier:
            def verify(self, token: str) -> AuthenticatedExternalIdentity:
                if token != "callback-token":
                    raise AuthenticationError()
                return AuthenticatedExternalIdentity(issuer, "callback")

        access = AccessApplication(
            self.access,
            PostgresPrincipalDirectory(dsn),
            CallbackIdentityVerifier(),
            AuthorizationService(CasbinAuthorizationEngine()),
        )
        app = create_app(access_application=access)
        app.state.capability_runtime = self.runtime
        app.state.capability_callbacks = self.callbacks
        payload = json.loads(body)
        wire_body = json.dumps(payload).encode()
        path = "/v1/capability-invocations/" + str(invocation_id) + "/callbacks"
        headers = [
            *bearer("callback-token"),
            (b"x-event-timestamp", timestamp.encode()),
            (b"x-event-signature", sign_event(wire_body, timestamp).encode()),
        ]
        assert access_request(app, "POST", path, payload)[0] == 401
        invalid_headers = [
            *bearer("callback-token"),
            (b"x-event-timestamp", timestamp.encode()),
            (b"x-event-signature", b"0" * 64),
        ]
        status, quarantined = access_request(app, "POST", path, payload, invalid_headers)
        assert status == 202 and isinstance(quarantined, dict), quarantined
        assert quarantined["state"] == "quarantined"
        assert PostgresCallbackRepository(dsn).get(UUID(quarantined["id"])).state == "quarantined"
        assert self.runtime.ledger.get(invocation_id).state == "awaiting_event"
        status, receipt = access_request(app, "POST", path, payload, headers)
        assert status == 202 and isinstance(receipt, dict), receipt
        assert receipt["state"] == "accepted"
        assert access_request(app, "POST", path, payload, headers) == (202, receipt)


def create_workflow_fixture(
    dsn: str,
    origin: str,
    *,
    external_database: tuple[str, str] | None = None,
    action: bool = False,
    event: bool = False,
    metadata: Metadata | None = None,
    additional_fields: tuple[DataField, ...] = (),
    result_name: str = "Count",
    discover: bool = False,
) -> WorkflowFixture:
    assert sum((action, event, external_database is not None)) <= 1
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
        name="Fixture source",
        kind="event" if event else ("postgresql" if external_database is not None else "rest"),
        actor_id=owner.id,
        trace_id=uuid4(),
    )
    binding: BindingConfiguration
    credentials: CredentialPort = EnvironmentCredentialResolver({})
    host = "127.0.0.1"
    port = urlsplit(origin).port or 80
    if event:
        credentials = WorkflowEventCredentials()
        binding = CallbackBinding(
            id=uuid4(),
            revision=1,
            source_id=source.id,
            environment="TEST",
            service_identity_id=machine.id,
            signing_credential_ref=uuid4(),
        )
    elif external_database is not None:
        database, username = external_database
        host, port = external_database_endpoint()
        credentials = FixtureDatabaseCredential()
        binding = PgBinding(
            id=uuid4(),
            revision=1,
            source_id=source.id,
            environment="TEST",
            host=host,
            port=port,
            database=database,
            username=username,
            credential_ref=uuid4(),
            approved_addresses=("127.0.0.1",),
            schema_name="public",
            table_name="inventory",
            columns=("available",),
            response_mapping=MappingDefinition(
                fields=(FieldMapping(source=("rows", 0, "available"), target="available"),)
            ),
        )
    else:
        if action:
            credentials = SyntheticCredentials()
        binding = RestBinding(
            id=uuid4(),
            revision=1,
            source_id=source.id,
            environment="TEST",
            origin=origin,
            path="/apply" if action else "/inventory",
            method="POST" if action else "GET",
            approved_addresses=("127.0.0.1",),
            authentication="bearer" if action else "none",
            credential_ref=uuid4() if action else None,
        )
    integrations.bind(binding, actor_id=owner.id, trace_id=uuid4())
    providers = GovernedProviderFactory(
        integrations,
        credentials,
        permits=(
            NetworkPermit(
                source.id,
                "TEST",
                host,
                port,
                ("127.0.0.1",),
                external_database[0] if external_database is not None else None,
            ),
        ),
        protected_databases=("s1_identity_test",),
    )
    registry = CapabilityRegistry(PostgresCapabilityRepository(dsn))
    if discover and not event:
        discovery = CapabilityDiscovery(
            integrations, registry, PostgresDiscoveryRepository(dsn), providers
        )
        discovered = (
            discovery.discover_database(
                ProviderReference(source_id=source.id, binding_id=binding.id, revision=1),
                actor_id=owner.id,
                trace_id=uuid4(),
            )
            if external_database is not None
            else discovery.discover_openapi(
                source.id,
                {
                    "openapi": "3.0.3",
                    "paths": {"/apply": {"post": {"operationId": "Controlled inventory"}}},
                },
                actor_id=owner.id,
                trace_id=uuid4(),
            )
        )
        assert len(discovered.candidates) == 1
        candidate = registry.get(discovered.candidates[0].capability_id, 1)
        assert discovery.history(source.id) == (discovered,)
    else:
        candidate = registry.detect(
            name="Controlled inventory",
            kind=CapabilityKind.EVENT
            if event
            else (CapabilityKind.ACTION if action else CapabilityKind.QUERY),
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
    if action:
        contract = contract.model_copy(
            update={
                "kind": "Action",
                "side_effect": "external_write",
                "authorization_action": "action",
                "risk": "high",
                "idempotency": "provider_key",
                "verification": ResultVerification(field_path=("verified",), expected=True),
                "output_schema": ValueSchema(
                    type="object",
                    properties={"verified": ValueSchema(type="boolean")},
                    required=("verified",),
                ),
            }
        )
    if event:
        contract = contract.model_copy(
            update={
                "kind": "Event",
                "side_effect": "external_event",
                "intent": "async",
                "authorization_action": "subscribe",
                "event": EventContract(name="inventory.updated"),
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
    if event:
        timestamp = str(int(datetime.now(UTC).timestamp()))
        body = json.dumps(
            {
                "purpose": "contract_test",
                "test_run_id": str(run.id),
                "event_id": str(uuid4()),
                "capability": reference.model_dump(mode="json"),
                "provider": contract.provider.model_dump(mode="json"),
                "environment": "TEST",
                "name": "inventory.updated",
                "output": {"available": 7},
            }
        ).encode()
        assert (
            testing.test_event(
                run.id,
                actor=actor,
                body=body,
                timestamp=timestamp,
                signature=sign_event(body, timestamp),
                now_epoch=int(timestamp),
                trace_id=uuid4(),
            ).state
            == "passed"
        )
    else:
        assert testing.dispatch(run.id).state == "passed"
    testing.attach(run.id, actor=actor, trace_id=uuid4())
    published = testing.publish(reference, actor=actor, trace_id=uuid4())
    catalog = EnterpriseResourceCatalog(
        PostgresModelingResourceCatalog(dsn), registry, tests, authority, providers
    )
    modeling = ModelingService(PostgresBusinessRepository(dsn), catalog=catalog)
    data = capability_blueprint_payload()
    if metadata is not None:
        data["metadata"] = metadata.model_dump(mode="json")
    data["requirements"], data["bindings"] = [], []
    data["workflow"]["nodes"][1].pop("capability_requirement_id")
    data["workflow"]["nodes"][1]["capability_need"] = "Controlled inventory"
    field = uuid4()
    data["fields"] = [
        {
            "id": str(field),
            "name": result_name,
            "field_type": "boolean" if action else "integer",
            "source": {"kind": "PlatformOwned"},
        }
    ]
    data["fields"].extend(value.model_dump(mode="json") for value in additional_fields)
    data["statuses"] = [{"id": str(uuid4()), "code": "new", "label": "New", "initial": True}]
    node = data["runtime_definition"]["capability_nodes"][0]
    node.update(
        capability=reference.model_dump(mode="json"),
        contract=contract.model_dump(mode="json"),
        service_identity_id=str(machine.id),
        result_mapping={
            "fields": [{"source": ["verified" if action else "available"], "target": str(field)}]
        },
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
        CallbackReceiptService(
            PostgresCallbackRepository(dsn),
            InvocationLedger(PostgresInvocationRepository(dsn)),
            registry,
            authority,
            providers,
        ),
    )
