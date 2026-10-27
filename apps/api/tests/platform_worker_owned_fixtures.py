"""Owned PG/Flowable fixtures for the actual platform process composition.

Only identity verification and runtime availability are synthetic external Ports. Platform
authorization, accepted requests, worker services, SQL and transactions are production code.
Every container is created/verified/removed by the existing pinned ownership tools.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from inspect import unwrap
from typing import Any
from uuid import uuid4

import psycopg
import pytest
from fastapi import FastAPI
from publication_fixtures import PublicationScenario, publication_scenario
from test_access_http import SyntheticVerifier
from test_agent_assembly import assembly_service, grant_agent_authoring
from test_agent_assembly_integrity import AssemblyIntegrityScenario
from test_agent_delivery_registration import AvailableRuntime
from test_agent_entry_authority import entry_authority
from tools.analyst_owned_postgres import OwnedPg, owned_postgres
from tools.business_policy_owned_workflow import OwnedWorkflow, owned_workflow
from tools.local_acceptance.migrate import migration_plan

from agent_platform_api import main as api_composition
from agent_platform_api import platform_worker
from agent_platform_api.agent.conversation_domain import ConversationRequest
from agent_platform_api.agent.domain import AgentConfiguration
from agent_platform_api.agent.entry_domain import AgentEntryPolicy, HumanEntrySelector
from agent_platform_api.agent.turn_domain import MessageRequest
from agent_platform_api.analyst.domain import AnalystMessageRequest, AnalystStart
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import (
    DataScope,
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.role_repository import (
    PostgresBusinessRoleRepository,
    PostgresPlatformRoleRepository,
)
from agent_platform_api.role.service import BusinessRoleService, PlatformRoleService


def require_opt_in() -> None:
    if os.environ.get("T21_OWNED_INTEGRATION") != "1":
        pytest.skip("T21_OWNED_INTEGRATION=1 required for owned PG/real local Flowable")


@pytest.fixture(scope="module")
def owned_platform_flowable(
    record_testsuite_property: Callable[[str, object], None],
) -> Iterator[OwnedWorkflow]:
    require_opt_in()
    with owned_workflow() as target:
        # Includes the separate engine PG/container/volume and the owned network IDs;
        # this is retained even if a later platform fixture or test assertion fails.
        record_testsuite_property("t21_owned_workflow", json.dumps(asdict(target)))
        yield target


@dataclass(frozen=True)
class WorkerPair:
    analyst: Any
    conversation: Any


@dataclass(frozen=True)
class OwnedWorkerScenario:
    pg: OwnedPg
    dsn: str
    source: PublicationScenario
    access: AccessApplication
    configuration: Any
    model_policy: ResourceReference

    @contextmanager
    def environment(self, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
        # This context MUST end before owned-tool verify/restart/cleanup: those tools
        # intentionally reject ambient PLATFORM_* targets instead of trusting them.
        actual_factory = platform_worker.create_worker_app
        with monkeypatch.context() as local:
            local.setenv("PLATFORM_DATABASE_URL", self.dsn)
            local.setenv("PLATFORM_WORKER", "enabled")
            local.setattr(
                api_composition, "build_access_application_from_environment", lambda: self.access
            )

            def application() -> FastAPI:
                app = actual_factory()
                # This is only the explicit TEST admission Port, not a Gateway/deploy receipt.
                # The constructed ConversationRuntimeWorker and its SQL/services stay real.
                app.state.agent_runtime_services.entry.availability = AvailableRuntime()
                return app

            local.setattr(platform_worker, "create_worker_app", application)
            yield

    def seed(self, app: FastAPI) -> WorkerPair:
        analyst = app.state.analyst_application
        with self.access.authenticated("admin-token"):
            conversation = analyst.start(AnalystStart(
                name="Synthetic T21 request", goal="Discover a process", channel="web",
                idempotency_key=str(uuid4()),
            ))
            analysis = analyst.send(conversation.id, AnalystMessageRequest(
                expected_conversation_revision=1, expected_business_revision=1,
                idempotency_key=str(uuid4()), text="Which information is required?",
            ))
        runtime = app.state.agent_runtime_services
        conversation = runtime.conversations.create(ConversationRequest(
            configuration_id=self.configuration.id, channel="web", title="T21 runtime request",
            idempotency_key=str(uuid4()),
        ), subject=self.source.other, trace_id=uuid4())
        assert conversation.mode == "runtime"
        turn = runtime.turns.send(conversation.id, MessageRequest(
            expected_conversation_revision=conversation.revision,
            idempotency_key=str(uuid4()), text="Show current work without executing it.",
        ), subject=self.source.other, trace_id=uuid4())
        assert analysis.status == turn.status == "accepted" and analysis.job is None
        return WorkerPair(analysis, turn)

    def snapshot(self, app: FastAPI, pair: WorkerPair) -> tuple[Any, ...]:
        analyst = app.state.analyst_application
        runtime = app.state.agent_runtime_services
        turn = pair.analyst
        return (
            analyst.repository.turn(turn.conversation_id, turn.id),
            analyst.repository.messages(turn.conversation_id),
            analyst.repository.events(turn.conversation_id),
            analyst.modeling.service.get(turn.business_id),
            analyst.modeling.service.history(turn.business_id),
            analyst.modeling.service.proposals(turn.business_id),
            runtime.turns.repository.get(pair.conversation.id),
            runtime.turns.repository.history(pair.conversation.id),
            runtime.turns.repository.events(pair.conversation.id),
            runtime.worker.repository.claim_for_turn(pair.conversation.id),
            runtime.worker.repository.response(pair.conversation.id),
        )


def setup_scenario(pg: OwnedPg, dsn: str) -> OwnedWorkerScenario:
    source = publication_scenario(dsn, environment="TEST")
    IdentityService(PostgresIdentityRepository(dsn)).bind_identity(
        platform_user_id=source.other.id, issuer="https://http.example.test", subject="admin"
    )
    BusinessRoleService(PostgresBusinessRoleRepository(dsn)).assign_user(
        source.role_id, source.other.id
    )
    source.services.testing.query(source.candidate.id, subject=source.subject, trace_id=uuid4())
    publication = source.services.publications.publish(
        source.candidate.id, subject=source.subject, trace_id=uuid4()
    )
    grant_agent_authoring(dsn, source)
    assembly = assembly_service(dsn, source)
    policy = ResourceReference(resource_id=uuid4(), version="t21-test-model/1")
    draft = assembly.create(AgentConfiguration(
        name="T21 owned integration Agent", instruction="Use only the exact published capability.",
        publication_ids=(publication.id,), model_policy=policy,
    ), subject=source.subject, trace_id=uuid4())
    version = assembly.freeze(draft.id, draft.revision, subject=source.subject, trace_id=uuid4())
    authority = unwrap(entry_authority)(dsn, AssemblyIntegrityScenario(
        source, assembly, publication, draft, version
    ))
    configuration = authority.configure(AgentEntryPolicy(
        access=HumanEntrySelector(user_ids=(source.other.id,)),
        test_audience_user_ids=(source.other.id,), channels=("web",),
    ))
    roles = PlatformRoleService(PostgresPlatformRoleRepository(dsn))
    role = roles.create_role(code="t21-modeler", name="Explicit TEST Analyst authority")
    roles.assign_user(role.id, source.other.id)
    source.access.replace_role_policies(
        PermissionDomain.PLATFORM, role.id,
        tuple(PermissionPolicy(
            uuid4(), role.id, PermissionDomain.PLATFORM, action, "business_definition",
            DecisionEffect.ALLOW,
            scope=DataScope.ALL if action == "create" else DataScope.SELF_OWNED,
            environment="TEST",
        ) for action in ("create", "read", "propose")),
        expected_version=source.access.policy_snapshot().version, actor_id=source.subject.id,
    )
    access = AccessApplication(
        source.access, PostgresPrincipalDirectory(dsn), SyntheticVerifier(),
        AuthorizationService(CasbinAuthorizationEngine()), environment="TEST",
    )
    return OwnedWorkerScenario(pg, dsn, source, access, configuration, policy)


@pytest.fixture
def owned_worker_scenario(request: pytest.FixtureRequest) -> Iterator[OwnedWorkerScenario]:
    require_opt_in()
    statements = migration_plan()
    with owned_postgres() as pg:
        request.node.user_properties.append(("t21_owned_platform_pg", json.dumps(asdict(pg))))
        dsn = pg.dsn
        with psycopg.connect(dsn) as connection:
            for _, statement in statements:
                connection.execute(statement)
            connection.execute("SET CONSTRAINTS ALL IMMEDIATE")
        yield setup_scenario(pg, dsn)
