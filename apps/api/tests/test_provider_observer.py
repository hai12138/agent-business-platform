"""Synthetic observer capture only. Existing offline fixture forbids all DNS/socket I/O."""

import json
import ssl
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import FrozenInstanceError
from threading import Barrier
from typing import Any, cast
from uuid import UUID, uuid4

import pytest
from pydantic import SecretStr
from test_deepseek_protocol import configured, response
from test_deepseek_protocol import deepseek as deepseek
from test_model_credentials import Fixture
from test_provider_diagnostic_gaps import (
    SECRET,
    OfflineExecution,
    ReceiptFailureLedger,
    private_output,
)
from test_provider_http import OfflineConnection, OfflineResponse, OfflineWire
from test_provider_http import wire as wire

from agent_platform_api.provider_execution import transport as transport_module
from agent_platform_api.provider_execution.domain import CONNECTION_PROBE, ExecutionError
from agent_platform_api.provider_execution.observer import (
    MAX_ELAPSED_MS,
    DshReceiptDiagnostic,
    FailureClass,
    ObservedCall,
    ProviderStage,
    ProviderStageEvent,
    observe,
    observe_dsh_boundary,
    observe_dsh_receipt,
    observing,
)
from agent_platform_api.provider_execution.transport import AdmittedHTTPStransport
from agent_platform_api.provider_http import ProviderHttpClient

S = ProviderStage
F = FailureClass
BASE = [S.DISPATCH_ENTERED, S.TLS_CONNECTED, S.REQUEST_ENTERED, S.HTTP_STATUS_RECEIVED]


class Capture:
    def __init__(self, *, fails: bool = False) -> None:
        self.events: list[ProviderStageEvent] = []
        self.fails = fails

    def observe(self, event: ProviderStageEvent) -> None:
        self.events.append(event)
        if self.fails:
            raise RuntimeError(SECRET)


