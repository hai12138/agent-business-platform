"""Candidate tests for external Queries: 202 receipt, idempotency, worker evidence."""

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from test_enterprise_query_execution import Harness

from agent_platform_api.agent.errors import PublicationError
from agent_platform_api.agent.publication_query_tests import (
    PublicationQueryTests,
    PublicationQueryTestWorker,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.capability.invocation import InvocationSession


class Fixture:
    def __init__(self) -> None:
        self.h = Harness()
        self.h.invocation.output = {"value": "hello"}
        self.store: dict[UUID, Any] = {}
        self.tests: dict[UUID, Any] = {}
        self.evidence: list[Any] = []
        self.by_key: dict[str, Any] = {}

        def enqueue(command: Any) -> Any:
            if command.idempotency_key in self.by_key:
                prior = self.by_key[command.idempotency_key]
                if prior.command.fingerprint() != command.fingerprint():
                    raise PublicationError("idempotency_conflict")
                return prior
            value = SimpleNamespace(
                id=uuid4(),
                state="queued",
                output={},
                command=command,
                updated_at=datetime.now(UTC),
            )
            self.store[value.id] = value
            self.by_key[command.idempotency_key] = value
            return value

        def dispatch(identity: UUID) -> Any:
            value = self.store[identity]
            if value.state == "queued":
                value.state = self.next_state
                value.output = self.h.invocation.output if self.next_state == "verified" else {}
            return value

        self.next_state = "verified"
        self.h.runtime.enqueue = Mock(side_effect=enqueue)
        self.h.runtime.dispatch = Mock(side_effect=dispatch)
        self.candidate = self.h.candidate.model_copy(update={"business_hash": "a" * 64})
        self.h.candidate = self.candidate
        self.authority = Mock()
        self.frozen_hash = "a" * 64
        publications = self.h.service.publications
        publications.authority = self.authority  # type: ignore[attr-defined]
        publications.require_frozen = Mock()  # type: ignore[attr-defined]
        publications.read_candidate = Mock(return_value=self.candidate)  # type: ignore[attr-defined]
        publications.modeling = SimpleNamespace(  # type: ignore[attr-defined]
            version=lambda _b, _v: SimpleNamespace(
                blueprint=self.h.blueprint, integrity_hash=self.frozen_hash
            )
        )
        publications.repository.candidate = lambda _id: self.candidate  # type: ignore[attr-defined]
        publications.repository.find_test = self.tests.get  # type: ignore[attr-defined]

        def record(evidence: Any, test: Any) -> None:
            if test.id in self.tests:
                raise RuntimeError("duplicate")
            self.evidence.append(evidence)
            self.tests[test.id] = test

        publications.repository.record_query_test = record  # type: ignore[attr-defined]
        invocations = SimpleNamespace(
            get=lambda identity: self.store[identity],
            find_publication_test=lambda c, r: next(
                (
                    v
                    for v in self.store.values()
                    if v.command.publication_test
                    and (
                        v.command.publication_test.candidate_id,
                        v.command.publication_test.request_id,
                    )
                    == (c, r)
                ),
                None,
            ),
            pending_publication_tests=lambda limit: tuple(
                v.id
                for v in self.store.values()
                if v.command.origin == "publication_test"
                and (v.state == "queued" or v.id not in self.tests and v.state == "verified")
            ),
        )
        self.service = PublicationQueryTests(publications, self.h.service, invocations)  # type: ignore[arg-type]
        self.worker = PublicationQueryTestWorker(publications, self.h.service, invocations)  # type: ignore[arg-type]

    def submit(self, request_id: UUID, fields: dict[str, Any] | None = None) -> Any:
        return self.service.submit(
            self.candidate.id,
            fields if fields is not None else self.h.valid(),
            request_id,
            subject=self.h.subject,
            trace_id=uuid4(),
        )


def test_submit_returns_a_queued_receipt_and_is_idempotent_per_request_id() -> None:
    f = Fixture()
    request = uuid4()
    receipt = f.submit(request)
    assert receipt.state == "queued" and receipt.request_id == request and receipt.test_id is None
    command = f.store[receipt.invocation_id].command
    assert (
        command.origin == "publication_test" and command.idempotency_key == f"query-test:{request}"
    )
    assert command.publication_test.candidate_id == f.candidate.id
    assert f.submit(request) == receipt and len(f.store) == 1
    with pytest.raises(PublicationError, match="idempotency_conflict"):
        f.submit(request, {str(f.h.parts["entry"].id): "different"})
    f.h.runtime.dispatch.assert_not_called()


def test_the_worker_dispatches_records_one_passing_test_and_never_duplicates() -> None:
    f = Fixture()
    receipt = f.submit(uuid4())
    assert f.worker.run_once() == (receipt.invocation_id,)
    test = f.tests[receipt.invocation_id]
    assert test.state == "passed" and test.execution_ref == receipt.invocation_id
    assert (
        f.evidence[0].result.fields[0].value == "hello" and f.evidence[0].actor_id == f.h.subject.id
    )
    assert f.worker.run_once() == () and f.worker.run(receipt.invocation_id) is False
    assert len(f.evidence) == 1
    read = f.service.read(f.candidate.id, receipt.request_id, subject=f.h.subject, trace_id=uuid4())
    assert read.state == "passed" and read.test_id == receipt.invocation_id


@pytest.mark.parametrize("state", ["failed", "rejected", "result_unknown"])
def test_failed_or_unknown_calls_record_nothing_and_report_their_state(state: str) -> None:
    f = Fixture()
    f.next_state = state
    receipt = f.submit(uuid4())
    assert f.worker.run_once() == () and not f.tests
    read = f.service.read(f.candidate.id, receipt.request_id, subject=f.h.subject, trace_id=uuid4())
    assert read.state == state and read.error_code == f"enterprise_query_{state}"


@pytest.mark.parametrize("path", ["authority", "business", "frozen"])
def test_each_bail_out_records_one_terminal_failed_test_that_is_never_picked_again(
    path: str,
) -> None:
    f = Fixture()
    receipt = f.submit(uuid4())
    code = {
        "authority": "test_authority_lost",
        "business": "business_changed",
        "frozen": "version_not_frozen",
    }[path]
    if path == "authority":
        f.authority.require_platform.side_effect = AccessDeniedError()
    elif path == "business":
        f.frozen_hash = "c" * 64
    else:
        f.h.service.publications.require_frozen.side_effect = PublicationError("x")  # type: ignore[attr-defined]
    assert f.worker.run(receipt.invocation_id) is False
    test = f.tests[receipt.invocation_id]
    assert test.state == "failed" and test.failure_code == code
    assert f.evidence[0].result.fields == ()
    assert f.worker.run_once() == () and len(f.evidence) == 1
    read = f.service.read(f.candidate.id, receipt.request_id, subject=f.h.subject, trace_id=uuid4())
    assert read.state == "failed" and read.error_code == code
    assert f.worker.run(receipt.invocation_id) is False


def test_a_clean_recheck_still_records_a_pass() -> None:
    f = Fixture()
    receipt = f.submit(uuid4())
    assert f.worker.run(receipt.invocation_id) is True
    assert f.tests[receipt.invocation_id].state == "passed"
    assert f.tests[receipt.invocation_id].failure_code is None


def test_the_worker_ignores_agent_session_invocations() -> None:
    f = Fixture()
    session = InvocationSession(conversation_id=uuid4(), turn_id=uuid4(), tool_call_id=uuid4())
    pending = f.h.service.begin_enterprise(
        uuid4(),
        __import__("agent_platform_api.agent.capability_queries", fromlist=["x"]).QueryInput(
            fields=f.h.valid()
        ),
        subject=f.h.subject,
        trace_id=uuid4(),
        session=session,
    )
    assert f.worker.run_once() == ()
    assert f.worker.run(pending.invocation_id) is False
    f.h.runtime.dispatch.assert_not_called()
