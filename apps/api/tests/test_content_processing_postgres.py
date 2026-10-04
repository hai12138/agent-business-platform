"""Owned PG governance tests; queue/claim setup is synthetic future admission only."""

import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from uuid import UUID, uuid4

import psycopg
import pytest
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_content_http import Scenario
from test_content_http import scenario as scenario
from test_content_persistence import ContentDatabase

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.content.processing import (
    Action,
    Observation,
    ProcessingConflict,
    ProcessingState,
)
from agent_platform_api.content.processing_service import ContentProcessingService
from agent_platform_api.content.service import ContentService
from agent_platform_api.persistence.content_processing_repository import (
    PostgresProcessingRepository,
    ProcessingMigrationRunner,
)
from agent_platform_api.persistence.content_repository import PostgresContentRepository

pytestmark = [pytest.mark.integration, pytest.mark.skipif(DSN is None, reason="owned PG required")]


@dataclass
class Fixture:
    scenario: Scenario
    repository: PostgresProcessingRepository
    service: ContentProcessingService
    actor: Subject
    asset: UUID
    intent: UUID

    def act(self, action: Action, **kwargs: object) -> ProcessingState:
        # Trusted repository seam only: this is NOT actual engine/model admission.
        state = self.repository.state(self.intent)
        observation = kwargs.get("observation")
        assert observation is None or isinstance(observation, Observation)
        return self.repository.act(
            self.intent,
            action,
            state.state_revision,
            self.actor.id,
            uuid4(),
            uuid4(),
            observation=observation,
            lease_seconds=int(str(kwargs.get("lease_seconds", 60))),
        )

    def claim(self) -> ProcessingState:
        self.act("queue")
        return self.act("claim")


def observed(state: ProcessingState, outcome: str) -> Observation:
    return Observation.model_validate(
        dict(
            generation_id=state.generation_id,
            attempt_id=state.attempt_id,
            fence=state.fence,
            outcome=outcome,
        )
    )


@pytest.fixture
def governance(scenario: Scenario) -> Iterator[Fixture]:
    migration = ProcessingMigrationRunner(scenario.dsn)
    migration.up()
    try:
        repo = PostgresContentRepository(scenario.dsn)
        _, asset, intent = ContentDatabase(
            scenario.dsn, repo, scenario.secured.reader_id, scenario.secured
        ).seed()
        scenario.grant(scenario.rules)
        journal = PostgresProcessingRepository(scenario.dsn)
        actor = Subject(id=scenario.secured.reader_id, kind=SubjectKind.HUMAN)
        service = ContentProcessingService(ContentService(repo, scenario.secured.access), journal)
        service.register(asset, intent, actor, uuid4(), uuid4())
        yield Fixture(scenario, journal, service, actor, asset, intent)
    finally:
        migration.down()


def test_registered_journal_survives_repository_recreation_without_admitting_capture(
    governance: Fixture,
) -> None:
    g = governance
    current = PostgresProcessingRepository(g.scenario.dsn).state(g.intent)
    assert current.state == "blocked" and current.attempt == 0
    assert g.service.content.capabilities(g.actor).processing_available is False
    assert not hasattr(g.service, "queue") and not hasattr(g.service, "claim")
    assert g.service.read(g.asset, g.intent, g.actor, uuid4()) == current
    assert g.service.register(g.asset, g.intent, g.actor, uuid4(), uuid4()) == current
    original = g.service.content.intent(g.asset, g.intent, g.actor, uuid4())
    assert (
        original.state == "blocked"
        and original.generation.processing_configuration == "unconfigured"
    )


def test_competing_claims_have_one_winner_and_idempotent_receipt(governance: Fixture) -> None:
    g = governance
    queued = g.act("queue")
    keys = [uuid4(), uuid4()]

    def claim(key: UUID) -> ProcessingState | None:
        try:
            return g.repository.act(
                g.intent, "claim", queued.state_revision, g.actor.id, uuid4(), key
            )
        except ProcessingConflict as error:
            assert str(error) == "processing_revision_conflict"
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(claim, keys))
    assert sum(value is not None for value in results) == 1
    winner = next(i for i, value in enumerate(results) if value is not None)
    assert claim(keys[winner]) == results[winner]
    state = g.repository.state(g.intent)
    assert state.attempt == 1 and state.state_revision == 3
    with pytest.raises(ProcessingConflict, match="idempotency"):
        g.repository.act(
            g.intent, "cancel", queued.state_revision, g.actor.id, uuid4(), keys[winner]
        )


