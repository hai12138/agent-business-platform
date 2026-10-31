# Pytest requires these fixture imports to remain explicit module re-exports.
# ruff: noqa: PLC0414
"""Real governed publication/Business freeze/Flowable Query continuation, owned TEST only."""

import os
from uuid import uuid4

import pytest
from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.capability.workflow import WorkflowCapabilityService
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.business_repository import (
    PostgresBusinessRepository,
)
from agent_platform_api.persistence.capability_workflow_repository import (
    PostgresCapabilityWorkflowRepository,
)
from agent_platform_api.persistence.role_repository import (
    PostgresBusinessRoleRepository,
    PostgresPlatformRoleRepository,
)
from agent_platform_api.persistence.runtime_repository import PostgresRuntimeRepository
from agent_platform_api.role.service import BusinessRoleService, PlatformRoleService
from agent_platform_api.runtime.authorization import RuntimeAuthorization
from agent_platform_api.runtime.dispatch import RuntimeDispatcher
from agent_platform_api.runtime.domain import BusinessStart
from agent_platform_api.runtime.service import RuntimeService
from capability_workflow_fixtures import WorkflowFixture, create_workflow_fixture
from test_access_postgres import database as database
from test_capability_current_authority import authority_database as authority_database
from test_capability_database_provider import external_database as external_database
from test_capability_governed_testing import (
    contract_test_database as contract_test_database,
)
from test_capability_http_action import action_server as action_server
from test_capability_http_provider import (
    controlled_http_source as controlled_http_source,
)
from test_capability_modeling_catalog import bridge_database as bridge_database
from test_capability_runtime import (
    capability_runtime_database as capability_runtime_database,
)
from workflow_adapter import EngineError, EngineResult, WorkflowEngineAdapter


@pytest.mark.parametrize(
    "scenario", ["verified", "response_lost", "revoked", "foreign_resume", "worker"]
)
def test_real_governed_query_resumes_once_and_revocation_holds_verified_result(
    bridge_database: str,
    controlled_http_source: str,
    scenario: str,
) -> None:
    dsn = bridge_database
    fixture = create_workflow_fixture(dsn, controlled_http_source)
    assert_real_workflow(dsn, fixture, scenario, 7)


def test_real_database_query_publishes_freezes_and_resumes_workflow(
    bridge_database: str,
    external_database: tuple[str, str],
) -> None:
    fixture = create_workflow_fixture(bridge_database, "", external_database=external_database)
    assert_real_workflow(bridge_database, fixture, "verified", 7)


def test_real_api_action_verifies_external_effect_and_resumes_once(
    bridge_database: str,
    action_server: str,
) -> None:
    import json
    from urllib.request import urlopen

    fixture = create_workflow_fixture(bridge_database, action_server, action=True)
    # The approved candidate test itself writes once in the isolated TEST provider.
    with urlopen(action_server + "/state", timeout=2) as response:
        assert json.load(response) == {"effects": 1}
    assert_real_workflow(bridge_database, fixture, "verified", True)
    # Repeated Workflow dispatch must not create another external operation.
    with urlopen(action_server + "/state", timeout=2) as response:
        assert json.load(response) == {"effects": 2}


@pytest.mark.parametrize("scenario", ["event", "event_worker"])
def test_real_event_waits_for_authorized_signed_callback_before_resume(
    bridge_database: str,
    scenario: str,
) -> None:
    from agent_platform_api.persistence.callback_migrations import (
        CallbackMigrationRunner,
    )

    migration = CallbackMigrationRunner(bridge_database)
    migration.up()
    try:
        fixture = create_workflow_fixture(bridge_database, "", event=True)
        assert_real_workflow(bridge_database, fixture, scenario, 7)
    finally:
        migration.down()


