"""Memory persistence and a synthetic engine; no live PROD or database operations."""

from contextlib import nullcontext
from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest
from business_fixtures import structurally_ready_blueprint
from fake_platform_transaction import fake_platform_transaction
from test_runtime_dispatch import ExternalEngine

from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    PrincipalFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.repository import PolicySnapshot
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.business.domain import Blueprint
from agent_platform_api.business.readiness import Readiness
from agent_platform_api.business.version import BusinessVersion, snapshot_hash
from agent_platform_api.runtime.authorization import RuntimeAuthorization
from agent_platform_api.runtime.dispatch import RuntimeDispatcher
from agent_platform_api.runtime.domain import BusinessStart, RuntimeConflict
from agent_platform_api.runtime.environment import WorkflowEnvironment, WorkflowExecutionBinding
from agent_platform_api.runtime.service import RuntimeService


class MemoryStore:
    def __init__(self) -> None:
        data = structurally_ready_blueprint().model_dump(mode="json")
        data.update(
            schema_version="2", runtime_definition={"human_tasks": [], "status_mappings": []}
        )
        version = BusinessVersion(
            id=uuid4(),
            business_id=uuid4(),
            revision=1,
            blueprint=Blueprint.model_validate(data),
            dependencies=(),
            readiness=Readiness(
                facts=(), design_ready=True, test_ready=True, evidence_origin="synthetic"
            ),
            actor_id=uuid4(),
            trace_id=uuid4(),
            frozen_at=datetime.now(UTC),
            integrity_hash="",
        )
        self.frozen = version.model_copy(
            update={"integrity_hash": snapshot_hash(version.model_dump(mode="json"))}
        )
        self.deployments: dict[UUID, Any] = {}
        self.instances: dict[UUID, Any] = {}
        self.commands: dict[UUID, Any] = {}
        self.transitions: list[str] = []

    def transaction(self) -> Any:
        return fake_platform_transaction()

    def require_dispatch_boundary(self) -> None:
        pass

    def version(self, business: UUID, version: UUID) -> BusinessVersion:
        assert (business, version) == (self.frozen.business_id, self.frozen.id)
        return self.frozen

    def existing(self, actor: UUID, key: str) -> Any:
        return next(
            (r for r in self.commands.values() if (r.actor_id, r.key) == (actor, key)), None
        )

    def receipt(self, identifier: UUID) -> Any:
        return self.commands[identifier]

    def pending_commands(self, *, after_id: UUID | None = None) -> tuple[Any, ...]:
        return tuple(
            r
            for r in self.commands.values()
            if r.state in ("pending", "dispatching", "outcome_unknown")
            and (after_id is None or r.id > after_id)
        )[:100]

    def deployment(self, identifier: UUID) -> Any:
        return self.deployments[identifier]

    def instance(self, identifier: UUID) -> Any:
        return self.instances[identifier]

    def store_deployment(self, deployment: Any, receipt: Any) -> None:
        self.deployments[deployment.id] = deployment
        self.commands[receipt.id] = receipt

    def store_instance(self, instance: Any, receipt: Any) -> None:
        self.instances[instance.id] = instance
        self.commands[receipt.id] = receipt

    def admission(self, identifier: UUID) -> None:
        return None

    def advance(self, receipt: Any, state: str, **fields: Any) -> Any:
        self.transitions.append(state)
        result = receipt.model_copy(
            update={
                "state": state,
                "revision": receipt.revision + 1,
                "error_code": fields.get("error_code"),
            }
        )
        self.commands[receipt.id] = result
        if fields.get("deployment_id"):
            value = self.deployments[receipt.target_id]
            self.deployments[value.id] = value.model_copy(
                update={
                    "engine_deployment_id": fields["deployment_id"],
                    "definition_id": fields["definition_id"],
                }
            )
        if fields.get("process_instance_id"):
            value = self.instances[receipt.target_id]
            self.instances[value.id] = value.model_copy(
                update={
                    "process_instance_id": fields["process_instance_id"],
                    "workflow_state": "running",
                }
            )
        return result


