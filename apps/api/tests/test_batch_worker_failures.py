"""Real Analyst worker/service paths with transactional memory persistence and a model port."""

import traceback
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from uuid import UUID, uuid4

import psycopg
import pytest
from dsh_integration_support import (
    MemoryAccessRepository,
    MemoryAnalystRepository,
    MemoryBusinessRepository,
    MemoryDirectory,
    MemoryState,
)

from agent_platform_api.analyst.domain import (
    AnalystConversation,
    AnalystError,
    AnalystGenerationContext,
    AnalystMessage,
    AnalystMessageRequest,
    AnalystStart,
    Questions,
    StoredAnalystTurn,
)
from agent_platform_api.analyst.service import AnalystService
from agent_platform_api.analyst.worker import AnalystGenerationWorker
from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.business.service import ModelingService


class PendingRepository(MemoryAnalystRepository):
    def pending(self, limit: int = 100, after: UUID | None = None) -> tuple[StoredAnalystTurn, ...]:
        rows = sorted(self.state.data["turns"].values(), key=lambda row: (row.created_at, row.id))
        start = 0 if after is None else next(i for i, row in enumerate(rows) if row.id == after) + 1
        return tuple(
            row
            for row in rows[start:]
            if row.status == "accepted" and self.get(row.conversation_id).status == "active"
        )[:limit]


class Model:
    def __init__(self) -> None:
        self.calls: list[UUID] = []
        self.failures: dict[UUID, Exception] = {}
        self.after: Callable[[], None] | None = None

    def analyze(self, context: AnalystGenerationContext) -> Questions:
        turn_id = context.message.turn_id
        self.calls.append(turn_id)
        if self.after is not None:
            self.after()
        if turn_id in self.failures:
            raise self.failures[turn_id]
        return Questions(questions=("Which fields should the request collect?",))


@dataclass
class Scenario:
    state: MemoryState
    repository: PendingRepository
    security: MemoryAccessRepository
    model: Model
    worker: AnalystGenerationWorker
    conversations: tuple[AnalystConversation, ...]
    turns: tuple[StoredAnalystTurn, ...]


@pytest.fixture
def scenario(monkeypatch: pytest.MonkeyPatch) -> Scenario:
    def no_database(*args: object, **kwargs: object) -> None:
        pytest.fail("memory worker tests must not connect to a database")

    monkeypatch.setattr(psycopg, "connect", no_database)
    state = MemoryState()
    repository = PendingRepository(state)
    actor, role = Subject(uuid4(), SubjectKind.HUMAN), uuid4()
    security = MemoryAccessRepository(state, role)
    service = AnalystService(repository, ModelingService(MemoryBusinessRepository(state)))
    conversations = tuple(
        service.start(
            AnalystStart(
                name=f"Worker batch {index}",
                goal="Preserve claims and isolate only domain failures",
                channel="web",
                idempotency_key=f"batch-start-{index}",
            ),
            actor.id,
            uuid4(),
        )
        for index in range(2)
    )
    turns = tuple(
        service.send(
            conversation,
            AnalystMessageRequest(
                expected_conversation_revision=1,
                expected_business_revision=1,
                idempotency_key="batch-message",
                text="Discover the request fields",
            ),
            uuid4(),
        )
        for conversation in conversations
    )
    model = Model()
    worker = AnalystGenerationWorker(
        service,
        security,
        MemoryDirectory(state, actor, role),
        AuthorizationService(CasbinAuthorizationEngine()),
        model,
        environment="TEST",
    )
    return Scenario(state, repository, security, model, worker, conversations, turns)


def fail_storage(
    scenario: Scenario, monkeypatch: pytest.MonkeyPatch, error: Exception, status: str = "failed"
) -> None:
    original = scenario.repository.save_turn

    def save(turn: StoredAnalystTurn, expected: int, message: AnalystMessage | None = None) -> None:
        if turn.id == scenario.turns[0].id and turn.status == status:
            raise error
        original(turn, expected, message)

    monkeypatch.setattr(scenario.repository, "save_turn", save)


