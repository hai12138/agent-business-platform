"""Non-sending invocation checks and socketless HTTP dispatch handoff regressions."""

from collections.abc import Callable
from contextvars import ContextVar
from copy import deepcopy
from typing import Any
from uuid import UUID, uuid4

import pytest
from dsh_integration_support import FIXTURE_TOKEN
from fastapi import FastAPI
from test_model_credentials_api import HttpResult, request
from test_model_qualification import MemoryRuntime
from test_model_qualification import offline as offline
from test_model_qualification import runtime as runtime

from agent_platform_api.analyst.domain import AnalystError, AnalystMessageRequest
from agent_platform_api.analyst.provider_service import ProviderAnalystService
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.errors import RevisionConflict
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.model_credentials.api import get_service, get_subject, router
from agent_platform_api.model_credentials.domain import CredentialError
from agent_platform_api.provider_execution.domain import ExecutionError


@pytest.fixture(autouse=True)
def memory_calls_in_transaction_thread(monkeypatch: pytest.MonkeyPatch) -> None:
    # MemoryState uses a thread-owned RLock; the production transaction instead
    # propagates its DB connection through ContextVars. Keep these socketless
    # route checks on the fixture transaction's thread, without faking authority.
    async def inline[T](function: Callable[..., T], *args: Any, **kwargs: Any) -> T:
        return function(*args, **kwargs)

    monkeypatch.setattr("agent_platform_api.model_credentials.api.run_in_threadpool", inline)


def service(runtime: MemoryRuntime) -> ProviderAnalystService:
    return ProviderAnalystService(runtime.case.analyst.service, runtime.repository)


def preflight(runtime: MemoryRuntime, conversation: UUID, turn: UUID) -> None:
    runtime.preflight_analyst(
        runtime.case.registry_id, conversation, turn, runtime.case.actor, uuid4(), service(runtime)
    )


def invoke(runtime: MemoryRuntime, conversation: UUID, turn: UUID) -> HttpResult:
    app = FastAPI()
    app.include_router(router)
    app.state.manual_connection_probe = runtime
    app.state.analyst_application = runtime.case.analyst
    app.dependency_overrides[get_subject] = lambda: runtime.case.actor
    app.dependency_overrides[get_service] = lambda: runtime.credentials
    with runtime.case.access.authenticated(FIXTURE_TOKEN):
        return request(
            app,
            "POST",
            f"/v1/model-registry/{runtime.case.registry_id}/connection-tests/invoke",
            {"conversation_id": str(conversation), "turn_id": str(turn)},
        )


class DeferredThread:
    """Keep dispatch explicit in the test; never start a real worker or listener."""

    instances: list["DeferredThread"] = []
    failure = False

    def __init__(self, *, target: Callable[[], None], name: str, daemon: bool) -> None:
        assert name == "explicit-configured-model" and daemon
        self.target, self.started = target, False
        self.instances.append(self)

    def start(self) -> None:
        if self.failure:
            raise RuntimeError("synthetic thread unavailable")
        self.started = True


@pytest.fixture
def threads(monkeypatch: pytest.MonkeyPatch) -> type[DeferredThread]:
    DeferredThread.instances = []
    DeferredThread.failure = False
    monkeypatch.setattr("agent_platform_api.model_credentials.api.Thread", DeferredThread)
    return DeferredThread


def test_business_egress_rejection_is_synchronous_and_releases_slot(
    runtime: MemoryRuntime, threads: type[DeferredThread]
) -> None:
    conversation, turn = runtime.case.start_turn()
    runtime.case.egress.rows = [
        p if p.scope == "platform" else p.model_copy(update={"enabled": False})
        for p in runtime.case.egress.rows
    ]  # a Business rule that was switched off tightens to a refusal
    before = deepcopy(runtime.case.state.data)
    response = invoke(runtime, conversation.id, turn.id)
    assert response.status == 403 and response.body == {"code": "provider_egress_denied"}
    assert not runtime.slot.locked() and not threads.instances
    assert runtime.case.state.data == before and runtime.wire.sent == 1


def test_local_modeling_scope_rejection_is_distinct_and_never_dispatches(
    runtime: MemoryRuntime, threads: type[DeferredThread], monkeypatch: pytest.MonkeyPatch
) -> None:
    conversation, turn = runtime.case.start_turn()
    before = deepcopy(runtime.case.state.data)

    def outside_scope(*_args: object) -> None:
        raise CredentialError("analyst_scope_denied")

    monkeypatch.setattr(runtime, "preflight_analyst", outside_scope)
    response = invoke(runtime, conversation.id, turn.id)
    assert response.status == 403 and response.body == {"code": "analyst_scope_denied"}
    assert not runtime.slot.locked() and not threads.instances
    assert runtime.case.state.data == before and runtime.wire.sent == 1


