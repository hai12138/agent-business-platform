"""Explicit real REST gate; not collected by the ordinary API test suite."""

import os
from uuid import uuid4

from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.business.domain import Blueprint
from agent_platform_api.business.service import ModelingService
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.business_repository import (
    PostgresBusinessRepository,
)
from agent_platform_api.persistence.identity_repository import (
    PostgresIdentityRepository,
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
from business_fixtures import structurally_ready_blueprint
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_runtime_postgres import runtime_database as runtime_database
from workflow_adapter import WorkflowEngineAdapter


def test_frozen_version_deploys_and_starts_through_real_platform_dispatch(
    runtime_database: str,
) -> None:
    identities = IdentityService(PostgresIdentityRepository(runtime_database))
    administrator, actor = (
        identities.create_platform_user(),
        identities.create_platform_user(),
    )
    identities.register_identity_provider(name="Synthetic", issuer="https://runtime.example.test")
    identities.bind_identity(
        platform_user_id=administrator.id,
        issuer="https://runtime.example.test",
        subject="admin",
    )
    access = PostgresAccessRepository(runtime_database)
    access.bootstrap(administrator.id, trusted_issuer="https://runtime.example.test")
    platform_roles = PlatformRoleService(PostgresPlatformRoleRepository(runtime_database))
    role = platform_roles.create_role(code="deployer", name="TEST deployer")
    platform_roles.assign_user(role.id, actor.id)
    access.replace_role_policies(
        PermissionDomain.PLATFORM,
        role.id,
        (
            PermissionPolicy(
                uuid4(),
                role.id,
                PermissionDomain.PLATFORM,
                "deploy",
                "workflow_deployment",
                DecisionEffect.ALLOW,
                environment="TEST",
            ),
        ),
        expected_version=1,
        actor_id=administrator.id,
    )
    versions = PostgresBusinessRepository(runtime_database)
    modeling = ModelingService(versions)
    data = structurally_ready_blueprint().model_dump(mode="json")
    data.update(
        schema_version="2",
        runtime_definition={"human_tasks": [], "status_mappings": []},
    )
    business = modeling.create(Blueprint.model_validate(data), actor_id=actor.id, trace_id=uuid4())
    version = modeling.freeze(business.id, 1, actor_id=actor.id, trace_id=uuid4())
    roles = BusinessRoleService(PostgresBusinessRoleRepository(runtime_database))
    starter = roles.create_role(code="starter", name="Starter")
    roles.assign_user(starter.id, actor.id)
    access.replace_role_policies(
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
                business_id=business.id,
                business_version_id=version.id,
            ),
        ),
        expected_version=2,
        actor_id=administrator.id,
    )
    repo = PostgresRuntimeRepository(runtime_database)
    runtime = RuntimeService(repo, versions)
    engine = WorkflowEngineAdapter(
        os.environ["S3_FLOWABLE_URL"],
        os.environ["S3_FLOWABLE_USER"],
        os.environ["S3_FLOWABLE_PASSWORD"],
    )
    authorizer = RuntimeAuthorization(
        access,
        PostgresPrincipalDirectory(runtime_database),
        AuthorizationService(CasbinAuthorizationEngine()),
    )
    dispatcher = RuntimeDispatcher(repo, engine, authorizer)
    command = runtime.deploy(
        business.id, version.id, actor_id=actor.id, key="deploy", trace_id=uuid4()
    )
    deployed = dispatcher.dispatch(command.id)
    assert deployed.state == "succeeded", deployed
    mapping = repo.deployment(command.target_id)
    assert mapping.definition_id and mapping.engine_deployment_id
    start = runtime.start(
        BusinessStart(deployment_id=mapping.id, source="api", idempotency_key="start"),
        actor_id=actor.id,
        trace_id=uuid4(),
    )
    started = dispatcher.dispatch(start.id)
    assert started.state == "succeeded", started
    assert dispatcher.dispatch(start.id) == started
    instance = PostgresRuntimeRepository(runtime_database).instance(start.target_id)
    assert instance.process_instance_id and instance.definition_id == mapping.definition_id
    observed = engine.instance(instance.process_instance_id, str(uuid4()), history=True)
    assert observed.error is None and len(observed.records) == 1
    assert observed.records[0].definition_id == mapping.definition_id and observed.records[0].ended
    assert instance.workflow_state == "completed"
    assert instance.business_status_id == version.blueprint.statuses[0].id
    assert versions.version(business.id, version.id) == version
