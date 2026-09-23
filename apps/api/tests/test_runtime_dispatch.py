from dataclasses import dataclass
from uuid import uuid4

import pytest
from business_fixtures import structurally_ready_blueprint
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.business.domain import Blueprint
from agent_platform_api.business.service import ModelingService
from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.role_repository import PostgresPlatformRoleRepository
from agent_platform_api.persistence.runtime_repository import PostgresRuntimeRepository
from agent_platform_api.role.service import PlatformRoleService
from agent_platform_api.runtime.authorization import RuntimeAuthorization
from agent_platform_api.runtime.dispatch import RuntimeDispatcher
from agent_platform_api.runtime.service import RuntimeService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@dataclass(frozen=True)
class ExternalError:
    code: str
    outcome_unknown: bool


@dataclass(frozen=True)
class ExternalRecord:
    id: str
    definition_id: str | None = None
    deployment_id: str | None = None
    key: str | None = None
    ended: bool | None = None
    business_key: str | None = None


@dataclass(frozen=True)
class ExternalResult:
    error: ExternalError | None = None
    records: tuple[ExternalRecord, ...] = ()


class ExternalEngine:
    """External system boundary only; production repositories/security are real."""

    def __init__(
        self, process_key: str, *, uncertain: bool = False, lost_start: bool = False
    ) -> None:
        self.process_key, self.uncertain = process_key, uncertain
        self.lost_start = lost_start
        self.deployments: list[str] = []
        self.instances: list[tuple[str, str]] = []

    def deploy(self, xml: str, trace_id: str) -> ExternalResult:
        identifier = "engine-" + str(len(self.deployments) + 1)
        self.deployments.append(identifier)
        if self.uncertain:
            return ExternalResult(error=ExternalError("engine_timeout", True))
        return ExternalResult(records=(ExternalRecord(identifier),))

    def definitions(self, deployment_id: str, trace_id: str) -> ExternalResult:
        return ExternalResult(
            records=(
                ExternalRecord("definition-1", deployment_id=deployment_id, key=self.process_key),
            )
        )

    def start(self, definition_id: str, business_key: str, trace_id: str) -> ExternalResult:
        self.instances.append((definition_id, business_key))
        if self.lost_start:
            return ExternalResult(error=ExternalError("engine_timeout", True))
        return ExternalResult(
            records=(
                ExternalRecord(
                    "process-1", definition_id=definition_id, business_key=business_key, ended=False
                ),
            )
        )

    def find_definitions(self, process_key: str, trace_id: str) -> ExternalResult:
        return ExternalResult(
            records=tuple(
                ExternalRecord("definition-1", deployment_id=identifier, key=self.process_key)
                for identifier in self.deployments
            )
        )

    def find_instances(
        self, definition_id: str, business_key: str, trace_id: str
    ) -> ExternalResult:
        return ExternalResult(
            records=tuple(
                ExternalRecord("process-1", definition_id=definition, business_key=key, ended=False)
                for definition, key in self.instances
                if (definition, key) == (definition_id, business_key)
            )
        )


