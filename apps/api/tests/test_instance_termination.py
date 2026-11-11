from contextlib import contextmanager
from dataclasses import replace
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.runtime.domain import CommandReceipt, RuntimeConflict
from agent_platform_api.runtime.termination import (
    InstanceTermination,
    InstanceTerminationDispatcher,
    TerminateRequest,
)

ACTOR = Subject(uuid4(), SubjectKind.HUMAN)


class Repo:
    def __init__(self, state: str = "running", environment: str = "TEST") -> None:
        self.instance_value = SimpleNamespace(
            id=uuid4(),
            business_id=uuid4(),
            version_id=uuid4(),
            deployment_id=uuid4(),
            workflow_state=state,
            process_instance_id="proc-1",
            revision=3,
            definition_id="def-1",
        )
        self.environment = environment
        self.receipts: dict = {}
        self.events: list[str] = []
        self.pending = False

    @contextmanager
    def transaction(self):
        yield

    def require_dispatch_boundary(self) -> None: ...
    def existing(self, actor, key):
        return next(
            (r for r in self.receipts.values() if r.actor_id == actor and r.key == key), None
        )

    def instance(self, _id):
        return self.instance_value

    def deployment(self, _id):
        return SimpleNamespace(environment=self.environment)

    def has_pending_instance_command(self, _id):
        return self.pending

    def store_receipt(self, receipt):
        self.receipts[receipt.id] = receipt

    def append_event(self, receipt, event):
        self.events.append(event)

    def receipt(self, identifier):
        return self.receipts[identifier]

    def advance(self, receipt, state, *, error_code=None):
        updated = receipt.model_copy(
            update={"state": state, "error_code": error_code, "revision": receipt.revision + 1}
        )
        self.receipts[receipt.id] = updated
        return updated


class Authority:
    def __init__(self, allowed: bool = True) -> None:
        self.allowed, self.calls = allowed, []

    def require_platform(self, subject, resource, action, target, trace):
        self.calls.append((resource, action, target))
        if not self.allowed:
            raise AccessDeniedError()


class Commands:
    def __init__(self, repo: Repo) -> None:
        self.repo, self.terminated = repo, []

    def terminate_instance(self, receipt):
        self.terminated.append(receipt.id)
        self.repo.instance_value.workflow_state = "cancelled"
        return self.repo.advance(receipt, "succeeded")


class Engine:
    def __init__(self, error=None, record=None) -> None:
        self.cancelled, self.error, self.record = [], error, record

    def cancel_instance(self, instance_id, command_id, trace):
        self.cancelled.append((instance_id, command_id))
        return SimpleNamespace(error=self.error, records=())

    def instance(self, instance_id, trace, history=False):
        return SimpleNamespace(error=None, records=(self.record,) if self.record else ())


def body(key: str = "k1", expected: int = 3, reason: str = "卡住的测试流程") -> TerminateRequest:
    return TerminateRequest(expected_revision=expected, reason=reason, idempotency_key=key)


def service(repo: Repo, allowed: bool = True):
    authority = Authority(allowed)
    return InstanceTermination(repo, Commands(repo), authority), authority  # type: ignore[arg-type]


def test_admin_request_creates_one_terminate_command_and_replays_by_key() -> None:
    repo = Repo()
    svc, authority = service(repo)
    receipt = svc.request(repo.instance_value.id, body(), subject=ACTOR, trace_id=uuid4())
    assert (receipt.kind, receipt.state, receipt.target_id) == (
        "terminate",
        "pending",
        repo.instance_value.id,
    )
    assert authority.calls == [("runtime_test_instance", "terminate", repo.instance_value.id)]
    assert svc.request(repo.instance_value.id, body(), subject=ACTOR, trace_id=uuid4()) == receipt
    assert len(repo.receipts) == 1 and repo.events == ["instance.terminate_requested"]
    with pytest.raises(RuntimeConflict, match="idempotency_key_conflict"):
        svc.request(
            repo.instance_value.id, body(reason="另一个原因"), subject=ACTOR, trace_id=uuid4()
        )


