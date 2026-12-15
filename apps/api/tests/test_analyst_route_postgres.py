# ruff: noqa: E501
"""The routing call and the analysis share one turn on the real ledger guards (synthetic transport)."""

from pathlib import Path
from typing import Any
from uuid import uuid4

import psycopg
import pytest
from test_access_http import secured as secured
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_analyst_lifecycle import analyst_lifecycle_database as analyst_lifecycle_database
from test_analyst_provider_postgres import AnalystSynthetic, Case
from test_analyst_provider_postgres import provider_case as provider_case
from test_analyst_service import analyst_database as analyst_database
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_model_credentials_postgres import integrated as integrated
from test_model_governance_http import scenario as scenario
from test_provider_execution_postgres import ledger as ledger
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.analyst.domain import ProviderAnalystTurn
from agent_platform_api.analyst.provider_worker import ProviderAnalystWorker
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository
from agent_platform_api.provider_boundary import (
    ANALYST_CHAT_ROUTE_EXECUTION_PROFILE,
    ANALYST_CHAT_ROUTE_MAX_OUTPUT_BYTES,
    ANALYST_CHAT_ROUTE_TIMEOUT_SECONDS,
)
from agent_platform_api.provider_execution.domain import ProviderAdmission, ProviderResultRejected
from agent_platform_api.provider_execution.service import ProviderExecutionService
from agent_platform_api.provider_http import ProviderUsageResult

pytestmark = [
    pytest.mark.integration,
    pytest.mark.parametrize("ledger", ["deepseek"], indirect=True),
]
SWAP = (
    Path(__file__).resolve().parents[3]
    / "migrations/platform/0162_analyst_chat_route_job_swap.up.sql"
).read_text()


class Routing(AnalystSynthetic):
    """Answers the routing call with `verdict`; the analysis call with a question."""

    def __init__(self, verdict: dict[str, Any]) -> None:
        super().__init__()
        self.verdict, self.routed, self.analysed = verdict, 0, 0

    def run(
        self, admission: Any, context: Any, resolve: Any, cancelled: Any
    ) -> ProviderUsageResult:
        if admission.configuration.execution_profile == ANALYST_CHAT_ROUTE_EXECUTION_PROFILE:
            resolve()
            assert not cancelled()
            self.routed += 1
            return ProviderUsageResult(self.verdict, 1, 2, 3, "analyst_route")
        self.analysed += 1
        return super().run(admission, context, resolve, cancelled)


def another(v: Case, *, route: bool) -> ProviderAdmission:
    identity = uuid4()
    config = v.admission.configuration.model_copy(
        update={
            "evidence": v.admission.configuration.evidence.model_copy(
                update={"approval": ResourceReference(resource_id=identity, version="1")}
            ),
            "budget_reference": ResourceReference(resource_id=uuid4(), version="1"),
            **(
                {
                    "execution_profile": ANALYST_CHAT_ROUTE_EXECUTION_PROFILE,
                    "timeout_seconds": ANALYST_CHAT_ROUTE_TIMEOUT_SECONDS,
                    "max_output_bytes": ANALYST_CHAT_ROUTE_MAX_OUTPUT_BYTES,
                    "max_input_bytes": 131072,
                }
                if route
                else {}
            ),
        }
    )
    value = ProviderAdmission.model_validate(
        v.admission.model_dump() | {"id": identity, "configuration": config}
    )
    v.ledger.repository.admit(value)
    return value


def worker_for(v: Case, admission: ProviderAdmission, transport: Routing) -> ProviderAnalystWorker:
    dsn = v.ledger.source.source.dsn
    execution = ProviderExecutionService(
        v.ledger.repository,
        v.ledger.source.service,
        v.ledger.source.source.secured.access,
        v.ledger.source.source.service.repository,
        PostgresEgressRepository(dsn),
        admitted_ids=frozenset({admission.id}),
        transport=transport,
    )
    worker = ProviderAnalystWorker(
        v.service,
        v.ledger.source.source.secured.access,
        execution,
        admissions={v.turn: admission.id},
    )
    worker.environment = "TEST"
    return worker


