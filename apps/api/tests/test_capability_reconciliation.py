import json
from collections.abc import Iterator
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import parse_qs, urlsplit
from urllib.request import urlopen
from uuid import UUID, uuid4

import pytest
from capability_fixtures import ControlledContractTest, query_contract
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_capability_current_authority import authority_database as authority_database
from test_capability_invocation import action_command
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
from agent_platform_api.authorization.errors import AccessDeniedError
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
from agent_platform_api.capability.mapping import FieldMapping, MappingDefinition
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
from agent_platform_api.persistence.capability_repository import PostgresCapabilityRepository
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.integration_repository import PostgresIntegrationRepository
from agent_platform_api.persistence.invocation_repository import PostgresInvocationRepository
from agent_platform_api.persistence.role_repository import PostgresBusinessRoleRepository
from agent_platform_api.role.service import BusinessRoleService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def reconciliation_server() -> Iterator[str]:
    effects: dict[str, object] = {}
    writes: list[str] = []
    compensations: set[str] = set()
    reads: dict[str, int] = {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            pass

        def respond(self, status: int, payload: object) -> None:
            encoded = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def do_POST(self) -> None:
            key = self.headers.get("Idempotency-Key", "")
            writes.append(key)
            if self.path == "/compensate":
                payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                original = payload["originalKey"]
                if original in effects:
                    compensations.add(original)
                self.respond(200, {"applied": original in compensations})
                return
            effects.setdefault(
                key, json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            )
            self.respond(503, {"applied": True})

        def do_GET(self) -> None:
            if self.path == "/state":
                self.respond(
                    200,
                    {
                        "writes": len(writes),
                        "effects": len(effects),
                        "compensated": len(compensations),
                        "reads": sum(reads.values()),
                    },
                )
            else:
                key = parse_qs(urlsplit(self.path).query)["key"][0]
                reads[key] = reads.get(key, 0) + 1
                if (
                    (self.path.startswith("/lookup-lost") and key in effects)
                    or self.path.startswith("/lookup-exhausted")
                    or (self.path.startswith("/lookup-retry") and reads[key] <= 2)
                ):
                    self.respond(503, {"unavailable": True})
                    return
                self.respond(
                    200,
                    {
                        "key": "foreign-effect" if self.path.startswith("/lookup-foreign") else key,
                        "applied": key in effects,
                    },
                )

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def _seed_tenant(dsn: str, business_id: UUID, machine_id: UUID, owner_id: UUID) -> None:
    """Production always has the business row and tenant-bound principals; model that here.

    One root organization is the tenant of the business, of the worker's service identity and
    (through a membership) of the acting human, so the worker still takes the real tenant check.
    """
    import psycopg

    from agent_platform_api.organization.service import OrganizationService
    from agent_platform_api.persistence.organization_repository import (
        PostgresOrganizationRepository,
    )

    organizations = OrganizationService(PostgresOrganizationRepository(dsn))
    tenant = organizations.create_organization(name="Tenant", code="reconcile-tenant").id
    unit = organizations.create_organization_unit(
        organization_id=tenant, parent_id=None, name="Unit", code="unit", sort_order=0
    )
    organizations.add_membership(
        platform_user_id=owner_id,
        organization_unit_id=unit.id,
        membership_type="employee",
        is_primary=True,
    )
    with psycopg.connect(dsn, autocommit=True) as connection:
        connection.execute("CREATE SCHEMA IF NOT EXISTS platform_business")
        connection.execute(
            "CREATE TABLE IF NOT EXISTS platform_business.businesses "
            "(id uuid PRIMARY KEY, tenant_id uuid NOT NULL)"
        )
        connection.execute(
            "INSERT INTO platform_business.businesses (id, tenant_id) VALUES (%s, %s)",
            (business_id, tenant),
        )
        connection.execute(
            "UPDATE platform_identity.service_identities SET tenant_id = %s WHERE id = %s",
            (tenant, machine_id),
        )


@pytest.fixture
def reconciliation_operation_database(capability_runtime_database: str) -> Iterator[str]:
    from agent_platform_api.persistence.capability_operation_migrations import (
        CapabilityOperationMigrationRunner,
    )

    runner = CapabilityOperationMigrationRunner(capability_runtime_database)
    runner.up()
    try:
        yield capability_runtime_database
    finally:
        runner.down()
        import psycopg

        with psycopg.connect(capability_runtime_database, autocommit=True) as connection:
            connection.execute("DROP TABLE IF EXISTS platform_business.businesses")


@pytest.mark.parametrize(
    "scenario",
    [
        "denied",
        "verified",
        "query_revoked",
        "disabled",
        "egress_tightened",
        "compensation",
        "query_retry",
        "query_exhausted",
        "queued_verification",
        "queued_revoked",
        "queued_source_disabled",
        "queued_machine_revoked",
        "operation_compensation",
    ],
)
def test_reconcile_requires_independent_grant_and_real_readback_never_rewrites_action(
    capability_runtime_database: str,
    reconciliation_operation_database: str,
    reconciliation_server: str,
    scenario: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dsn = capability_runtime_database
    identities = IdentityService(PostgresIdentityRepository(dsn))
    owner = identities.create_platform_user()
    issuer = "https://reconcile.example.test"
    identities.register_identity_provider(name="Synthetic", issuer=issuer)
    identities.bind_identity(platform_user_id=owner.id, issuer=issuer, subject="owner")
    access = PostgresAccessRepository(dsn)
    access.bootstrap(owner.id, trusted_issuer=issuer)
    machine = identities.create_service_identity(name="Worker")
    roles = BusinessRoleService(PostgresBusinessRoleRepository(dsn))
    worker = roles.create_role(code="worker", name="Worker")
    operator = roles.create_role(code="reconcile", name="Reconciliation operator")
    roles.assign_user(operator.id, owner.id)
    PostgresMachineDirectory(dsn).assign_role(machine.id, worker.id, owner.id)
    integrations = IntegrationRegistry(PostgresIntegrationRepository(dsn))
    source = integrations.create_source(
        name="Controlled source", kind="rest", actor_id=owner.id, trace_id=uuid4()
    )
    registry = CapabilityRegistry(PostgresCapabilityRepository(dsn), ControlledContractTest())
    query = registry.detect(
        name="Read effect",
        kind=CapabilityKind.QUERY,
        source_id=source.id,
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
    query_ref = CapabilityReference(capability_id=query.id, version=1)
    action_ref = CapabilityReference(capability_id=action.id, version=1)
    compensation = registry.detect(
        name="Counter effect",
        kind=CapabilityKind.ACTION,
        source_id=source.id,
        actor_id=owner.id,
        trace_id=uuid4(),
    )
    compensation_ref = CapabilityReference(capability_id=compensation.id, version=1)
    query_binding = RestBinding(
        id=uuid4(),
        revision=1,
        source_id=source.id,
        environment="TEST",
        origin=reconciliation_server,
        path={"query_retry": "/lookup-retry", "query_exhausted": "/lookup-exhausted"}.get(
            scenario, "/lookup"
        ),
        approved_addresses=("127.0.0.1",),
    )
    action_binding = query_binding.model_copy(
        update={"id": uuid4(), "path": "/write", "method": "POST"}
    )
    for binding in (query_binding, action_binding):
        integrations.bind(binding, actor_id=owner.id, trace_id=uuid4())
    compensation_binding = action_binding.model_copy(update={"id": uuid4(), "path": "/compensate"})
    integrations.bind(compensation_binding, actor_id=owner.id, trace_id=uuid4())
    query_spec = query_contract(source.id).model_copy(
        update={
            "max_query_retries": 2 if scenario in ("query_retry", "query_exhausted") else 0,
            "provider": ProviderReference(
                source_id=source.id, binding_id=query_binding.id, revision=1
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
    command = action_command()
    compensation_spec = command.contract.model_copy(
        update={
            "provider": ProviderReference(
                source_id=source.id, binding_id=compensation_binding.id, revision=1
            ),
            "input_schema": ValueSchema(
                type="object",
                properties={"originalKey": ValueSchema(type="string")},
                required=("originalKey",),
            ),
        }
    )
    action_spec = command.contract.model_copy(
        update={
            "compensatable": True,
            "compensation": compensation_ref,
            "compensation_input": MappingDefinition(
                fields=(FieldMapping(source=("invocation_id",), target="originalKey"),)
            ),
            "provider": ProviderReference(
                source_id=source.id, binding_id=action_binding.id, revision=1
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
    # Catalog setup is synthetic; external effect/read-back and S1 decisions below are real.
    for item, spec in (
        (query, query_spec),
        (action, action_spec),
        (compensation, compensation_spec),
    ):
        registry.configure(item.id, 1, spec, actor_id=owner.id, trace_id=uuid4())
        registry.review(item.id, 1, actor_id=owner.id, trace_id=uuid4())
        registry.test(item.id, 1, actor_id=owner.id, trace_id=uuid4())
        registry.publish(item.id, 1, actor_id=owner.id, trace_id=uuid4())
    command = command.model_copy(
        update={
            "capability": action_ref,
            "contract": action_spec,
            "service_identity_id": machine.id,
            "initiated_by": owner.id,
        }
    )
    _seed_tenant(dsn, command.business_id, machine.id, owner.id)
    grants = tuple(
        PermissionPolicy(
            uuid4(),
            worker.id,
            PermissionDomain.BUSINESS,
            operation,
            "enterprise_capability",
            DecisionEffect.ALLOW,
            DataScope.EXPLICIT_RESOURCES,
            "TEST",
            (capability_resource_id(reference),),
            command.business_id,
            command.business_version_id,
        )
        for operation, reference in (("action", action_ref), ("query", query_ref))
    )
    access.replace_role_policies(
        PermissionDomain.BUSINESS,
        worker.id,
        grants,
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
                destinations=(source.id,),
                classifications=("Internal",),
            ),
            expected=None,
            actor_id=owner.id,
            trace_id=uuid4(),
        )
    runtime = CapabilityRuntime(
        InvocationLedger(PostgresInvocationRepository(dsn)),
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
            ),
            protected_databases=("s1_identity_test",),
        ),
    )
    queued = runtime.enqueue(command)
    held = runtime.dispatch(queued.id)
    assert held.state == "result_unknown"
    grant = PermissionPolicy(
        uuid4(),
        operator.id,
        PermissionDomain.BUSINESS,
        "reconcile",
        "capability_invocation",
        DecisionEffect.ALLOW,
        DataScope.EXPLICIT_RESOURCES,
        "TEST",
        (held.id,),
        command.business_id,
        command.business_version_id,
    )
    if scenario != "denied":
        access.replace_role_policies(
            PermissionDomain.BUSINESS,
            operator.id,
            (grant,),
            expected_version=access.policy_snapshot().version,
            actor_id=owner.id,
        )
    if scenario == "query_revoked":
        access.replace_role_policies(
            PermissionDomain.BUSINESS,
            worker.id,
            (replace(grants[0], id=uuid4()),),
            expected_version=access.policy_snapshot().version,
            actor_id=owner.id,
        )
    if scenario == "disabled":
        registry.disable(query.id, 1, actor_id=owner.id, trace_id=uuid4())
    if scenario == "egress_tightened":
        policy = next(item for item in egress.policies() if item.scope == "deployment")
        egress.save(
            policy.model_copy(update={"revision": 2, "classifications": ("Public",)}),
            expected=1,
            actor_id=owner.id,
            trace_id=uuid4(),
        )
    if scenario not in (
        "verified",
        "compensation",
        "query_retry",
        "query_exhausted",
        "queued_verification",
        "queued_revoked",
        "queued_source_disabled",
        "queued_machine_revoked",
        "operation_compensation",
    ):
        with pytest.raises((AccessDeniedError, CapabilityConflict)):
            runtime.reconcile(
                held.id,
                actor=Subject(owner.id, SubjectKind.HUMAN),
                expected_revision=held.revision,
                attempt_id=uuid4(),
                trace_id=uuid4(),
            )
        assert runtime.ledger.get(held.id) == held
        assert any(item.action == "reconcile" for item in access.list_audits())
    else:
        if scenario.startswith("queued_"):
            from test_access_http import access_request, bearer

            from agent_platform_api.authentication import (
                AuthenticatedExternalIdentity,
                AuthenticationError,
            )
            from agent_platform_api.authorization.application import AccessApplication
            from agent_platform_api.capability.operations import CapabilityOperations
            from agent_platform_api.main import create_app
            from agent_platform_api.persistence.capability_operation_repository import (
                PostgresCapabilityOperationRepository,
            )

            operations = CapabilityOperations(PostgresCapabilityOperationRepository(dsn), runtime)
            actor = Subject(owner.id, SubjectKind.HUMAN)
            request_id = uuid4()

            class OperatorVerifier:
                def verify(self, token: str) -> AuthenticatedExternalIdentity:
                    if token != "operator-token":
                        raise AuthenticationError()
                    return AuthenticatedExternalIdentity(issuer, "owner")

            monkeypatch.setenv("PLATFORM_DATABASE_URL", dsn)
            monkeypatch.setenv("PLATFORM_CAPABILITY_RUNTIME", "enabled")
            monkeypatch.setenv(
                "PLATFORM_INTEGRATION_SETTINGS",
                json.dumps(
                    {
                        "network_permits": [
                            {
                                "source_id": str(source.id),
                                "environment": "TEST",
                                "host": "127.0.0.1",
                                "port": urlsplit(reconciliation_server).port,
                                "addresses": ["127.0.0.1"],
                            }
                        ]
                    }
                ),
            )
            app = create_app(
                access_application=AccessApplication(
                    access,
                    PostgresPrincipalDirectory(dsn),
                    OperatorVerifier(),
                    AuthorizationService(CasbinAuthorizationEngine()),
                )
            )
            path = "/v1/capability-invocations/" + str(held.id)
            body = {"request_id": str(request_id), "expected_revision": held.revision}
            assert access_request(app, "POST", path + "/reconcile", body)[0] == 401
            assert (
                access_request(app, "POST", path + "/compensate", body, bearer("operator-token"))[0]
                == 403
            )
            status, response = access_request(
                app, "POST", path + "/reconcile", body, bearer("operator-token")
            )
            assert status == 202, response
            from agent_platform_api.capability.operations import CapabilityOperation

            queued_operation = CapabilityOperation.model_validate(response)
            assert queued_operation.actor == actor
            assert queued_operation.state == "queued"
            assert access_request(
                app, "POST", path + "/reconcile", body, bearer("operator-token")
            ) == (202, queued_operation.model_dump(mode="json"))
            assert (
                access_request(
                    app,
                    "POST",
                    path + "/reconcile",
                    {**body, "actor": str(owner.id)},
                    bearer("operator-token"),
                )[0]
                == 422
            )
            assert (
                access_request(
                    app,
                    "POST",
                    path + "/reconcile",
                    {**body, "expected_revision": held.revision + 1},
                    bearer("operator-token"),
                )[0]
                == 409
            )
            operation_path = path + "/operations/" + str(queued_operation.id)
            assert (
                access_request(app, "GET", operation_path, headers=bearer("operator-token"))[0]
                == 403
            )
            access.replace_role_policies(
                PermissionDomain.BUSINESS,
                operator.id,
                (replace(grant, id=uuid4()), replace(grant, id=uuid4(), action="read")),
                expected_version=access.policy_snapshot().version,
                actor_id=owner.id,
            )
            assert access_request(app, "GET", operation_path, headers=bearer("operator-token")) == (
                200,
                queued_operation.model_dump(mode="json"),
            )
            assert (
                operations.prepare(
                    held.id,
                    kind="reconcile",
                    actor=actor,
                    expected_revision=held.revision,
                    request_id=request_id,
                    trace_id=uuid4(),
                )
                == queued_operation
            )
            with urlopen(reconciliation_server + "/state", timeout=2) as response:
                assert json.load(response)["reads"] == 0
            if scenario == "queued_revoked":
                access.replace_role_policies(
                    PermissionDomain.BUSINESS,
                    operator.id,
                    (),
                    expected_version=access.policy_snapshot().version,
                    actor_id=owner.id,
                )
            if scenario == "queued_source_disabled":
                integrations.disable_source(
                    source.id, source.revision, actor_id=owner.id, trace_id=uuid4()
                )
            if scenario == "queued_machine_revoked":
                access.replace_role_policies(
                    PermissionDomain.BUSINESS,
                    worker.id,
                    (),
                    expected_version=access.policy_snapshot().version,
                    actor_id=owner.id,
                )
            import os
            import subprocess
            import sys

            worker_process = subprocess.run(
                [sys.executable, "-m", "agent_platform_api.capability.operation_worker"],
                env={**os.environ, "PYTHONPATH": "apps/api"},
                capture_output=True,
                text=True,
                timeout=30,
            )
            assert worker_process.returncode == 0, worker_process.stdout + worker_process.stderr
            completed = operations.repository.get(queued_operation.id)
            if scenario != "queued_verification":
                assert completed.state == "rejected" and completed.result_invocation_id is None
                assert operations.dispatch(queued_operation.id) == completed
                assert runtime.ledger.get(held.id) == held
                with urlopen(reconciliation_server + "/state", timeout=2) as response:
                    assert json.load(response) == {
                        "writes": 1,
                        "effects": 1,
                        "compensated": 0,
                        "reads": 0,
                    }
                return
            assert completed.state == "completed" and completed.result_state == "verified"
            assert completed.result_invocation_id == held.id
            assert operations.dispatch(queued_operation.id) == completed
            result = runtime.ledger.get(held.id)
        else:
            result = runtime.reconcile(
                held.id,
                actor=Subject(owner.id, SubjectKind.HUMAN),
                expected_revision=held.revision,
                attempt_id=uuid4(),
                trace_id=uuid4(),
            )
        if scenario == "query_exhausted":
            assert result == held
        else:
            assert result.state == "verified" and result.output == {"applied": True}
        assert runtime.ledger.events(held.id)[-1].related_invocation_id is not None
        if scenario in ("query_retry", "query_exhausted"):
            proof_id = runtime.ledger.events(held.id)[-1].related_invocation_id
            assert proof_id is not None
            retries = [
                item
                for item in runtime.ledger.events(proof_id)
                if item.operation == "invocation.query_retry"
            ]
            assert len(retries) == 2
            assert all(
                item.observation is not None and item.observation.code == "http_rejected"
                for item in retries
            )
        if scenario in ("compensation", "operation_compensation"):
            actor = Subject(owner.id, SubjectKind.HUMAN)
            # The existing Action and reconcile grants do not imply compensate permission.
            with pytest.raises(AccessDeniedError):
                runtime.compensate(
                    result.id, actor=actor, expected_revision=result.revision, trace_id=uuid4()
                )
            access.replace_role_policies(
                PermissionDomain.BUSINESS,
                operator.id,
                (replace(grant, id=uuid4()), replace(grant, id=uuid4(), action="compensate")),
                expected_version=access.policy_snapshot().version,
                actor_id=owner.id,
            )
            # The machine also needs an independent grant for the exact compensation capability.
            with pytest.raises(AccessDeniedError):
                runtime.compensate(
                    result.id, actor=actor, expected_revision=result.revision, trace_id=uuid4()
                )
            access.replace_role_policies(
                PermissionDomain.BUSINESS,
                worker.id,
                tuple(replace(item, id=uuid4()) for item in grants)
                + (
                    replace(
                        grants[0],
                        id=uuid4(),
                        resource_ids=(capability_resource_id(compensation_ref),),
                    ),
                ),
                expected_version=access.policy_snapshot().version,
                actor_id=owner.id,
            )
            if scenario == "operation_compensation":
                from agent_platform_api.capability.operations import CapabilityOperations
                from agent_platform_api.persistence.capability_operation_repository import (
                    PostgresCapabilityOperationRepository,
                )

                operations = CapabilityOperations(
                    PostgresCapabilityOperationRepository(dsn), runtime
                )
                counter_operation = operations.prepare(
                    result.id,
                    kind="compensate",
                    actor=actor,
                    expected_revision=result.revision,
                    request_id=uuid4(),
                    trace_id=uuid4(),
                )
                assert (
                    counter_operation.state == "queued" and runtime.ledger.get(result.id) == result
                )
                with urlopen(reconciliation_server + "/state", timeout=2) as response:
                    assert json.load(response)["compensated"] == 0
                (completed_counter,) = operations.run_once()
                assert completed_counter.id == counter_operation.id
                assert (
                    completed_counter.state == "completed"
                    and completed_counter.result_state == "verified"
                )
                assert completed_counter.result_invocation_id is not None
                counter = runtime.ledger.get(completed_counter.result_invocation_id)
                assert operations.dispatch(counter_operation.id) == completed_counter
            else:
                counter = runtime.compensate(
                    result.id, actor=actor, expected_revision=result.revision, trace_id=uuid4()
                )
            assert counter.state == "verified"
            assert counter.command.capability == compensation_ref
            assert (
                runtime.compensate(
                    result.id, actor=actor, expected_revision=result.revision, trace_id=uuid4()
                )
                == counter
            )
            assert runtime.ledger.get(result.id) == result
    with urlopen(reconciliation_server + "/state", timeout=2) as response:
        assert json.load(response) == {
            "writes": 2 if scenario in ("compensation", "operation_compensation") else 1,
            "effects": 1,
            "compensated": 1 if scenario in ("compensation", "operation_compensation") else 0,
            "reads": 3
            if scenario in ("query_retry", "query_exhausted")
            else (
                1
                if scenario
                in ("verified", "compensation", "queued_verification", "operation_compensation")
                else 0
            ),
        }