def test_thread_start_failure_is_finite_and_releases_slot(
    runtime: MemoryRuntime, threads: type[DeferredThread]
) -> None:
    conversation, turn = runtime.case.start_turn()
    threads.failure = True
    before = deepcopy(runtime.case.state.data)
    response = invoke(runtime, conversation.id, turn.id)
    assert response.status == 503 and response.body == {"code": "credential_service_unavailable"}
    assert not runtime.slot.locked() and runtime.thread is None
    assert runtime.case.state.data == before and runtime.wire.sent == 1


def test_preflight_never_resolves_secret_admits_claims_or_sends(
    runtime: MemoryRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    conversation, turn = runtime.case.start_turn()
    before = deepcopy(runtime.case.state.data)

    def forbidden(*_args: object, **_kwargs: object) -> Any:
        raise AssertionError("preflight must not resolve, persist admission or dispatch")

    monkeypatch.setattr(runtime.credentials.store, "resolve", forbidden)
    monkeypatch.setattr(runtime.repository, "admit", forbidden)
    monkeypatch.setattr(runtime.wire, "run_claim", forbidden)
    preflight(runtime, conversation.id, turn.id)
    assert runtime.case.state.data == before and runtime.wire.sent == 1
    assert not runtime.slot.locked()


@pytest.mark.parametrize("status", ["generating", "questions", "proposal", "failed", "cancelled"])
def test_nonaccepted_turn_is_a_synchronous_conflict_without_dispatch(
    runtime: MemoryRuntime, threads: type[DeferredThread], status: str
) -> None:
    conversation, turn = runtime.case.start_turn()
    runtime.case.state.data["turns"][turn.id] = turn.model_copy(update={"status": status})
    before = deepcopy(runtime.case.state.data)
    response = invoke(runtime, conversation.id, turn.id)
    assert response.status == 409 and response.body == {"code": "access_conflict"}
    assert not runtime.slot.locked() and not threads.instances
    assert runtime.case.state.data == before and runtime.wire.sent == 1


def test_accepted_turn_with_retained_job_cannot_restart(runtime: MemoryRuntime) -> None:
    conversation, turn = runtime.case.start_turn()
    with runtime.case.access.authenticated(FIXTURE_TOKEN):
        runtime.case.analyst.prepare_generation(conversation.id, turn.id)
    prepared = runtime.case.state.data["turns"][turn.id]
    assert prepared.job is not None
    runtime.case.state.data["turns"][turn.id] = prepared.model_copy(update={"status": "accepted"})
    before = deepcopy(runtime.case.state.data)
    with pytest.raises(AnalystError, match="analyst_turn_not_accepted"):
        preflight(runtime, conversation.id, turn.id)
    assert runtime.case.state.data == before and runtime.wire.sent == 1


def test_historical_accepted_turn_with_newer_message_is_rejected(runtime: MemoryRuntime) -> None:
    conversation, turn = runtime.case.start_turn()
    # A retained pre-single-open-turn history remains a valid negative fixture.
    # Construct those old rows through the repository; new send now rejects them.
    request = AnalystMessageRequest(
        expected_conversation_revision=conversation.revision,
        expected_business_revision=1,
        idempotency_key="synthetic-later-message",
        text="A newer fictional question",
    )
    later = turn.model_copy(
        update={
            "id": uuid4(),
            "message_id": uuid4(),
            "request": request,
            "input_hash": snapshot_hash(request.model_dump(mode="json")),
        }
    )
    original_message = runtime.case.analyst.repository.messages(conversation.id)[0]
    runtime.case.analyst.repository.save_turn(
        later,
        0,
        original_message.model_copy(
            update={
                "id": later.message_id,
                "turn_id": later.id,
                "text": request.text,
            }
        ),
    )
    before = deepcopy(runtime.case.state.data)
    with pytest.raises(AnalystError, match="analyst_turn_context_conflict"):
        preflight(runtime, conversation.id, turn.id)
    assert runtime.case.state.data == before and runtime.wire.sent == 1


@pytest.mark.parametrize("status", ["generating", "failed"])
def test_provider_execution_turn_never_reenters_dispatch(
    runtime: MemoryRuntime, threads: type[DeferredThread], status: str
) -> None:
    conversation, turn = runtime.case.start_turn()
    provider = service(runtime)
    admission = runtime.case.admission(provider.context(conversation, turn.id))
    provider.prepare(conversation, turn.id, admission.id, uuid4())
    prepared = runtime.case.state.data["turns"][turn.id]
    runtime.case.state.data["turns"][turn.id] = prepared.model_copy(update={"status": status})
    before = deepcopy(runtime.case.state.data)
    response = invoke(runtime, conversation.id, turn.id)
    assert response.status == 409 and response.body == {"code": "access_conflict"}
    assert not runtime.slot.locked() and not threads.instances
    assert runtime.case.state.data == before and runtime.wire.sent == 1


@pytest.mark.parametrize("change", ["owner", "permission", "egress", "revision", "policy"])
def test_current_owner_authority_revision_and_policy_are_rechecked(
    runtime: MemoryRuntime, change: str
) -> None:
    conversation, turn = runtime.case.start_turn()
    if change == "owner":
        runtime.case.state.data["conversations"][conversation.id] = conversation.model_copy(
            update={"owner_id": uuid4()}
        )
    elif change == "permission":
        runtime.case.security.policies = tuple(
            p for p in runtime.case.security.policies if p.action != "propose"
        )
    elif change == "egress":
        runtime.case.egress.rows = [
            p if p.scope == "platform" else p.model_copy(update={"enabled": False})
            for p in runtime.case.egress.rows
        ]  # a Business rule that was switched off tightens to a refusal
    elif change == "revision":
        business = runtime.case.state.data["businesses"][conversation.business_id]
        runtime.case.state.data["businesses"][business.id] = business.model_copy(
            update={"revision": business.revision + 1}
        )
    else:
        runtime.current_policy = runtime.current_policy.model_copy(update={"allow_analyst": False})
    before = deepcopy(runtime.case.state.data)
    with pytest.raises((CredentialError, AccessDeniedError, ExecutionError, RevisionConflict)):
        preflight(runtime, conversation.id, turn.id)
    assert runtime.case.state.data == before and runtime.wire.sent == 1


def test_preflight_failure_releases_slot_and_does_not_create_thread(
    runtime: MemoryRuntime, threads: type[DeferredThread], monkeypatch: pytest.MonkeyPatch
) -> None:
    conversation, turn = runtime.case.start_turn()

    def rejected(*_args: object, **_kwargs: object) -> None:
        assert runtime.slot.locked()
        raise CredentialError("connection_test_unconfigured")

    monkeypatch.setattr(runtime, "preflight_analyst", rejected)
    response = invoke(runtime, conversation.id, turn.id)
    assert response.status == 503 and response.body == {"code": "connection_test_unconfigured"}
    assert not runtime.slot.locked() and not threads.instances and runtime.wire.sent == 1


def test_success_holds_slot_until_isolated_worker_and_rechecks_current_state(
    runtime: MemoryRuntime, threads: type[DeferredThread], monkeypatch: pytest.MonkeyPatch
) -> None:
    conversation, turn = runtime.case.start_turn()
    marker: ContextVar[bool] = ContextVar("synthetic_http_context", default=False)
    marker.set(True)
    original = runtime.run_analyst
    calls = 0

    def observed(*args: Any, **kwargs: Any) -> None:
        nonlocal calls
        calls += 1
        assert not marker.get() and runtime.slot.locked()
        original(*args, **kwargs)

    monkeypatch.setattr(runtime, "run_analyst", observed)
    before = deepcopy(runtime.case.state.data)
    response = invoke(runtime, conversation.id, turn.id)
    assert response.status == 202
    assert response.body == {"conversation_id": str(conversation.id), "turn_id": str(turn.id)}
    assert runtime.slot.locked() and len(threads.instances) == 1 and threads.instances[0].started
    assert runtime.case.state.data == before and runtime.wire.sent == 1
    # Revocation between 202 and worker start must still prevent admission and dispatch.
    runtime.case.egress.rows = [
        p if p.scope == "platform" else p.model_copy(update={"enabled": False})
        for p in runtime.case.egress.rows
    ]  # a Business rule that was switched off tightens to a refusal
    threads.instances[0].target()
    assert calls == 1 and not runtime.slot.locked()
    assert runtime.case.state.data == before and runtime.wire.sent == 1


def test_busy_slot_stays_owned_and_no_second_thread_is_created(
    runtime: MemoryRuntime, threads: type[DeferredThread]
) -> None:
    conversation, turn = runtime.case.start_turn()
    assert runtime.slot.acquire(blocking=False)
    try:
        response = invoke(runtime, conversation.id, turn.id)
        assert response.status == 409
        assert response.body == {"code": "connection_test_busy"}
        assert runtime.slot.locked() and not threads.instances and runtime.wire.sent == 1
    finally:
        runtime.slot.release()


def test_exact_accepted_turn_is_dispatched_once_after_preflight(
    runtime: MemoryRuntime, threads: type[DeferredThread]
) -> None:
    conversation, turn = runtime.case.start_turn()
    response = invoke(runtime, conversation.id, turn.id)
    assert response.status == 202 and runtime.wire.sent == 1
    assert len(threads.instances) == 1
    threads.instances[0].target()
    result = runtime.case.analyst.repository.turn(conversation.id, turn.id)
    assert result.status == "questions" and result.job is not None
    assert runtime.wire.sent == 2 and not runtime.slot.locked()
    retained = deepcopy(runtime.case.state.data)
    repeated = invoke(runtime, conversation.id, turn.id)
    assert repeated.status == 409 and repeated.body == {"code": "access_conflict"}
    assert len(threads.instances) == 1 and runtime.wire.sent == 2
    assert runtime.case.state.data == retained and not runtime.slot.locked()