def test_late_old_attempt_is_retained_without_overwriting_new_attempt(governance: Fixture) -> None:
    g = governance
    first = g.claim()
    g.act("observe", observation=observed(first, "no_effect"))
    second = g.claim()
    result = g.act("observe", observation=observed(first, "complete"))
    assert result.state == "dispatching" and result.attempt_id == second.attempt_id
    assert result.attempt == 2 and result.fence != first.fence
    with psycopg.connect(g.scenario.dsn) as connection:
        assert connection.execute(
            "SELECT disposition,observation->>'outcome' FROM platform_content.processing_journal "
            "WHERE intent_id=%s ORDER BY state_revision DESC LIMIT 1",
            (g.intent,),
        ).fetchone() == ("stale", "complete")


def test_expiry_is_unknown_and_unavailable_reconciliation_cannot_repeat_write(
    governance: Fixture,
) -> None:
    g = governance
    g.act("queue")
    g.act("claim", lease_seconds=1)
    time.sleep(1.1)
    pending = g.act("expire")
    with pytest.raises(ProcessingConflict, match="verified_no_effect"):
        g.act("queue")
    with pytest.raises(ProcessingConflict, match="observation_unavailable"):
        g.service.reconcile(g.asset, g.intent, pending.state_revision, g.actor, uuid4(), uuid4())
    assert g.repository.state(g.intent) == pending


@pytest.mark.parametrize("revoke", [False, True])
def test_readonly_observer_runs_without_transaction_and_rechecks_current_grants(
    governance: Fixture,
    revoke: bool,
) -> None:
    g = governance
    g.claim()
    pending = g.act("cancel")
    calls: list[str] = []

    class ReadOnlyObserver:
        def observe(self, state: ProcessingState) -> Observation:
            # Existing guard proves no ambient platform transaction across I/O.
            from agent_platform_api.persistence.connection import require_standalone_dispatch

            require_standalone_dispatch()
            calls.append("read")
            if revoke:
                g.scenario.grant(())
            return observed(state, "unknown")

    service = ContentProcessingService(g.service.content, g.repository, ReadOnlyObserver())
    if revoke:
        with pytest.raises(AccessDeniedError):
            service.reconcile(g.asset, g.intent, pending.state_revision, g.actor, uuid4(), uuid4())
        assert g.repository.state(g.intent) == pending
    else:
        result = service.reconcile(
            g.asset, g.intent, pending.state_revision, g.actor, uuid4(), uuid4()
        )
        assert result.state == "pending_verification" and result.cancel_requested
        assert result.attempt == 1
    assert calls == ["read"]


def test_cancel_before_dispatch_and_current_denial(governance: Fixture) -> None:
    g = governance
    g.scenario.grant(())
    with pytest.raises(AccessDeniedError):
        g.service.cancel(g.asset, g.intent, 1, g.actor, uuid4(), uuid4())
    with pytest.raises(AccessDeniedError):
        g.service.read(g.asset, g.intent, g.actor, uuid4())
    assert g.repository.state(g.intent).state == "blocked"
    g.scenario.grant(g.scenario.rules)
    cancelled = g.service.cancel(g.asset, g.intent, 1, g.actor, uuid4(), uuid4())
    assert cancelled.state == "cancelled" and cancelled.attempt == 0
    assert g.service.content.intent(g.asset, g.intent, g.actor, uuid4()).state == "blocked"


def test_fabricated_attempt_and_foreign_generation_reject(governance: Fixture) -> None:
    g = governance
    state = g.claim()
    for change in ({"attempt_id": uuid4()}, {"generation_id": uuid4()}, {"fence": uuid4()}):
        bad = Observation.model_validate({**observed(state, "complete").model_dump(), **change})
        with pytest.raises(ProcessingConflict):
            g.act("observe", observation=bad)
    assert g.repository.state(g.intent) == state