def test_denied_prod_ended_stale_and_pending_requests_are_rejected() -> None:
    repo = Repo()
    svc, _ = service(repo, allowed=False)
    with pytest.raises(AccessDeniedError):
        svc.request(repo.instance_value.id, body(), subject=ACTOR, trace_id=uuid4())
    assert not repo.receipts
    for kwargs, code in (
        ({"environment": "PROD"}, "instance_not_test_environment"),
        ({"state": "completed"}, "instance_already_ended"),
        ({"state": "cancelled"}, "instance_already_ended"),
        ({"state": "starting"}, "instance_not_terminable"),
    ):
        broken = Repo(**kwargs)
        with pytest.raises(RuntimeConflict, match=code):
            service(broken)[0].request(
                broken.instance_value.id, body(), subject=ACTOR, trace_id=uuid4()
            )
    stale = Repo()
    with pytest.raises(RuntimeConflict, match="instance_revision_conflict"):
        service(stale)[0].request(
            stale.instance_value.id, body(expected=2), subject=ACTOR, trace_id=uuid4()
        )
    busy = Repo()
    busy.pending = True
    with pytest.raises(RuntimeConflict, match="instance_command_pending"):
        service(busy)[0].request(busy.instance_value.id, body(), subject=ACTOR, trace_id=uuid4())


def test_request_validation() -> None:
    for bad in (
        {"reason": ""},
        {"reason": "x" * 501},
        {"expected_revision": 0},
        {"key": "bad key"},
    ):
        with pytest.raises(ValidationError):
            TerminateRequest(
                expected_revision=bad.get("expected_revision", 1),
                reason=bad.get("reason", "ok"),
                idempotency_key=bad.get("key", "k"),
            )


def test_dispatch_cancels_the_engine_instance_with_the_command_id_then_closes_the_instance() -> (
    None
):
    repo = Repo()
    svc, _ = service(repo)
    receipt = svc.request(repo.instance_value.id, body(), subject=ACTOR, trace_id=uuid4())
    engine, commands = Engine(), Commands(repo)
    done = InstanceTerminationDispatcher(repo, commands, engine).dispatch(receipt.id)  # type: ignore[arg-type]
    assert engine.cancelled == [("proc-1", str(receipt.id))]
    assert done.state == "succeeded" and commands.terminated == [receipt.id]
    assert repo.instance_value.workflow_state == "cancelled"


def test_engine_failure_never_closes_the_instance_and_unknown_outcome_is_retained() -> None:
    for outcome_unknown, state in ((False, "failed"), (True, "outcome_unknown")):
        repo = Repo()
        receipt = service(repo)[0].request(
            repo.instance_value.id, body(), subject=ACTOR, trace_id=uuid4()
        )
        error = SimpleNamespace(code="engine_unavailable", outcome_unknown=outcome_unknown)
        commands = Commands(repo)
        done = InstanceTerminationDispatcher(repo, commands, Engine(error=error)).dispatch(
            receipt.id
        )  # type: ignore[arg-type]
        assert done.state == state and commands.terminated == []
        assert repo.instance_value.workflow_state == "running"


def test_reconcile_requires_the_ended_record_with_this_commands_delete_reason() -> None:
    repo = Repo()
    receipt = service(repo)[0].request(
        repo.instance_value.id, body(), subject=ACTOR, trace_id=uuid4()
    )
    receipt = repo.advance(repo.advance(receipt, "dispatching"), "outcome_unknown")
    instance = repo.instance_value
    record = SimpleNamespace(
        id=instance.process_instance_id,
        definition_id=instance.definition_id,
        business_key=str(instance.id),
        ended=True,
        delete_reason="platform-command:" + str(receipt.id),
    )
    for broken in (replace_record(record, ended=False), replace_record(record, delete_reason="x")):
        commands = Commands(repo)
        InstanceTerminationDispatcher(repo, commands, Engine(record=broken)).reconcile(receipt.id)  # type: ignore[arg-type]
        assert commands.terminated == []
    commands = Commands(repo)
    done = InstanceTerminationDispatcher(repo, commands, Engine(record=record)).reconcile(
        receipt.id
    )  # type: ignore[arg-type]
    assert done.state == "succeeded" and commands.terminated == [receipt.id]


def replace_record(record: SimpleNamespace, **changes: object) -> SimpleNamespace:
    return SimpleNamespace(**{**vars(record), **changes})


def test_receipt_kind_is_part_of_the_receipt_contract() -> None:
    assert "terminate" in CommandReceipt.model_fields["kind"].annotation.__args__  # type: ignore[union-attr]
    assert replace  # keep dataclasses.replace import referenced for typing helpers