@pytest.mark.parametrize("failure", [psycopg.OperationalError, ConnectionError, TimeoutError])
def test_failed_model_and_failure_storage_stop_batch_without_replaying_claim(
    scenario: Scenario, monkeypatch: pytest.MonkeyPatch, failure: type[Exception]
) -> None:
    first, later = scenario.turns
    scenario.model.failures[first.id] = RuntimeError("synthetic-private-provider-diagnostic")
    fail_storage(scenario, monkeypatch, failure("synthetic-private-storage-diagnostic"))

    with pytest.raises(AnalystError, match="^analyst_generation_failed$") as caught:
        scenario.worker.run_once(2)

    assert scenario.model.calls == [first.id]
    assert scenario.state.data["turns"][first.id].status == "generating"
    assert scenario.state.data["turns"][first.id].job is not None
    assert scenario.state.data["turns"][later.id] == later
    assert len(scenario.security.audits) == 1  # Later admission was not attempted.
    diagnostic = "".join(traceback.format_exception(caught.value))
    assert "synthetic-private" not in diagnostic
    retained = scenario.state.data["turns"][first.id]

    batch = scenario.worker.run_once(2)
    assert tuple(item.id for item in batch) == (later.id,)
    assert batch.rejected == ()
    assert scenario.model.calls == [first.id, later.id]
    assert scenario.state.data["turns"][first.id] == retained


@pytest.mark.parametrize("storage_failure", [False, True])
def test_single_run_keeps_bounded_domain_error_and_claim(
    scenario: Scenario, monkeypatch: pytest.MonkeyPatch, storage_failure: bool
) -> None:
    first = scenario.turns[0]
    scenario.model.failures[first.id] = ConnectionError("synthetic-private-provider-diagnostic")
    if storage_failure:
        fail_storage(scenario, monkeypatch, ConnectionError("synthetic-private-storage-diagnostic"))

    with pytest.raises(AnalystError, match="^analyst_generation_failed$") as caught:
        scenario.worker.run(first.conversation_id, first.id)

    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__
    assert "synthetic-private" not in "".join(traceback.format_exception(caught.value))
    retained = scenario.state.data["turns"][first.id]
    assert retained.status == ("generating" if storage_failure else "failed")
    assert retained.job is not None
    with pytest.raises(AnalystError, match="^analyst_turn_not_accepted$"):
        scenario.worker.run(first.conversation_id, first.id)
    assert scenario.model.calls == [first.id]
    assert scenario.state.data["turns"][first.id] == retained


@pytest.mark.parametrize("stage", ["begin", "commit"])
def test_failure_record_transaction_outage_stops_batch(
    scenario: Scenario, monkeypatch: pytest.MonkeyPatch, stage: str
) -> None:
    first, later = scenario.turns
    scenario.model.failures[first.id] = RuntimeError("synthetic-private-provider-diagnostic")
    original = scenario.security.transaction
    transactions = 0

    @contextmanager
    def transaction() -> Iterator[None]:
        nonlocal transactions
        transactions += 1
        with original():
            if transactions == 2 and stage == "begin":
                raise ConnectionError("synthetic-private-storage-diagnostic")
            yield
            if transactions == 2 and stage == "commit":
                raise ConnectionError("synthetic-private-storage-diagnostic")

    monkeypatch.setattr(scenario.security, "transaction", transaction)
    with pytest.raises(AnalystError, match="^analyst_generation_failed$"):
        scenario.worker.run_once(2)

    assert transactions == 2
    assert scenario.model.calls == [first.id]
    assert scenario.state.data["turns"][first.id].status == "generating"
    assert scenario.state.data["turns"][later.id] == later