def test_atomic_rollback_and_append_only_history(governance: Fixture) -> None:
    g = governance
    with psycopg.connect(g.scenario.dsn) as connection:
        count = connection.execute("SELECT count(*) FROM platform_content.outbox").fetchone()
    with pytest.raises(RuntimeError), g.service.content.repository.transaction():
        g.act("queue")
        raise RuntimeError("simulated interruption")
    assert g.repository.state(g.intent).state_revision == 1
    with psycopg.connect(g.scenario.dsn) as connection:
        assert (
            connection.execute("SELECT count(*) FROM platform_content.outbox").fetchone() == count
        )
    with pytest.raises(psycopg.Error), psycopg.connect(g.scenario.dsn) as connection:
        connection.execute("UPDATE platform_content.processing_journal SET disposition='stale'")
    with pytest.raises(psycopg.Error), psycopg.connect(g.scenario.dsn) as connection:
        connection.execute("DELETE FROM platform_content.processing_journal")


def test_new_generation_is_not_promoted_by_old_completion(governance: Fixture) -> None:
    g = governance
    old = g.claim()
    repo = g.service.content.repository
    asset = repo.asset(g.asset)
    with repo.transaction():
        event = repo.event("knowledge_asset.revised", g.asset, g.actor.id, uuid4())
        new_sources = tuple(s.model_copy(update={"id": uuid4()}) for s in asset.sources)
        revised = repo.save_asset(
            g.asset, g.actor.id, "TEST", 2, "New revision", "", "test", uuid4(), event, new_sources
        )
        next_intent = uuid4()
        event = repo.event("knowledge_processing.blocked", g.asset, g.actor.id, uuid4())
        repo.capture(next_intent, uuid4(), revised, g.actor.id, uuid4(), event)
    g.service.register(g.asset, next_intent, g.actor, uuid4(), uuid4())
    complete = g.act("observe", observation=observed(old, "complete"))
    assert complete.source_revision == 1 and complete.state == "complete"
    assert g.repository.state(next_intent).state == "blocked"
    historical = g.service.content.intent(g.asset, g.intent, g.actor, uuid4())
    assert not historical.current and not historical.runtime_eligible and not historical.published


def test_unknown_dependency_prevents_fixture_down(governance: Fixture) -> None:
    g = governance
    with psycopg.connect(g.scenario.dsn) as connection:
        connection.execute(
            "CREATE VIEW platform_content.processing_fixture_view AS "
            "SELECT intent_id FROM platform_content.processing_journal"
        )
    try:
        with pytest.raises(psycopg.Error):
            ProcessingMigrationRunner(g.scenario.dsn).down()
        assert g.repository.state(g.intent).state == "blocked"
    finally:
        with psycopg.connect(g.scenario.dsn) as connection:
            connection.execute("DROP VIEW platform_content.processing_fixture_view")


def test_observer_failure_is_redacted_and_keeps_unknown(governance: Fixture) -> None:
    g = governance
    g.claim()
    pending = g.act("cancel")

    class FailedReadOnlyObserver:
        def observe(self, state: ProcessingState) -> Observation:
            raise RuntimeError("private-provider-token-and-document-text")

    service = ContentProcessingService(g.service.content, g.repository, FailedReadOnlyObserver())
    with pytest.raises(ProcessingConflict) as error:
        service.reconcile(g.asset, g.intent, pending.state_revision, g.actor, uuid4(), uuid4())
    assert str(error.value) == "processing_observation_unavailable"
    assert g.repository.state(g.intent) == pending


def test_cancel_during_observation_fences_the_inflight_result(governance: Fixture) -> None:
    g = governance
    claimed = g.claim()
    pending = g.act("observe", observation=observed(claimed, "unknown"))

    class RacingReadOnlyObserver:
        def observe(self, state: ProcessingState) -> Observation:
            g.service.cancel(g.asset, g.intent, state.state_revision, g.actor, uuid4(), uuid4())
            return observed(state, "complete")

    service = ContentProcessingService(g.service.content, g.repository, RacingReadOnlyObserver())
    with pytest.raises(ProcessingConflict, match="revision_conflict"):
        service.reconcile(g.asset, g.intent, pending.state_revision, g.actor, uuid4(), uuid4())
    current = g.repository.state(g.intent)
    assert current.state == "pending_verification" and current.cancel_requested