@pytest.mark.parametrize("sink_fails", [False, True])
@pytest.mark.parametrize(
    ("fault", "stages", "failure", "receipt_status", "requests"),
    [
        ("valid", [*BASE, S.RESPONSE_DECODED, S.RESPONSE_VALIDATED], F.NONE, "passed", 1),
        ("connect_timeout", [S.DISPATCH_ENTERED, S.TLS_FAILED], F.TIMEOUT, "blocked", 0),
        ("tls", [S.DISPATCH_ENTERED, S.TLS_FAILED], F.TLS_ERROR, "blocked", 0),
        ("request_timeout", [*BASE[:3], S.REQUEST_FAILED], F.TIMEOUT, "unknown", 1),
        ("status_timeout", [*BASE[:3], S.HTTP_STATUS_FAILED], F.TIMEOUT, "unknown", 1),
        ("read_timeout", [*BASE, S.RESPONSE_READ_FAILED], F.TIMEOUT, "unknown", 1),
        ("http_401", [*BASE, S.HTTP_REJECTED], F.HTTP_REJECTED, "unknown", 1),
        ("http_403", [*BASE, S.HTTP_REJECTED], F.HTTP_REJECTED, "unknown", 1),
        ("http_429", [*BASE, S.HTTP_REJECTED], F.HTTP_REJECTED, "unknown", 1),
        ("http_500", [*BASE, S.HTTP_REJECTED], F.HTTP_REJECTED, "unknown", 1),
        ("http_503", [*BASE, S.HTTP_REJECTED], F.HTTP_REJECTED, "unknown", 1),
        ("json", [*BASE, S.DECODE_FAILED], F.DECODE_ERROR, "unknown", 1),
        ("utf8", [*BASE, S.DECODE_FAILED], F.DECODE_ERROR, "unknown", 1),
        (
            "inner_json",
            [*BASE, S.RESPONSE_DECODED, S.VALIDATION_FAILED],
            F.DECODE_ERROR,
            "unknown",
            1,
        ),
        ("empty", [*BASE, S.RESPONSE_DECODED, S.VALIDATION_FAILED], F.SCHEMA_ERROR, "unknown", 1),
        (
            "reasoning_only",
            [*BASE, S.RESPONSE_DECODED, S.VALIDATION_FAILED],
            F.SCHEMA_ERROR,
            "unknown",
            1,
        ),
        (
            "truncated",
            [*BASE, S.RESPONSE_DECODED, S.VALIDATION_FAILED],
            F.SCHEMA_ERROR,
            "unknown",
            1,
        ),
        ("output_bytes", [*BASE, S.RESPONSE_READ_FAILED], F.OUTPUT_LIMIT, "unknown", 1),
    ],
)
def test_admitted_transport_emits_only_observed_facts_and_preserves_accounting(
    deepseek: OfflineWire,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
    fault: str,
    stages: list[ProviderStage],
    failure: FailureClass,
    receipt_status: str,
    requests: int,
    sink_fails: bool,
) -> None:
    caplog.set_level("DEBUG")
    fixture = Fixture(synthetic=False)
    ledger = ReceiptFailureLedger(fixture)
    execution = OfflineExecution(fixture.service, ledger)
    sink = Capture(fails=sink_fails)
    execution._observer = sink
    execution.transport = AdmittedHTTPStransport()
    connection = OfflineConnection(deepseek)
    monkeypatch.setattr(connection, "sock", None)

    def connect() -> None:
        if fault == "tls":
            raise ssl.SSLCertVerificationError(SECRET)
        if fault == "connect_timeout":
            raise TimeoutError(SECRET)
        monkeypatch.setattr(connection, "sock", connection)

    monkeypatch.setattr(connection, "connect", connect, raising=False)
    monkeypatch.setattr(
        transport_module, "resolve_destination", lambda *_: ("api.deepseek.com", 443, "8.8.8.8")
    )
    monkeypatch.setattr(transport_module, "PinnedHTTPSConnection", lambda *_: connection)
    monkeypatch.setattr(ledger, "complete", ledger.receipts.append)
    if fault == "request_timeout":
        original = connection.request

        def request(method: str, path: str, *, body: bytes, headers: dict[str, str]) -> None:
            original(method, path, body=body, headers=headers)
            raise TimeoutError(SECRET)

        monkeypatch.setattr(connection, "request", request)
    elif fault in {"status_timeout", "read_timeout"}:

        def timeout(*_args: object) -> Any:
            raise TimeoutError(SECRET)

        if fault == "status_timeout":
            monkeypatch.setattr(connection, "getresponse", timeout)
        else:
            monkeypatch.setattr(OfflineResponse, "read1", timeout)
    raw = response()
    raw["id"] = SECRET
    message = raw["choices"][0]["message"]
    message["content"] = json.dumps({"kind": "questions", "questions": [SECRET]})
    if fault.startswith("http_"):
        deepseek.status = int(fault.removeprefix("http_"))
        deepseek.raw = SECRET.encode()
    elif fault == "json":
        deepseek.raw = SECRET.encode() + b"{"
    elif fault == "utf8":
        deepseek.raw = SECRET.encode() + b"\xff"
    elif fault == "output_bytes":
        deepseek.raw = SECRET.encode() + b"x" * 10000
    else:
        if fault == "inner_json":
            message["content"] = SECRET
        elif fault == "empty":
            message["content"] = ""
        elif fault == "reasoning_only":
            message["content"], message["reasoning_content"] = None, SECRET
        elif fault == "truncated":
            raw["choices"][0]["finish_reason"] = "length"
        deepseek.raw = json.dumps(raw).encode()
    claim_id, trace_id = uuid4(), uuid4()

    def execute() -> None:
        execution.execute(
            ledger.record.id,
            "connection_test",
            claim_id,
            dict(CONNECTION_PROBE),
            subject=fixture.actor,
            trace=trace_id,
        )

    if receipt_status == "passed":
        execute()
    else:
        surfaced = {
            "inner_json": "provider_output_not_json",
            "truncated": "provider_output_truncated",
        }.get(fault, "provider_call_" + receipt_status)
        with pytest.raises(ExecutionError, match=surfaced):
            execute()
    assert len(deepseek.requests) == requests and deepseek.closed == 1
    assert [e.stage for e in sink.events] == [*stages, S.RECEIPT_COMMITTED]
    failures = [e for e in sink.events if e.failure_class is not F.NONE]
    assert [e.failure_class for e in failures] == ([] if failure is F.NONE else [failure])
    assert ledger.receipts[0].status == receipt_status
    assert ledger.claims[claim_id].reserved_minor_units == 10
    assert all(
        (e.claim_id, e.admission_id, e.trace_id) == (claim_id, ledger.record.id, trace_id)
        for e in sink.events
    )
    assert all(
        type(e.elapsed_ms) is int and 0 <= e.elapsed_ms <= MAX_ELAPSED_MS for e in sink.events
    )
    assert SECRET not in json.dumps([e.projection() for e in sink.events])
    assert all(e.http_status == deepseek.status for e in sink.events if e.http_status is not None)
    count = len(sink.events)
    with pytest.raises(ExecutionError, match="provider_already_claimed"):
        execute()
    assert len(sink.events) == count and len(deepseek.requests) == requests
    observe(S.REQUEST_ENTERED)  # The call context was reset on success and exception.
    assert len(sink.events) == count
    private_output(caplog, capsys)