def graph(environment: WorkflowEnvironment = "TEST") -> Any:
    store: Any = MemoryStore()
    subject = Subject(uuid4(), SubjectKind.HUMAN)
    platform, business = uuid4(), uuid4()
    policies = (
        PermissionPolicy(
            uuid4(),
            platform,
            PermissionDomain.PLATFORM,
            "deploy",
            "workflow_deployment",
            DecisionEffect.ALLOW,
            environment=environment,
        ),
        PermissionPolicy(
            uuid4(),
            business,
            PermissionDomain.BUSINESS,
            "execute",
            "business_resource",
            DecisionEffect.ALLOW,
            environment=environment,
            business_id=store.frozen.business_id,
            business_version_id=store.frozen.id,
        ),
    )
    audits: list[Any] = []
    access: Any = SimpleNamespace(
        transaction=nullcontext,
        policy_snapshot=lambda: PolicySnapshot(1, policies, True),
        append_audit=audits.append,
        append_audits=audits.extend,
    )
    directory: Any = SimpleNamespace(
        principal=lambda actor: PrincipalFacts(
            actor, True, platform_roles=(platform,), business_roles=(business,)
        )
    )
    authority = RuntimeAuthorization(
        access, directory, AuthorizationService(CasbinAuthorizationEngine())
    )
    service = RuntimeService(store, store, environment=environment)
    command = service.deploy(
        store.frozen.business_id,
        store.frozen.id,
        actor_id=subject.id,
        key="deploy-" + environment,
        trace_id=uuid4(),
    )
    engine = ExternalEngine(store.deployment(command.target_id).process_key)
    dispatcher = RuntimeDispatcher(store, engine, authority, environment=environment)
    return SimpleNamespace(
        store=store,
        subject=subject,
        policies=policies,
        access=access,
        audits=audits,
        authority=authority,
        service=service,
        command=command,
        engine=engine,
        dispatcher=dispatcher,
    )


@pytest.mark.parametrize("environment", ["TEST", "PROD"])
def test_exact_environment_deploy_start_and_lost_response_reconcile(
    environment: WorkflowEnvironment,
) -> None:
    g = graph(environment)
    assert g.dispatcher.dispatch(g.command.id).state == "succeeded"
    deployment = g.store.deployment(g.command.target_id)
    assert deployment.environment == environment
    request = BusinessStart(deployment_id=deployment.id, source="api", idempotency_key="start")
    receipt = g.service.start(request, actor_id=g.subject.id, trace_id=uuid4())
    g.engine.lost_start = True
    result = g.dispatcher.dispatch(receipt.id)
    assert result.state == "outcome_unknown"
    assert g.dispatcher.dispatch(receipt.id) == result
    assert g.dispatcher.reconcile(receipt.id).state == "succeeded"
    assert g.service.start(request, actor_id=g.subject.id, trace_id=uuid4()).id == receipt.id
    assert len(g.engine.deployments) == len(g.engine.instances) == 1
    assert len(g.audits) == 4


def test_same_immutable_version_has_distinct_environment_identity_and_command_hash() -> None:
    g = graph()
    prod = RuntimeService(g.store, g.store, environment="PROD")
    receipt = prod.deploy(
        g.store.frozen.business_id,
        g.store.frozen.id,
        actor_id=g.subject.id,
        key="deploy-PROD",
        trace_id=uuid4(),
    )
    first, second = [g.store.deployment(c.target_id) for c in (g.command, receipt)]
    assert first.snapshot_hash == second.snapshot_hash == g.store.frozen.integrity_hash
    assert first.id != second.id and first.process_key != second.process_key
    assert g.command.request_hash != receipt.request_hash
    with pytest.raises(RuntimeConflict, match="idempotency_key_conflict"):
        prod.deploy(
            g.store.frozen.business_id,
            g.store.frozen.id,
            actor_id=g.subject.id,
            key=g.command.key,
            trace_id=uuid4(),
        )


@pytest.mark.parametrize("stage", ["deploy", "start", "reconcile-deploy", "reconcile-start"])
def test_foreign_environment_never_reaches_engine_or_changes_command(stage: str) -> None:
    g = graph("PROD")
    receipt = g.command
    if stage.endswith("start"):
        g.dispatcher.dispatch(receipt.id)
        receipt = g.service.start(
            BusinessStart(deployment_id=receipt.target_id, source="api", idempotency_key="start"),
            actor_id=g.subject.id,
            trace_id=uuid4(),
        )
    if stage.startswith("reconcile"):
        receipt = g.store.advance(receipt, "outcome_unknown")
    test = RuntimeDispatcher(g.store, g.engine, g.authority)
    before = (list(g.engine.deployments), list(g.engine.instances), list(g.store.transitions))
    with pytest.raises(RuntimeConflict, match="workflow_environment_mismatch"):
        (test.reconcile if stage.startswith("reconcile") else test.dispatch)(receipt.id)
    assert (g.engine.deployments, g.engine.instances, g.store.transitions) == before
    assert g.store.receipt(receipt.id) == receipt


