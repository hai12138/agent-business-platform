"""Candidate tests for external Actions: queued write, one auto-verify, terminal outcomes."""

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from test_blueprint_capability_queries import action_parts

from agent_platform_api.agent.errors import PublicationError
from agent_platform_api.agent.publication import (
    CapabilityMapping,
    validate_action_mapping,
)
from agent_platform_api.agent.publication_action_tests import (
    PublicationActionTests,
    PublicationActionTestWorker,
)
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.capability.errors import CapabilityConflict


class Fixture:
    def __init__(self, origin: str = "publication_test", kind: str = "Action") -> None:
        self.subject = Subject(uuid4(), SubjectKind.HUMAN)
        self.candidate = SimpleNamespace(
            id=uuid4(),
            digest="d" * 64,
            business_hash="a" * 64,
            mapping=SimpleNamespace(business_id=uuid4(), business_version_id=uuid4()),
        )
        self.request_id = uuid4()
        command = SimpleNamespace(
            origin=origin,
            publication_test=SimpleNamespace(
                candidate_id=self.candidate.id, request_id=self.request_id
            ),
            contract=SimpleNamespace(kind=kind),
            initiated_by=self.subject.id,
            trace_id=uuid4(),
        )
        self.invocation = SimpleNamespace(
            id=uuid4(), state="queued", command=command, updated_at=datetime.now(UTC)
        )
        self.tests: dict[UUID, Any] = {}
        self.evidence: list[tuple[Any, str]] = []
        self.frozen_hash = "a" * 64
        self.after_dispatch = "verified"
        self.after_verify: str | None = None
        self.authority = Mock()
        self.verify_calls = 0

        def dispatch(_id: UUID) -> None:
            self.invocation.state = self.after_dispatch

        def verify(_id: UUID, *, trace_id: UUID) -> None:
            self.verify_calls += 1
            if self.after_verify:
                self.invocation.state = self.after_verify

        self.capabilities = SimpleNamespace(
            dispatch=Mock(side_effect=dispatch), verify_once=Mock(side_effect=verify)
        )
        self.queries = SimpleNamespace(
            capabilities=self.capabilities,
            begin_action_test=Mock(return_value=self.invocation.id),
        )

        def record(test: Any, state: str) -> None:
            if test.id in self.tests:
                raise RuntimeError("duplicate")
            self.tests[test.id] = test
            self.evidence.append((test, state))

        self.publications = SimpleNamespace(
            authority=self.authority,
            require_frozen=Mock(),
            read_candidate=Mock(),
            modeling=SimpleNamespace(
                version=lambda _b, _v: SimpleNamespace(integrity_hash=self.frozen_hash)
            ),
            repository=SimpleNamespace(
                transaction=lambda: __import__("contextlib").nullcontext(),
                candidate=lambda _id: self.candidate,
                find_test=self.tests.get,
                record_enterprise_action_test=record,
            ),
        )
        self.invocations = SimpleNamespace(
            get=lambda _id: self.invocation,
            find_publication_test=lambda c, r: (
                self.invocation if (c, r) == (self.candidate.id, self.request_id) else None
            ),
            pending_action_tests=lambda _limit: (
                () if self.invocation.id in self.tests else (self.invocation.id,)
            ),
        )
        self.worker = PublicationActionTestWorker(
            self.publications,
            self.queries,
            self.invocations,  # type: ignore[arg-type]
        )
        self.service = PublicationActionTests(
            self.publications,
            self.queries,
            self.invocations,  # type: ignore[arg-type]
        )


def test_submit_enqueues_only_and_reads_a_queued_receipt() -> None:
    f = Fixture()
    receipt = f.service.submit(
        f.candidate.id, {}, f.request_id, subject=f.subject, trace_id=uuid4()
    )
    assert receipt.state == "queued" and receipt.test_id is None
    assert f.queries.begin_action_test.call_args.kwargs["request_id"] == f.request_id
    f.capabilities.dispatch.assert_not_called()
    read = f.service.read(f.candidate.id, f.request_id, subject=f.subject, trace_id=uuid4())
    assert read.invocation_id == f.invocation.id
    with pytest.raises(PublicationError, match="test_request_not_found"):
        f.service.read(f.candidate.id, uuid4(), subject=f.subject, trace_id=uuid4())