def test_http_observer_never_receives_input_key_response_or_header_material(
    deepseek: OfflineWire,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
) -> None:
    caplog.set_level("DEBUG")
    config, raw, sink = configured(), response(), Capture()
    raw["id"] = SECRET
    raw["choices"][0]["message"]["content"] = json.dumps(
        {"matching_publication_ids": [], "clarification": SECRET}
    )
    deepseek.raw = json.dumps(raw).encode()
    deepseek.media = "application/json; fixture=" + SECRET
    with observing(ObservedCall(sink, UUID(int=71), UUID(int=72), UUID(int=73))):
        result = ProviderHttpClient(config, lambda _ref: SecretStr(SECRET)).generate(
            evidence=config.evidence, context_kind=config.allowed_context, context={"input": SECRET}
        )
    assert result == {"matching_publication_ids": [], "clarification": SECRET}
    assert [e.stage for e in sink.events] == [*BASE[1:], S.RESPONSE_DECODED, S.RESPONSE_VALIDATED]
    assert SECRET not in json.dumps([e.projection() for e in sink.events])
    private_output(caplog, capsys)


@pytest.mark.parametrize("sink_fails", [False, True])
@pytest.mark.parametrize("transport_failed", [False, True])
def test_receipt_failure_observation_cannot_retry_or_replace_unknown(
    wire: OfflineWire,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
    sink_fails: bool,
    transport_failed: bool,
) -> None:
    fixture = Fixture(synthetic=False)
    ledger = ReceiptFailureLedger(fixture)
    execution = OfflineExecution(fixture.service, ledger)
    sink = Capture(fails=sink_fails)
    execution._observer = sink
    execution.transport_failed = transport_failed
    fixture.service.configure_provider(execution, {fixture.registry_id: ledger.record.id})
    test_id = fixture.accept()
    result = fixture.service.run_once(test_id, uuid4())
    assert result.status == "unknown" and result.attempt_count == 1
    expected = S.DISPATCH_FAILED if transport_failed else S.RESPONSE_VALIDATED
    assert [e.stage for e in sink.events] == [S.DISPATCH_ENTERED, expected, S.RECEIPT_WRITE_FAILED]
    assert sink.events[-1].failure_class is F.STORAGE_ERROR
    assert all(e.stage is not S.RECEIPT_COMMITTED for e in sink.events)
    assert SECRET not in json.dumps([e.projection() for e in sink.events])
    assert fixture.service.run_once(test_id, uuid4()) == result
    assert execution.calls == len(ledger.claims) == len(ledger.receipts) == 1
    private_output(caplog, capsys)


@pytest.mark.parametrize("sink_fails", [False, True])
def test_observer_exception_cannot_replace_verified_success(
    wire: OfflineWire, monkeypatch: pytest.MonkeyPatch, sink_fails: bool
) -> None:
    fixture = Fixture(synthetic=False)
    ledger = ReceiptFailureLedger(fixture)
    execution = OfflineExecution(fixture.service, ledger)
    sink = Capture(fails=sink_fails)
    execution._observer = sink
    monkeypatch.setattr(ledger, "complete", ledger.receipts.append)
    outcome = execution.execute(
        ledger.record.id,
        "connection_test",
        uuid4(),
        dict(CONNECTION_PROBE),
        subject=fixture.actor,
        trace=uuid4(),
    )
    assert outcome.receipt.status == "passed" and execution.calls == 1
    assert [e.stage for e in sink.events] == [
        S.DISPATCH_ENTERED,
        S.RESPONSE_VALIDATED,
        S.RECEIPT_COMMITTED,
    ]


def event_values() -> dict[str, Any]:
    return {
        "claim_id": UUID(int=71),
        "admission_id": UUID(int=72),
        "trace_id": UUID(int=73),
        "stage": S.HTTP_STATUS_RECEIVED,
        "failure_class": F.NONE,
        "elapsed_ms": 25,
        "http_status": 429,
    }