def assert_real_workflow(
    dsn: str, fixture: WorkflowFixture, scenario: str, expected_result: int | bool
) -> None:
    version = fixture.version
    deploy_roles = PlatformRoleService(PostgresPlatformRoleRepository(dsn))
    deployer = deploy_roles.create_role(code="deployer", name="Deployer")
    deploy_roles.assign_user(deployer.id, fixture.owner)
    fixture.access.replace_role_policies(
        PermissionDomain.PLATFORM,
        deployer.id,
        (
            PermissionPolicy(
                uuid4(),
                deployer.id,
                PermissionDomain.PLATFORM,
                "deploy",
                "workflow_deployment",
                DecisionEffect.ALLOW,
                environment="TEST",
            ),
        ),
        expected_version=fixture.access.policy_snapshot().version,
        actor_id=fixture.owner,
    )
    start_roles = BusinessRoleService(PostgresBusinessRoleRepository(dsn))
    starter = start_roles.create_role(code="starter", name="Starter")
    start_roles.assign_user(starter.id, fixture.owner)
    fixture.access.replace_role_policies(
        PermissionDomain.BUSINESS,
        starter.id,
        (
            PermissionPolicy(
                uuid4(),
                starter.id,
                PermissionDomain.BUSINESS,
                "execute",
                "business_resource",
                DecisionEffect.ALLOW,
                environment="TEST",
                business_id=version.business_id,
                business_version_id=version.id,
            ),
        ),
        expected_version=fixture.access.policy_snapshot().version,
        actor_id=fixture.owner,
    )
    engine = WorkflowEngineAdapter(
        os.environ["S3_FLOWABLE_URL"],
        os.environ["S3_FLOWABLE_USER"],
        os.environ["S3_FLOWABLE_PASSWORD"],
    )
    runtime = PostgresRuntimeRepository(dsn)
    versions = PostgresBusinessRepository(dsn)
    service = RuntimeService(runtime, versions)
    dispatcher = RuntimeDispatcher(
        runtime,
        engine,
        RuntimeAuthorization(
            fixture.access,
            PostgresPrincipalDirectory(dsn),
            AuthorizationService(CasbinAuthorizationEngine()),
        ),
    )
    deployment = service.deploy(
        version.business_id,
        version.id,
        actor_id=fixture.owner,
        key="deploy",
        trace_id=uuid4(),
    )
    assert dispatcher.dispatch(deployment.id).state == "succeeded"
    fixture.grant_execution(deployment.target_id)
    start = service.start(
        BusinessStart(deployment_id=deployment.target_id, source="api", idempotency_key="start"),
        actor_id=fixture.owner,
        trace_id=uuid4(),
    )
    assert dispatcher.dispatch(start.id).state == "succeeded"

    if scenario in ("worker", "event_worker"):
        import json
        import subprocess
        import sys
        from pathlib import Path
        from urllib.parse import urlsplit

        from agent_platform_api.integrations.configuration import (
            CallbackBinding,
            RestBinding,
        )
        from agent_platform_api.integrations.registry import IntegrationRegistry
        from agent_platform_api.persistence.integration_repository import (
            PostgresIntegrationRepository,
        )
        from capability_workflow_fixtures import EVENT_SECRET

        contract = fixture.capability.contract
        assert contract is not None
        binding = IntegrationRegistry(PostgresIntegrationRepository(dsn)).resolve(
            contract.provider.binding_id, contract.provider.revision, "TEST"
        )
        assert isinstance(binding, (RestBinding, CallbackBinding))
        settings = (
            {
                "network_permits": [
                    {
                        "source_id": str(binding.source_id),
                        "environment": "TEST",
                        "host": "127.0.0.1",
                        "port": urlsplit(binding.origin).port,
                        "addresses": ["127.0.0.1"],
                    }
                ]
            }
            if isinstance(binding, RestBinding)
            else {
                "credentials": [
                    {
                        "id": str(binding.signing_credential_ref),
                        "environment": "TEST",
                        "kind": "callback_secret",
                        "variable": "S4_WORKER_EVENT_TEST_SECRET",
                    }
                ]
            }
        )
        environment = {
            **os.environ,
            "PLATFORM_DATABASE_URL": dsn,
            "FLOWABLE_REST_URL": os.environ["S3_FLOWABLE_URL"],
            "FLOWABLE_ADMIN_USER": os.environ["S3_FLOWABLE_USER"],
            "FLOWABLE_ADMIN_PASSWORD": os.environ["S3_FLOWABLE_PASSWORD"],
            "PLATFORM_CAPABILITY_RUNTIME": "enabled",
            "PLATFORM_INTEGRATION_SETTINGS": json.dumps(settings),
            "S4_WORKER_EVENT_TEST_SECRET": EVENT_SECRET,
        }
        for attempt in range(3):
            outcome = subprocess.run(
                [sys.executable, str(Path(__file__).with_name("worker.py"))],
                env=environment,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            assert outcome.returncode == 0, outcome.stdout
            if scenario == "event_worker" and attempt == 0:
                assert runtime.instance(start.target_id).workflow_state == "running"
                assert runtime.instance(start.target_id).fields == {}
                (pending,) = PostgresCapabilityWorkflowRepository(dsn).list(start.target_id)
                assert pending.state == "waiting"
                assert fixture.runtime.ledger.get(pending.invocation_id).state == "awaiting_event"
                fixture.accept_event(dsn, pending.invocation_id)
        assert runtime.instance(start.target_id).workflow_state == "completed"
        assert runtime.instance(start.target_id).fields == {str(version.blueprint.fields[0].id): 7}
        (link,) = PostgresCapabilityWorkflowRepository(dsn).list(start.target_id)
        assert link.state == "resumed"
        assert (
            sum(e.event_type == "capability.resumed" for e in runtime.events(start.target_id)) == 1
        )
        return

    class LostResponseEngine(WorkflowEngineAdapter):
        def resume_execution(
            self, execution_id: str, marker: str, command_id: str, trace_id: str
        ) -> EngineResult:
            result = super().resume_execution(execution_id, marker, command_id, trace_id)
            assert result.error is None
            return EngineResult(trace_id, error=EngineError("injected_response_loss", True))

    selected = (
        LostResponseEngine(
            os.environ["S3_FLOWABLE_URL"],
            os.environ["S3_FLOWABLE_USER"],
            os.environ["S3_FLOWABLE_PASSWORD"],
        )
        if scenario == "response_lost"
        else engine
    )
    repository = PostgresCapabilityWorkflowRepository(dsn)
    bridge = WorkflowCapabilityService(runtime, versions, repository, fixture.runtime, selected)
    (occurrence,) = bridge.synchronize(start.target_id)
    assert bridge.synchronize(start.target_id) == (occurrence,)
    if scenario == "foreign_resume":
        from agent_platform_api.capability.errors import CapabilityConflict

        assert (
            engine.resume_execution(
                occurrence.execution_id,
                "platform_capability_foreign",
                str(uuid4()),
                str(uuid4()),
            ).error
            is None
        )
        with pytest.raises(CapabilityConflict, match="workflow_wait_not_current"):
            bridge.dispatch(occurrence.id)
        assert fixture.runtime.ledger.get(occurrence.invocation_id).state == "queued"
        assert repository.get(occurrence.id).state == "waiting"
        return
    before = runtime.instance(start.target_id)
    assert before.process_instance_id is not None
    if scenario == "revoked":
        assert fixture.runtime.dispatch(occurrence.invocation_id).state == "verified"
        fixture.access.replace_role_policies(
            PermissionDomain.BUSINESS,
            fixture.machine_role,
            (),
            expected_version=fixture.access.policy_snapshot().version,
            actor_id=fixture.owner,
        )
        with pytest.raises(AccessDeniedError):
            bridge.dispatch(occurrence.id)
        assert repository.get(occurrence.id).state == "waiting"
        assert runtime.instance(start.target_id).fields == {}
        assert engine.waiting_activities(before.process_instance_id, str(uuid4())).total == 1
        return
    result = bridge.dispatch(occurrence.id)
    if scenario == "event":
        assert result.state == "waiting"
        assert fixture.runtime.ledger.get(occurrence.invocation_id).state == "awaiting_event"
        assert runtime.instance(start.target_id).fields == {}
        assert engine.waiting_activities(before.process_instance_id, str(uuid4())).total == 1
        fixture.accept_event(dsn, occurrence.invocation_id)
        result = bridge.dispatch(occurrence.id)
    assert result.state == "resumed"
    assert fixture.runtime.ledger.get(occurrence.invocation_id).state == "verified"
    assert bridge.dispatch(occurrence.id) == result
    assert runtime.instance(start.target_id).fields == {
        str(version.blueprint.fields[0].id): expected_result
    }
    history = engine.instance(before.process_instance_id, str(uuid4()), history=True)
    assert history.error is None and history.records[0].ended
    assert sum(e.event_type == "capability.resumed" for e in runtime.events(start.target_id)) == 1
    assert bridge.synchronize(start.target_id) == ()
    from agent_platform_api.persistence.runtime_observations import (
        PostgresRuntimeObservations,
    )
    from agent_platform_api.runtime.observation import RuntimeObserver

    unconnected = RuntimeObserver(runtime, versions, PostgresRuntimeObservations(dsn), engine)
    assert (
        unconnected.synchronize(start.target_id).error_code
        == "engine_capability_history_unverified"
    )
    assert runtime.instance(start.target_id).workflow_state == "running"
    observer = RuntimeObserver(
        runtime,
        versions,
        PostgresRuntimeObservations(dsn),
        engine,
        capability_history=repository,
    )
    assert observer.synchronize(start.target_id).error_code is None
    assert runtime.instance(start.target_id).workflow_state == "completed"
