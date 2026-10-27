"""Owned PostgreSQL B13 fixtures: genuine authorization, repositories and durable claims.

Only external IdP/model and the existing runtime-availability admission Port are synthetic.
The availability Port does not claim Gateway delivery or deployment acceptance. No existing
DSN is consumed; each test owns a fresh loopback container and its anonymous volume.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from inspect import unwrap
from threading import Lock
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest
from test_access_http import secured as secured_fixture
from test_agent_assembly_integrity import assembled_agent
from test_agent_delivery_registration import AvailableRuntime
from test_agent_entry_authority import entry_authority
from test_analyst_service import grant_modeling
from tools.analyst_owned_postgres import owned_postgres
from tools.local_acceptance.migrate import migration_plan

from agent_platform_api.agent.capability_queries import BusinessCapabilityQueries
from agent_platform_api.agent.context import LayeredContext
from agent_platform_api.agent.conversation import ConversationService
from agent_platform_api.agent.conversation_domain import ConversationRequest
from agent_platform_api.agent.entry import AgentEntryService
from agent_platform_api.agent.entry_domain import AgentEntryPolicy, HumanEntrySelector
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.model_policy import AgentTestModelBinding, AgentTestModelPolicies
from agent_platform_api.agent.router import IntentClassification
from agent_platform_api.agent.runtime_worker import ConversationRuntimeWorker
from agent_platform_api.agent.turn import ConversationTurns
from agent_platform_api.agent.turn_domain import MessageRequest
from agent_platform_api.analyst.application import AnalystApplication
from agent_platform_api.analyst.domain import (
    AnalystGenerationContext,
    AnalystMessageRequest,
    AnalystStart,
    Questions,
)
from agent_platform_api.analyst.worker import AnalystGenerationWorker
from agent_platform_api.business.application import ModelingApplication
from agent_platform_api.business.service import ModelingService
from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.persistence.analyst_repository import PostgresAnalystRepository
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.connection import require_standalone_dispatch
from agent_platform_api.persistence.conversation_repository import PostgresConversationRepository
from agent_platform_api.persistence.routing_repository import PostgresRoutingRepository
from agent_platform_api.persistence.turn_repository import PostgresTurnRepository


@pytest.fixture
def owned_batch_dsn(request: pytest.FixtureRequest) -> Iterator[str]:
    if os.environ.get("B13_OWNED_PG") != "1":
        pytest.skip("B13_OWNED_PG=1 explicitly opts into a fresh owned PostgreSQL container")
    statements = migration_plan()
    with owned_postgres() as target:
        request.node.user_properties.append(("owned_postgres", json.dumps({
            "id": target.container_id, "port": target.port,
            "volume": target.volume, "image": target.image_id,
        })))
        dsn = target.dsn  # Exact ownership/binding verification precedes every setup.
        with psycopg.connect(dsn) as connection:
            for _, statement in statements:
                connection.execute(statement)
            connection.execute("SET CONSTRAINTS ALL IMMEDIATE")
        yield dsn


class ControlledModel:
    """Deterministic external model only; hooks observe committed PG from another connection."""

    def __init__(self) -> None:
        self.calls = 0
        self.fail = False
        self.hook: Callable[[], None] | None = None
        self._lock = Lock()

    def _called(self) -> None:
        require_standalone_dispatch()
        with self._lock:
            self.calls += 1
            hook, self.hook = self.hook, None
        if hook is not None:
            hook()

    def analyze(self, context: AnalystGenerationContext) -> Questions:
        assert context.pool_kind == "platform_ai" and context.task == "business_modeling"
        self._called()
        if self.fail:
            raise TimeoutError("synthetic-private-provider-failure")
        return Questions(questions=("Which information should this process collect?",))

    def classify(self, context: LayeredContext) -> IntentClassification:
        self._called()
        if self.fail:
            raise AgentError("synthetic_model_rejected")
        return IntentClassification(matching_publication_ids=tuple(
            item.reference.publication_id for item in context.layers[2].items
        ))


@dataclass(frozen=True)
class BatchCase:
    kind: str
    dsn: str
    model: ControlledModel
    enqueue: Callable[[int], Any]
    worker: Callable[[], Any]
    pending: Callable[[int, UUID | None], tuple[Any, ...]]
    state: Callable[[Any], Any]
    events: Callable[[Any], Any]
    set_enabled: Callable[[int, bool], None]

    def claims(self, turn: Any) -> int:
        with psycopg.connect(self.dsn) as connection:
            if self.kind == "analyst":
                row = connection.execute(
                    "SELECT count(*) FROM platform_business.analyst_turn_revisions "
                    "WHERE turn_id=%s AND payload->>'status'='generating'", (turn.id,),
                ).fetchone()
            else:
                row = connection.execute(
                    "SELECT count(*) FROM platform_conversation.routing_claims WHERE turn_id=%s",
                    (turn.id,),
                ).fetchone()
        assert row is not None
        return int(row[0])

    def result_count(self, turn: Any) -> int:
        with psycopg.connect(self.dsn) as connection:
            if self.kind == "analyst":
                row = connection.execute(
                    "SELECT count(*) FROM platform_business.analyst_messages "
                    "WHERE conversation_id=%s AND role='assistant'", (turn.conversation_id,),
                ).fetchone()
            else:
                row = connection.execute(
                    "SELECT count(*) FROM platform_conversation.assistant_responses "
                    "WHERE turn_id=%s", (turn.id,),
                ).fetchone()
        assert row is not None
        return int(row[0])

    def succeeded_ids(self, result: Any) -> tuple[UUID, ...]:
        return tuple(item.id if self.kind == "analyst" else item.turn_id for item in result)


def analyst_case(dsn: str) -> BatchCase:
    secured = unwrap(secured_fixture)(dsn)
    grant_modeling(secured)
    role = next(role for role in secured.roles.list_roles() if role.code == "analyst-modeler")
    secured.roles.assign_user(role.id, secured.admin_id)
    repository = PostgresAnalystRepository(dsn)
    application = AnalystApplication(
        ModelingApplication(secured.access, ModelingService(PostgresBusinessRepository(dsn))),
        repository,
    )
    model = ControlledModel()
    tokens = ("reader-token", "admin-token")
    owners = (secured.reader_id, secured.admin_id)

    def enqueue(owner: int) -> Any:
        with secured.access.authenticated(tokens[owner]):
            conversation = application.start(AnalystStart(
                name="Synthetic B13 batch", goal="Discover a process", channel="web",
                idempotency_key=str(uuid4()),
            ))
            return application.send(conversation.id, AnalystMessageRequest(
                expected_conversation_revision=1, expected_business_revision=1,
                idempotency_key=str(uuid4()), text="Discover the required information.",
            ))

    def worker() -> AnalystGenerationWorker:
        # Independent repository instances/transactions, identical committed authority.
        app = AnalystApplication(
            application.modeling, PostgresAnalystRepository(dsn)
        )
        return AnalystGenerationWorker(
            app.service, secured.store, secured.access.directory,
            secured.access.authorization, model, environment=secured.access.environment,
        )

    def set_enabled(owner: int, enabled: bool) -> None:
        secured.identities.set_platform_user_status(
            owners[owner], LifecycleStatus.ENABLED if enabled else LifecycleStatus.DISABLED
        )

    return BatchCase(
        "analyst", dsn, model, enqueue, worker, repository.pending,
        lambda turn: repository.turn(turn.conversation_id, turn.id),
        lambda turn: repository.events(turn.conversation_id), set_enabled,
    )


def runtime_case(dsn: str) -> BatchCase:
    assembly = unwrap(assembled_agent)(dsn)
    scenario = unwrap(entry_authority)(dsn, assembly)
    source = assembly.source
    owners = (source.other, source.subject)
    scenario.business_roles.assign_user(source.role_id, source.other.id)
    configuration = scenario.configure(AgentEntryPolicy(
        access=HumanEntrySelector(user_ids=tuple(owner.id for owner in owners)),
        test_audience_user_ids=tuple(owner.id for owner in owners), channels=("web",),
    ))
    # Existing test admission Port only. Real Human status/selector, exact source/policy,
    # business authorization and transaction/claim guards remain in the production services.
    conversations = ConversationService(
        PostgresConversationRepository(dsn),
        AgentEntryService(scenario.administration, AvailableRuntime()),
    )
    turns = ConversationTurns(PostgresTurnRepository(dsn), conversations)
    model = ControlledModel()
    policy = assembly.frozen.configuration.model_policy
    assert policy is not None
    policies = AgentTestModelPolicies((
        AgentTestModelBinding(policy, "b13-controlled-intent", "1", model),
    ))
    queries = BusinessCapabilityQueries(
        source.services.publications, source.services.testing.queries,
        source.services.testing.authorization,
    )

    def enqueue(owner: int) -> Any:
        conversation = conversations.create(ConversationRequest(
            configuration_id=configuration.id, channel="web", title="Synthetic B13 runtime",
            idempotency_key=str(uuid4()),
        ), subject=owners[owner], trace_id=uuid4())
        assert conversation.mode == "runtime"
        return turns.send(conversation.id, MessageRequest(
            expected_conversation_revision=conversation.revision,
            idempotency_key=str(uuid4()), text="Show the current work without executing it.",
        ), subject=owners[owner], trace_id=uuid4())

    def worker() -> ConversationRuntimeWorker:
        return ConversationRuntimeWorker(
            PostgresRoutingRepository(dsn),
            ConversationTurns(PostgresTurnRepository(dsn), conversations), queries, policies,
        )

    def set_enabled(owner: int, enabled: bool) -> None:
        scenario.identities.set_platform_user_status(
            owners[owner].id, LifecycleStatus.ENABLED if enabled else LifecycleStatus.DISABLED
        )

    return BatchCase(
        "runtime", dsn, model, enqueue, worker, turns.repository.pending_runtime,
        lambda turn: turns.repository.get(turn.id),
        lambda turn: turns.repository.events(turn.id), set_enabled,
    )


@pytest.fixture(params=("analyst", "runtime"))
def batch_case(request: pytest.FixtureRequest, owned_batch_dsn: str) -> BatchCase:
    return analyst_case(owned_batch_dsn) if request.param == "analyst" else runtime_case(
        owned_batch_dsn
    )