@pytest.mark.parametrize(
    "problem",
    [
        "command_business",
        "command_version",
        "instance_business",
        "instance_version",
        "instance_definition",
        "instance_actor",
        "snapshot",
    ],
)
@pytest.mark.parametrize("stage", ["dispatch", "reconcile"])
def test_target_mismatch_cannot_dispatch_or_attach_engine_facts(problem: str, stage: str) -> None:
    g = graph()
    g.dispatcher.dispatch(g.command.id)
    receipt = g.service.start(
        BusinessStart(deployment_id=g.command.target_id, source="api", idempotency_key="start"),
        actor_id=g.subject.id,
        trace_id=uuid4(),
    )
    if stage == "reconcile":
        receipt = g.store.advance(receipt, "outcome_unknown")
    if problem.startswith("command"):
        receipt = receipt.model_copy(update={problem.removeprefix("command_") + "_id": uuid4()})
        g.store.commands[receipt.id] = receipt
    elif problem == "snapshot":
        d = g.store.deployment(g.command.target_id)
        g.store.deployments[d.id] = d.model_copy(update={"snapshot_hash": "0" * 64})
    else:
        instance = g.store.instance(receipt.target_id)
        key = {
            "instance_business": "business_id",
            "instance_version": "version_id",
            "instance_definition": "definition_id",
            "instance_actor": "applicant_id",
        }[problem]
        g.store.instances[instance.id] = instance.model_copy(
            update={key: str(uuid4()) if key == "definition_id" else uuid4()}
        )
    before = list(g.store.transitions)
    with pytest.raises(RuntimeConflict, match="workflow_(target|snapshot)_mismatch"):
        getattr(g.dispatcher, stage)(receipt.id)
    assert not g.engine.instances and g.store.transitions == before


def test_test_grant_never_authorizes_prod_deploy_or_start() -> None:
    g = graph("PROD")
    g.access.policy_snapshot = lambda: PolicySnapshot(
        2, tuple(replace(p, environment="TEST") for p in g.policies), True
    )
    assert g.dispatcher.dispatch(g.command.id).state == "failed"
    assert g.engine.deployments == []
    with pytest.raises(AccessDeniedError):
        g.authority.require_start(g.subject, g.store.deployment(g.command.target_id), uuid4())


def test_test_service_refuses_prod_start_without_new_instance() -> None:
    g = graph("PROD")
    g.dispatcher.dispatch(g.command.id)
    with pytest.raises(RuntimeConflict, match="workflow_environment_mismatch"):
        RuntimeService(g.store, g.store).start(
            BusinessStart(deployment_id=g.command.target_id, source="api", idempotency_key="wrong"),
            actor_id=g.subject.id,
            trace_id=uuid4(),
        )
    assert not g.store.instances


def test_unknown_operator_environment_rejected() -> None:
    with pytest.raises(ValueError, match="workflow_environment_invalid"):
        WorkflowExecutionBinding("STAGING")  # type: ignore[arg-type]


def test_queue_skips_foreign_environment_without_starving_current_commands() -> None:
    g = graph("TEST")
    prod = RuntimeService(g.store, g.store, environment="PROD")
    foreign = prod.deploy(
        g.store.frozen.business_id,
        g.store.frozen.id,
        actor_id=g.subject.id,
        key="other-env",
        trace_id=uuid4(),
    )
    # Place the foreign command first so an unconditional rejection would starve TEST.
    g.store.commands = {foreign.id: foreign, g.command.id: g.command}
    (result,) = g.dispatcher.run_once()
    assert result.id == g.command.id and result.state == "succeeded"
    assert g.store.receipt(foreign.id) == foreign
    assert len(g.engine.deployments) == 1
    assert g.dispatcher.run_once() == ()


def test_final_dispatch_check_uses_retained_target_again() -> None:
    g = graph()
    advance = g.store.advance

    def change_after_claim(receipt: Any, state: str, **fields: Any) -> Any:
        result = advance(receipt, state, **fields)
        if state == "dispatching":
            d = g.store.deployment(receipt.target_id)
            g.store.deployments[d.id] = d.model_copy(update={"environment": "PROD"})
        return result

    g.store.advance = change_after_claim
    with pytest.raises(RuntimeConflict, match="workflow_environment_mismatch"):
        g.dispatcher.dispatch(g.command.id)
    assert g.engine.deployments == []
    assert g.store.receipt(g.command.id).state == "dispatching"


def test_http_remains_test_only_and_mixed_composition_does_not_start(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from pydantic import ValidationError
    from test_workflow_lifecycle import configured

    from agent_platform_api.runtime.api import DeployRequest
    from agent_platform_api.runtime.local_runtime import install_workflow_runtime

    with pytest.raises(ValidationError):
        DeployRequest(
            business_id=uuid4(),
            version_id=uuid4(),
            environment="PROD",
            idempotency_key="not-admitted",
        )  # type: ignore[arg-type]
    app, runtime, engine, access = configured(monkeypatch)
    del app.state.workflow_runtime
    app.state.runtime_service.binding = WorkflowExecutionBinding("PROD")
    with pytest.raises(ValueError, match="workflow_runtime_configuration"):
        install_workflow_runtime(app, runtime.config, access)
    assert engine.health_calls == engine.deploys == engine.starts == 0
