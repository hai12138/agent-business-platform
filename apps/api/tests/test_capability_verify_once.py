"""Platform automatic single verification of an unknown write (no operator grant)."""

from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock
from uuid import UUID, uuid4, uuid5

import pytest

from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.capability import runtime as runtime_module
from agent_platform_api.capability.runtime import CapabilityRuntime


def build(state: str = "result_unknown", existing: Any = None) -> tuple[CapabilityRuntime, Any]:
    original = SimpleNamespace(
        id=uuid4(),
        state=state,
        revision=3,
        command=SimpleNamespace(
            contract=SimpleNamespace(
                verification=SimpleNamespace(
                    query=SimpleNamespace(capability_id=uuid4(), version=1)
                )
            )
        ),
    )
    proof_command = SimpleNamespace(
        deployment_id=uuid4(), idempotency_key="verify.k", model_copy=lambda update: proof_command
    )
    resolved = SimpleNamespace(id=original.id, state="verified")

    @contextmanager
    def transaction() -> Any:
        yield

    value = object.__new__(CapabilityRuntime)
    value.ledger = SimpleNamespace(  # type: ignore[assignment]
        repository=SimpleNamespace(
            require_dispatch_boundary=Mock(),
            transaction=transaction,
            find=Mock(return_value=existing),
        ),
        get=lambda _id: original,
        verify=Mock(return_value=resolved),
    )
    value.registry = SimpleNamespace(  # type: ignore[assignment]
        resolve=lambda *_a: SimpleNamespace(contract=object())
    )
    value._admit = Mock()  # type: ignore[method-assign]
    proof = SimpleNamespace(id=uuid4(), state="queued", command=proof_command)
    value.enqueue = Mock(return_value=proof)  # type: ignore[method-assign]
    value.dispatch = Mock()  # type: ignore[method-assign]
    return value, SimpleNamespace(
        original=original, proof=proof, proof_command=proof_command, resolved=resolved
    )


@pytest.fixture(autouse=True)
def plan(monkeypatch: pytest.MonkeyPatch) -> Mock:
    holder = Mock()
    monkeypatch.setattr(runtime_module, "VerificationPlan", lambda: holder)
    return holder


def test_an_unknown_write_is_verified_once_without_an_operator_grant(plan: Mock) -> None:
    value, parts = build()
    plan.command.return_value = parts.proof_command
    assert value.verify_once(parts.original.id, trace_id=uuid4()) is parts.resolved
    attempt = plan.command.call_args.kwargs["attempt_id"]
    assert attempt == uuid5(parts.original.id, "auto-verify")
    value.enqueue.assert_called_once()
    value.dispatch.assert_called_once_with(parts.proof.id)
    assert value._admit.call_count == 3  # original, then original and proof again
    value.ledger.verify.assert_called_once()


def test_an_already_attempted_verification_is_not_enqueued_or_dispatched_again(
    plan: Mock,
) -> None:
    done = SimpleNamespace(id=uuid4(), state="verified", command=SimpleNamespace())
    value, parts = build(existing=done)
    plan.command.return_value = parts.proof_command
    value.verify_once(parts.original.id, trace_id=uuid4())
    value.enqueue.assert_not_called()
    value.dispatch.assert_not_called()
    assert value.ledger.verify.call_args.args[1] == done.id


@pytest.mark.parametrize("state", ["verified", "failed", "rejected", "queued", "dispatching"])
def test_only_result_unknown_is_touched(state: str, plan: Mock) -> None:
    value, parts = build(state=state)
    assert value.verify_once(parts.original.id, trace_id=uuid4()) is parts.original
    value.enqueue.assert_not_called()
    value.dispatch.assert_not_called()
    value.ledger.verify.assert_not_called()


def test_a_still_unknown_result_stays_unknown_and_is_never_retried(plan: Mock) -> None:
    value, parts = build()
    plan.command.return_value = parts.proof_command
    still = SimpleNamespace(id=parts.original.id, state="result_unknown")
    value.ledger.verify.return_value = still
    assert value.verify_once(parts.original.id, trace_id=uuid4()) is still
    value.dispatch.assert_called_once()


def test_admission_denial_stops_before_any_enqueue(plan: Mock) -> None:
    value, parts = build()
    value._admit.side_effect = AccessDeniedError()
    with pytest.raises(AccessDeniedError):
        value.verify_once(parts.original.id, trace_id=uuid4())
    value.enqueue.assert_not_called()
    value.dispatch.assert_not_called()
    assert isinstance(parts.original.id, UUID)