@pytest.mark.parametrize("scenario", ["success", "unknown", "revoked", "ambient", "lost_start"])
def test_dispatch_is_currently_authorized_durable_and_never_blindly_repeats(
    runtime_database: str, scenario: str
) -> None:
    identities = IdentityService(PostgresIdentityRepository(runtime_database))
    administrator, actor = identities.create_platform_user(), identities.create_platform_user()
    identities.register_identity_provider(name="Synthetic", issuer="https://runtime.example.test")
    identities.bind_identity(
        platform_user_id=administrator.id, issuer="https://runtime.example.test", subject="admin"
    )
    access = PostgresAccessRepository(runtime_database)
    access.bootstrap(administrator.id, trusted_issuer="https://runtime.example.test")
    roles = PlatformRoleService(PostgresPlatformRoleRepository(runtime_database))
    role = roles.create_role(code="deployer", name="TEST deployer")
    roles.assign_user(role.id, actor.id)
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
    data.update(schema_version="2", runtime_definition={"human_tasks": [], "status_mappings": []})
    business = modeling.create(Blueprint.model_validate(data), actor_id=actor.id, trace_id=uuid4())
    version = modeling.freeze(business.id, 1, actor_id=actor.id, trace_id=uuid4())
    repo = PostgresRuntimeRepository(runtime_database)
    receipt = RuntimeService(repo, versions).deploy(
        business.id, version.id, actor_id=actor.id, key="deploy", trace_id=uuid4()
    )
    engine = ExternalEngine(
        repo.deployment(receipt.target_id).process_key,
        uncertain=scenario == "unknown",
        lost_start=scenario == "lost_start",
    )
    authorization = RuntimeAuthorization(
        access,
        PostgresPrincipalDirectory(runtime_database),
        AuthorizationService(CasbinAuthorizationEngine()),
    )
    if scenario == "revoked":
        identities.set_platform_user_status(actor.id, LifecycleStatus.DISABLED)
    dispatcher = RuntimeDispatcher(repo, engine, authorization)
    if scenario == "ambient":
        with repo.transaction(), pytest.raises(RuntimeError, match="standalone"):
            dispatcher.dispatch(receipt.id)
        assert engine.deployments == []
        assert repo.receipt(receipt.id).state == "pending"
        return
    assert [command.id for command in repo.pending_commands()] == [receipt.id]
    (result,) = dispatcher.run_once()
    assert (
        result.state
        == {
            "success": "succeeded",
            "unknown": "outcome_unknown",
            "revoked": "failed",
            "lost_start": "succeeded",
        }[scenario]
    )
    assert dispatcher.dispatch(receipt.id) == result
    if result.state in ("succeeded", "failed"):
        assert repo.pending_commands() == ()
    assert len(engine.deployments) == (0 if scenario == "revoked" else 1)
    persisted = PostgresRuntimeRepository(runtime_database)
    assert persisted.receipt(receipt.id) == result
    if scenario in ("success", "lost_start"):
        assert persisted.deployment(receipt.target_id).definition_id == "definition-1"
        from agent_platform_api.persistence.role_repository import PostgresBusinessRoleRepository
        from agent_platform_api.role.service import BusinessRoleService
        from agent_platform_api.runtime.domain import BusinessStart

        business_roles = BusinessRoleService(PostgresBusinessRoleRepository(runtime_database))
        business_role = business_roles.create_role(code="starter", name="Business starter")
        business_roles.assign_user(business_role.id, actor.id)
        access.replace_role_policies(
            PermissionDomain.BUSINESS,
            business_role.id,
            (
                PermissionPolicy(
                    uuid4(),
                    business_role.id,
                    PermissionDomain.BUSINESS,
                    "execute",
                    "business_resource",
                    DecisionEffect.ALLOW,
                    environment="TEST",
                    business_id=business.id,
                    business_version_id=version.id,
                ),
            ),
            expected_version=access.policy_state()[0],
            actor_id=administrator.id,
        )
        start = RuntimeService(repo, versions).start(
            BusinessStart(deployment_id=receipt.target_id, source="api", idempotency_key="start-1"),
            actor_id=actor.id,
            trace_id=uuid4(),
        )
        started = dispatcher.dispatch(start.id)
        if scenario == "lost_start":
            assert started.state == "outcome_unknown"
            assert dispatcher.dispatch(start.id) == started
            started = dispatcher.reconcile(start.id)
        assert started.state == "succeeded"
        assert dispatcher.dispatch(start.id) == started
        instance = repo.instance(start.target_id)
        assert engine.instances == [("definition-1", str(instance.id))]
        assert instance.process_instance_id == "process-1" and instance.workflow_state == "running"
        assert instance.business_status_id == version.blueprint.statuses[0].id
    else:
        assert persisted.deployment(receipt.target_id).definition_id is None
    if scenario == "unknown":
        engine.deployments.append("duplicate")
        assert dispatcher.reconcile(receipt.id) == result
        engine.deployments.pop()
        recovered = dispatcher.reconcile(receipt.id)
        assert recovered.state == "succeeded"
        assert repo.deployment(receipt.target_id).definition_id == "definition-1"
        assert len(engine.deployments) == 1
        assert dispatcher.reconcile(receipt.id) == recovered
    assert {event.id for event in persisted.events(receipt.target_id)} <= {
        event.id for event in persisted.outbox()
    }