def test_failure_record_domain_conflict_remains_isolatable(
    scenario: Scenario, monkeypatch: pytest.MonkeyPatch
) -> None:
    first, later = scenario.turns
    scenario.model.failures[first.id] = RuntimeError("synthetic-private-provider-diagnostic")
    fail_storage(scenario, monkeypatch, AnalystError("analyst_generation_correlation_conflict"))

    batch = scenario.worker.run_once(2)

    assert tuple(item.id for item in batch) == (later.id,)
    assert tuple(item.id for item in batch.rejected) == (first.id,)
    assert scenario.state.data["turns"][first.id].status == "generating"
    assert scenario.model.calls == [first.id, later.id]


@pytest.mark.parametrize("failure", [AnalystError, ConnectionError, RuntimeError])
def test_persisted_model_failure_is_isolated_and_not_replayed(
    scenario: Scenario, failure: type[Exception]
) -> None:
    first, later = scenario.turns
    scenario.model.failures[first.id] = failure("synthetic-private-provider-diagnostic")

    batch = scenario.worker.run_once(2)

    assert tuple(item.id for item in batch) == (later.id,)
    assert tuple((item.id, item.status) for item in batch.rejected) == ((first.id, "rejected"),)
    assert scenario.state.data["turns"][first.id].status == "failed"
    assert scenario.state.data["turns"][later.id].status == "questions"
    assert scenario.model.calls == [first.id, later.id]
    assert scenario.worker.run_once(2) == ()
    assert scenario.model.calls == [first.id, later.id]


def test_preclaim_denial_isolated_before_model_and_later_work_completes(scenario: Scenario) -> None:
    first, later = scenario.turns
    business = scenario.state.data["businesses"][first.business_id]
    scenario.state.data["businesses"][first.business_id] = business.model_copy(
        update={"owner_id": uuid4()}
    )

    batch = scenario.worker.run_once(2)

    assert tuple(item.id for item in batch) == (later.id,)
    assert tuple((item.id, item.status) for item in batch.rejected) == ((first.id, "rejected"),)
    assert scenario.state.data["turns"][first.id] == first
    assert scenario.model.calls == [later.id]


def test_preclaim_domain_rejection_isolated_before_model(scenario: Scenario) -> None:
    first, later = scenario.turns
    conversation = scenario.conversations[0]
    scenario.state.data["conversations"][conversation.id] = conversation.model_copy(
        update={"revision": conversation.revision + 1}
    )

    batch = scenario.worker.run_once(2)

    assert tuple(item.id for item in batch) == (later.id,)
    assert tuple(item.id for item in batch.rejected) == (first.id,)
    assert scenario.state.data["turns"][first.id] == first
    assert scenario.model.calls == [later.id]


def test_completion_time_revocation_prevents_completion_and_replay(scenario: Scenario) -> None:
    first, later = scenario.turns
    scenario.model.after = scenario.security.revoke_all

    batch = scenario.worker.run_once(2)

    assert tuple(batch) == ()
    assert tuple(item.id for item in batch.rejected) == (first.id, later.id)
    assert scenario.state.data["turns"][first.id].status == "generating"
    assert scenario.state.data["turns"][later.id] == later
    assert scenario.model.calls == [first.id]
    assert scenario.worker.run_once(2) == ()
    assert scenario.model.calls == [first.id]


@pytest.mark.parametrize("status", ["generating", "questions"])
def test_other_storage_failures_still_stop_the_actual_worker(
    scenario: Scenario, monkeypatch: pytest.MonkeyPatch, status: str
) -> None:
    first, later = scenario.turns
    fail_storage(scenario, monkeypatch, ConnectionError("synthetic-storage-unavailable"), status)

    with pytest.raises(ConnectionError, match="synthetic-storage-unavailable"):
        scenario.worker.run_once(2)

    assert scenario.model.calls == ([] if status == "generating" else [first.id])
    assert scenario.state.data["turns"][later.id] == later
    assert scenario.state.data["turns"][first.id].status == (
        "accepted" if status == "generating" else "generating"
    )