@pytest.fixture
def swap_guard(provider_case: Case) -> Case:
    with psycopg.connect(provider_case.ledger.source.source.dsn) as connection:
        connection.execute(SWAP)
    return provider_case


def test_an_analyze_verdict_gives_the_same_turn_its_analysis_job(swap_guard: Case) -> None:
    v = swap_guard
    transport = Routing({"kind": "analyze"})
    routing, analysis = another(v, route=True), another(v, route=False)
    first = worker_for(v, routing, transport).run(v.conversation, v.turn, phase="route")
    assert first.status == "generating" and transport.routed == 1 and transport.analysed == 0
    route_job = first.job.id  # type: ignore[union-attr]
    done = worker_for(v, analysis, transport).run(
        v.conversation, v.turn, phase="analysis_after_route"
    )
    assert isinstance(done, ProviderAnalystTurn) and done.status == "questions"
    assert done.job.id != route_job and not done.provider_result.reply  # type: ignore[union-attr]
    assert transport.routed == 1 and transport.analysed == 1
    assert v.ledger.repository.completion(route_job) is not None
    assert v.ledger.repository.completion(done.job.id) is not None


def test_a_reply_verdict_completes_the_turn_without_an_analysis(swap_guard: Case) -> None:
    v = swap_guard
    transport = Routing({"kind": "questions", "questions": ["你好！请描述你要做的业务。"]})
    done = worker_for(v, another(v, route=True), transport).run(
        v.conversation, v.turn, phase="route"
    )
    assert isinstance(done, ProviderAnalystTurn) and done.status == "questions"
    assert done.provider_result is not None and done.provider_result.reply is True
    assert transport.routed == 1 and transport.analysed == 0
    texts = [m.text for m in v.service.repository.messages(v.conversation) if m.role == "assistant"]
    assert texts == ["你好！请描述你要做的业务。"]


def test_a_failed_routing_call_still_lets_the_analysis_run(swap_guard: Case) -> None:
    v = swap_guard
    transport = Routing({"kind": "analyze"})
    transport.fail = True  # the routing call itself raises after its claim was made
    original = Routing.run

    def run(self: Routing, admission: Any, *a: Any) -> ProviderUsageResult:
        if admission.configuration.execution_profile == ANALYST_CHAT_ROUTE_EXECUTION_PROFILE:
            raise TimeoutError("routing timed out")
        self.fail = False
        return original(self, admission, *a)

    Routing.run = run  # type: ignore[method-assign]
    try:
        first = worker_for(v, another(v, route=True), transport).run(
            v.conversation, v.turn, phase="route"
        )
        assert first.status == "generating"
        done = worker_for(v, another(v, route=False), transport).run(
            v.conversation, v.turn, phase="analysis_after_route"
        )
    finally:
        Routing.run = original  # type: ignore[method-assign]
    assert done.status == "questions" and transport.analysed == 1


def test_a_stop_during_routing_ends_the_turn_without_an_analysis(swap_guard: Case) -> None:
    v = swap_guard
    transport = Routing({"kind": "analyze"})
    original = Routing.run

    def stopped(self: Routing, admission: Any, *a: Any) -> ProviderUsageResult:
        from agent_platform_api.analyst.domain import AnalystCancellationRequest

        conversation = v.service.repository.get(v.conversation)
        turn = v.service.repository.turn(v.conversation, v.turn)
        v.service.analyst.cancel(
            conversation,
            v.turn,
            AnalystCancellationRequest(
                expected_conversation_revision=conversation.revision,
                expected_turn_revision=turn.revision,
            ),
            uuid4(),
        )
        return original(self, admission, *a)

    Routing.run = stopped  # type: ignore[method-assign]
    try:
        with pytest.raises(ProviderResultRejected):
            worker_for(v, another(v, route=True), transport).run(
                v.conversation, v.turn, phase="route"
            )
    finally:
        Routing.run = original  # type: ignore[method-assign]
    assert v.service.repository.turn(v.conversation, v.turn).status == "cancelled"
    assert transport.analysed == 0
    assert snapshot_hash({"kept": True})