@pytest.mark.parametrize("fault_type", [SystemExit, KeyboardInterrupt])
def test_terminating_observer_fault_cannot_replace_success(
    wire: OfflineWire, monkeypatch: pytest.MonkeyPatch, fault_type: type[BaseException]
) -> None:
    fixture = Fixture(synthetic=False)
    ledger = ReceiptFailureLedger(fixture)
    execution = OfflineExecution(fixture.service, ledger)
    sink = Capture()

    def fail(_event: ProviderStageEvent) -> None:
        raise fault_type(SECRET)

    monkeypatch.setattr(sink, "observe", fail)
    execution._observer = sink
    monkeypatch.setattr(ledger, "complete", ledger.receipts.append)
    outcome = execution.execute(
        ledger.record.id,
        "connection_test",
        uuid4(),
        dict(CONNECTION_PROBE),
        subject=fixture.actor,
        trace=uuid4(),
    )
    assert outcome.receipt.status == "passed" and execution.calls == 1


@pytest.mark.parametrize("write_fails", [False, True])
def test_dispatch_and_receipt_observations_are_outside_repository_transactions(
    wire: OfflineWire, monkeypatch: pytest.MonkeyPatch, write_fails: bool
) -> None:
    fixture = Fixture(synthetic=False)
    ledger = ReceiptFailureLedger(fixture)
    execution = OfflineExecution(fixture.service, ledger)
    sink = Capture()
    depth, returned = 0, False
    violations: list[str] = []

    @contextmanager
    def transaction() -> Iterator[None]:
        nonlocal depth
        depth += 1
        try:
            yield
        finally:
            depth -= 1

    def complete(_receipt: object) -> None:
        nonlocal returned
        with transaction():
            if write_fails:
                raise RuntimeError(SECRET)
        returned = True

    def capture(event: ProviderStageEvent) -> None:
        if depth != 0:
            violations.append("transaction_open")
        if event.stage is S.RECEIPT_COMMITTED and not returned:
            violations.append("receipt_not_returned")
        sink.events.append(event)

    monkeypatch.setattr(ledger, "transaction", transaction)
    monkeypatch.setattr(ledger, "complete", complete)
    monkeypatch.setattr(sink, "observe", capture)
    execution._observer = sink

    def execute() -> None:
        execution.execute(
            ledger.record.id,
            "connection_test",
            uuid4(),
            dict(CONNECTION_PROBE),
            subject=fixture.actor,
            trace=uuid4(),
        )

    if write_fails:
        with pytest.raises(RuntimeError, match=SECRET):
            execute()
    else:
        execute()
    assert depth == 0 and execution.calls == 1
    assert not violations
    assert sink.events[0].stage is S.DISPATCH_ENTERED
    assert sink.events[-1].stage is (S.RECEIPT_WRITE_FAILED if write_fails else S.RECEIPT_COMMITTED)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("claim_id", SECRET),
        ("admission_id", SECRET),
        ("trace_id", SECRET),
        ("claim_id", str(UUID(int=71))),
        ("stage", SECRET),
        ("failure_class", SECRET),
        ("elapsed_ms", True),
        ("elapsed_ms", -1),
        ("elapsed_ms", MAX_ELAPSED_MS + 1),
        ("elapsed_ms", 2.5),
        ("elapsed_ms", float("nan")),
        ("http_status", True),
        ("http_status", 99),
        ("http_status", 600),
        ("http_status", 429.0),
        ("http_status", SECRET),
        ("body", SECRET),
        ("headers", SECRET),
    ],
)
def test_closed_event_rejects_strings_secrets_extra_keys_and_invalid_numeric_types(
    key: str, value: Any
) -> None:
    with pytest.raises((ValueError, TypeError)) as caught:
        ProviderStageEvent(**(event_values() | {key: value}))
    assert SECRET not in str(caught.value)


def test_event_is_immutable_and_projection_has_only_closed_fields() -> None:
    event = ProviderStageEvent(**event_values())
    assert set(event.projection()) == set(event_values())
    assert event.projection()["claim_id"] == str(UUID(int=71))
    field = "stage"
    with pytest.raises(FrozenInstanceError):
        setattr(event, field, SECRET)
    field = "headers"
    with pytest.raises((FrozenInstanceError, TypeError)):
        setattr(event, field, SECRET)


