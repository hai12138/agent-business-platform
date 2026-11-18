import threading
import time
from contextlib import contextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from test_access_postgres import DSN
from test_agent_session_guard_postgres import *  # noqa: F403 -- provider ledger fixture chain
from test_agent_session_ledger_postgres import (
    Session,
    claim_for,
    session_admission,
    session_step,  # noqa: F401 -- fixture
)

from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.provider_execution import agent_session as module
from agent_platform_api.provider_execution.deadline import NetworkDeadline, _resolver_slot
from agent_platform_api.provider_execution.domain import ProviderCompletion
from agent_platform_api.provider_execution.policy_limits import PolicyUsageRepository


class _Execution:
    def __init__(self, started: list[float], finished: list[float]) -> None:
        self.started, self.finished = started, finished

    def execute(self, *args: Any, **kwargs: Any) -> Any:
        self.started.append(time.monotonic())
        time.sleep(0.4)
        self.finished.append(time.monotonic())
        return SimpleNamespace(output={"body_base64": "AAAA"})


def test_two_steps_overlap_in_time(monkeypatch: pytest.MonkeyPatch) -> None:
    started: list[float] = []
    finished: list[float] = []
    model_policy = SimpleNamespace(approved_by=uuid4(), model_dump=lambda mode="json": {"p": 1})
    scope = SimpleNamespace(registry_id=uuid4(), model_dump=lambda mode="json": {"s": 1})

    @contextmanager
    def transaction():  # type: ignore[no-untyped-def]
        yield

    runtime = SimpleNamespace(
        credentials=SimpleNamespace(repository=SimpleNamespace(transaction=transaction)),
        repository=SimpleNamespace(admit=lambda admission: None),
        policy=lambda registry: model_policy,
        closed=False,
    )
    monkeypatch.setattr(
        module,
        "candidate_admission",
        lambda *a, **k: (model_policy, SimpleNamespace(id=uuid4()), _Execution(started, finished)),
    )
    executor = module.ProviderStepExecutor(runtime, lambda ref: scope)  # type: ignore[arg-type]
    reference = ResourceReference(resource_id=uuid4(), version="1")

    def call() -> None:
        executor(
            uuid4(),
            {},
            (),
            subject=SimpleNamespace(),
            owner=uuid4(),
            trace=uuid4(),  # type: ignore[arg-type]
            policy=reference,
            cancelled=lambda: False,
        )

    threads = [threading.Thread(target=call) for _ in range(2)]
    begin = time.monotonic()
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert time.monotonic() - begin < 0.75
    assert max(started) < min(finished)  # the provider windows overlap


def test_resolver_slot_waits_within_the_deadline_then_times_out() -> None:
    deadline = NetworkDeadline(5)
    assert _resolver_slot.acquire(blocking=False)
    release = threading.Timer(0.3, _resolver_slot.release)
    release.start()
    try:
        assert deadline.resolve(lambda: "ok") == "ok"
    finally:
        release.join()
        deadline.close()
    short = NetworkDeadline(0.3)
    assert _resolver_slot.acquire(blocking=False)
    try:
        with pytest.raises(TimeoutError, match="provider_deadline"):
            short.resolve(lambda: "never")
    finally:
        _resolver_slot.release()
        short.close()


@pytest.mark.integration
@pytest.mark.skipif(DSN is None, reason="isolated DB required")
def test_usage_counts_session_step_claims(session_step: Session) -> None:  # noqa: F811
    repository = session_step.shared.case.ledger.repository
    admission = session_admission(session_step)
    repository.admit(admission)
    claim = claim_for(admission, session_step)
    assert repository.reserve(claim)
    usage = PolicyUsageRepository(session_step.dsn)
    pending = usage.usage(session_step.policy)
    assert pending.active == 1 and pending.minute_requests == 1
    repository.complete(
        ProviderCompletion(
            claim_id=claim.id,
            status="passed",
            evidence_kind="real_provider",
            cost_minor_units=1,
            input_tokens=100,
            output_tokens=10,
            output_hash="b" * 64,
            completed_at=datetime.now(UTC),
            trace_id=claim.trace_id,
        )
    )
    done = usage.usage(session_step.policy)
    assert done.active == 0 and done.daily_tokens >= 110