def test_a_verified_write_records_one_passing_test_and_evidence() -> None:
    f = Fixture()
    assert f.worker.run_once() == (f.invocation.id,)
    test, state = f.evidence[0]
    assert test.state == "passed" and state == "verified" and test.failure_code is None
    assert f.worker.run_once() == () and f.worker.run(f.invocation.id) is False
    assert f.verify_calls == 0
    read = f.service.read(f.candidate.id, f.request_id, subject=f.subject, trace_id=uuid4())
    assert read.state == "passed" and read.test_id == f.invocation.id


def test_an_unknown_result_is_verified_once_and_passes_only_when_verified() -> None:
    f = Fixture()
    f.after_dispatch, f.after_verify = "result_unknown", "verified"
    assert f.worker.run(f.invocation.id) is True
    assert f.verify_calls == 1 and f.evidence[0][0].state == "passed"


def test_a_still_unknown_result_is_a_terminal_failure() -> None:
    f = Fixture()
    f.after_dispatch = "result_unknown"
    assert f.worker.run(f.invocation.id) is False
    test, state = f.evidence[0]
    assert test.state == "failed" and test.failure_code == "enterprise_action_result_unknown"
    assert state == "result_unknown" and f.verify_calls == 1
    assert f.worker.run_once() == ()
    read = f.service.read(f.candidate.id, f.request_id, subject=f.subject, trace_id=uuid4())
    assert read.state == "failed" and read.error_code == "enterprise_action_result_unknown"


@pytest.mark.parametrize("state", ["rejected", "failed"])
def test_a_rejected_write_is_a_terminal_failure(state: str) -> None:
    f = Fixture()
    f.after_dispatch = state
    assert f.worker.run(f.invocation.id) is False
    assert f.evidence[0][0].failure_code == "enterprise_action_rejected"
    assert f.worker.run_once() == ()


def test_verification_admission_denial_leaves_the_write_unknown_and_failed() -> None:
    f = Fixture()
    f.after_dispatch = "result_unknown"
    f.capabilities.verify_once.side_effect = CapabilityConflict("verification_query_unavailable")
    assert f.worker.run(f.invocation.id) is False
    assert f.evidence[0][0].failure_code == "enterprise_action_result_unknown"


@pytest.mark.parametrize("path", ["authority", "business", "frozen"])
def test_each_bail_out_is_one_terminal_failed_test_never_picked_again(path: str) -> None:
    f = Fixture()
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
        f.publications.require_frozen.side_effect = PublicationError("x")
    assert f.worker.run(f.invocation.id) is False
    assert f.evidence[0][0].failure_code == code
    assert f.worker.run_once() == () and len(f.evidence) == 1


def test_the_worker_ignores_non_action_and_non_test_invocations() -> None:
    assert Fixture(origin="agent_session").worker.run(Fixture().invocation.id) is False
    f = Fixture(origin="agent_session")
    assert f.worker.run(f.invocation.id) is False
    q = Fixture(kind="Query")
    assert q.worker.run(q.invocation.id) is False
    assert not f.tests and not q.tests


def test_the_mapping_requires_a_bound_action_declaration() -> None:
    blueprint, parts = action_parts()
    mapping = CapabilityMapping(
        business_id=uuid4(),
        business_version_id=uuid4(),
        capability_id=uuid4(),
        operation="enterprise_action",
    )
    validate_action_mapping(mapping, parts["declaration"], blueprint)
    other = parts["declaration"].model_copy(update={"id": uuid4()})
    with pytest.raises(PublicationError, match="enterprise_action_binding_required"):
        validate_action_mapping(mapping, other, blueprint)
    query = parts["declaration"].model_copy(update={"kind": "Query"})
    with pytest.raises(PublicationError, match="enterprise_action_binding_required"):
        validate_action_mapping(mapping, query, blueprint)