@pytest.mark.parametrize("sink_fails", [False, True])
def test_dsh_projection_filters_unknown_fields_nested_material_and_wrong_numeric_types(
    sink_fails: bool,
) -> None:
    sink = Capture(fails=sink_fails)
    with observing(ObservedCall(sink, UUID(int=71), UUID(int=72), UUID(int=73))):
        observe_dsh_receipt(
            {
                "error": {
                    "stage": "http",
                    "code": "rate_limited",
                    "http_status": 429,
                    "message": SECRET,
                    "stack": SECRET,
                },
                "dispatch_count": 1,
                "transport_state": "rejected",
                "content_state": "not_checked",
                "usage_state": "unavailable",
                "finish_reason": None,
                "output": SECRET,
                "usage": {"private": SECRET},
                "context": SECRET,
            },
            "natural_exit",
        )
        observe_dsh_receipt(
            {
                "error": {"stage": SECRET, "code": SECRET, "http_status": True},
                "dispatch_count": True,
                "transport_state": SECRET,
                "content_state": {SECRET: SECRET},
                "usage_state": SECRET,
                "finish_reason": SECRET,
                "output": SECRET,
            },
            SECRET,
        )
        observe_dsh_boundary(SECRET, SECRET)
    projected = [event.projection() for event in sink.events]
    assert {key: value for key, value in projected[0].items() if key.startswith("dsh_")} == {
        "dsh_error_stage": "http",
        "dsh_error_code": "rate_limited",
        "dsh_error_http_status": 429,
        "dsh_dispatch_count": 1,
        "dsh_transport_state": "rejected",
        "dsh_content_state": "not_checked",
        "dsh_usage_state": "unavailable",
        "dsh_cleanup_status": "natural_exit",
    }
    assert all(not key.startswith("dsh_") for item in projected[1:] for key in item)
    assert all("boundary_code" not in item for item in projected)
    assert SECRET not in json.dumps(projected)


@pytest.mark.parametrize(
    "field,value",
    [
        ("error_code", SECRET),
        ("error_stage", SECRET),
        ("finish_reason", SECRET),
        ("transport_state", SECRET),
        ("content_state", SECRET),
        ("usage_state", SECRET),
        ("cleanup_status", SECRET),
        ("dispatch_count", True),
        ("dispatch_count", 2),
        ("error_http_status", True),
        ("error_http_status", 600),
        ("error_http_status", 99),
        ("output", SECRET),
    ],
)
def test_dsh_diagnostic_cannot_be_constructed_with_sensitive_or_unbounded_values(
    field: str, value: Any
) -> None:
    with pytest.raises((ValueError, TypeError)) as caught:
        DshReceiptDiagnostic(**{field: value})
    assert SECRET not in str(caught.value)


@pytest.mark.parametrize("field,value", [("boundary_code", SECRET), ("dsh", {"output": SECRET})])
def test_event_rejects_unvalidated_dsh_data(field: str, value: Any) -> None:
    with pytest.raises(ValueError, match="^invalid_provider_observation$"):
        ProviderStageEvent(**(event_values() | {field: value}))


def test_default_noop_does_not_sample_clock_or_emit(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden() -> float:
        pytest.fail("no-op must not sample the observer clock")

    monkeypatch.setattr(time, "monotonic", forbidden)
    call = ObservedCall(None, UUID(int=71), UUID(int=72), UUID(int=73))
    with observing(call):
        observe(S.DISPATCH_ENTERED)
        observe(S.REQUEST_ENTERED)
        observe_dsh_receipt({"error": {"code": "invalid_content"}}, "natural_exit")
        observe_dsh_boundary("provider_response_unproven", "natural_exit")


@pytest.mark.parametrize("bad_clock", [-1.0, float("nan"), float("inf"), MAX_ELAPSED_MS / 1000 + 1])
def test_invalid_elapsed_observation_is_dropped(
    monkeypatch: pytest.MonkeyPatch, bad_clock: float
) -> None:
    sink = Capture()
    monkeypatch.setattr(time, "monotonic", lambda: 0.0)
    call = ObservedCall(sink, UUID(int=71), UUID(int=72), UUID(int=73))
    monkeypatch.setattr(time, "monotonic", lambda: bad_clock)
    call.emit(S.REQUEST_ENTERED)
    assert not sink.events


def test_invalid_correlation_disables_observation_without_leaking() -> None:
    sink = Capture()
    call = ObservedCall(sink, cast(UUID, SECRET), UUID(int=72), UUID(int=73))
    call.emit(S.REQUEST_ENTERED)
    assert not sink.events


def test_call_context_isolated_between_parallel_threads() -> None:
    sink = Capture()
    barrier = Barrier(2)

    def run(number: int) -> None:
        identity = UUID(int=number)
        with observing(ObservedCall(sink, identity, UUID(int=72), identity)):
            barrier.wait(timeout=3)
            observe(S.REQUEST_ENTERED)
        observe(S.HTTP_STATUS_RECEIVED, http_status=200)

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(run, [71, 73]))
    assert len(sink.events) == 2
    assert {(e.claim_id, e.trace_id) for e in sink.events} == {
        (UUID(int=71), UUID(int=71)),
        (UUID(int=73), UUID(int=73)),
    }
