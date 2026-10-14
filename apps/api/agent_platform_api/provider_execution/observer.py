"""Private, opt-in observations. No logger, sink configuration, I/O or accounting authority."""

import json
import ssl
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol
from uuid import UUID

import psycopg
from pydantic import ValidationError

from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.model_credentials.domain import CredentialError
from agent_platform_api.provider_boundary import ProviderBoundaryError

from .domain import ExecutionError

MAX_ELAPSED_MS = 86_400_000


class ProviderStage(StrEnum):
    DISPATCH_ENTERED = "dispatch_entered"
    TLS_CONNECTED = "tls_connected"
    REQUEST_ENTERED = "request_entered"
    HTTP_STATUS_RECEIVED = "http_status_received"
    RESPONSE_BODY_STARTED = "response_body_started"
    SSE_TERMINAL_RECEIVED = "sse_terminal_received"
    RESPONSE_EOF_RECEIVED = "response_eof_received"
    RESPONSE_DECODED = "response_decoded"
    RESPONSE_VALIDATED = "response_validated"
    DISPATCH_FAILED = "dispatch_failed"
    CURRENT_STATE_FAILED = "current_state_failed"
    CREDENTIAL_RESOLUTION_FAILED = "credential_resolution_failed"
    TLS_FAILED = "tls_failed"
    REQUEST_FAILED = "request_failed"
    HTTP_STATUS_FAILED = "http_status_failed"
    HTTP_REJECTED = "http_rejected"
    RESPONSE_READ_FAILED = "response_read_failed"
    DECODE_FAILED = "decode_failed"
    VALIDATION_FAILED = "validation_failed"
    RECEIPT_COMMITTED = "receipt_committed"
    RECEIPT_WRITE_FAILED = "receipt_write_failed"


class FailureClass(StrEnum):
    NONE = "none"
    TIMEOUT = "timeout"
    TLS_ERROR = "tls_error"
    HTTP_REJECTED = "http_rejected"
    DECODE_ERROR = "decode_error"
    SCHEMA_ERROR = "schema_error"
    OUTPUT_LIMIT = "output_limit"
    BOUNDARY_REJECTED = "boundary_rejected"
    INTERNAL_ERROR = "internal_error"
    STORAGE_ERROR = "storage_error"


@dataclass(frozen=True, slots=True)
class ProviderStageEvent:
    claim_id: UUID
    admission_id: UUID
    trace_id: UUID
    stage: ProviderStage
    failure_class: FailureClass
    elapsed_ms: int
    http_status: int | None = None

    def __post_init__(self) -> None:
        if (
            any(
                type(value) is not UUID
                for value in (self.claim_id, self.admission_id, self.trace_id)
            )
            or type(self.stage) is not ProviderStage
            or type(self.failure_class) is not FailureClass
            or type(self.elapsed_ms) is not int
            or not 0 <= self.elapsed_ms <= MAX_ELAPSED_MS
            or self.http_status is not None
            and (type(self.http_status) is not int or not 100 <= self.http_status <= 599)
        ):
            raise ValueError("invalid_provider_observation")

    def projection(self) -> dict[str, str | int]:
        value: dict[str, str | int] = {
            "claim_id": str(self.claim_id),
            "admission_id": str(self.admission_id),
            "trace_id": str(self.trace_id),
            "stage": self.stage.value,
            "failure_class": self.failure_class.value,
            "elapsed_ms": self.elapsed_ms,
        }
        if self.http_status is not None:
            value["http_status"] = self.http_status
        return value


class ProviderObserver(Protocol):
    def observe(self, event: ProviderStageEvent) -> None: ...


class ObservedCall:
    """Retains only an injected sink, validated IDs, a clock sample and observation flags."""

    def __init__(
        self, observer: ProviderObserver | None, claim_id: UUID, admission_id: UUID, trace_id: UUID
    ) -> None:
        self._observer: ProviderObserver | None = None
        self._ids: tuple[UUID, UUID, UUID] | None = None
        self._started = 0.0
        self._failure_seen = False
        self._validated = False
        if observer is None or any(
            type(value) is not UUID for value in (claim_id, admission_id, trace_id)
        ):
            return
        try:
            self._started = time.monotonic()
            self._ids = claim_id, admission_id, trace_id
            self._observer = observer
        except Exception:
            pass

    def emit(
        self,
        stage: ProviderStage,
        failure_class: FailureClass = FailureClass.NONE,
        http_status: int | None = None,
    ) -> None:
        if self._observer is None or self._ids is None:
            return
        try:
            if stage is ProviderStage.RESPONSE_VALIDATED and self._validated:
                return
            event = ProviderStageEvent(
                *self._ids,
                stage,
                failure_class,
                int((time.monotonic() - self._started) * 1000),
                http_status,
            )
            self._failure_seen |= failure_class is not FailureClass.NONE
            self._validated |= stage is ProviderStage.RESPONSE_VALIDATED
            try:
                self._observer.observe(event)
            except BaseException:
                # Even a terminating callback fault cannot replace the retained call outcome.
                pass
        except Exception:
            # Never format/log the sink's exception, or let it replace a business outcome.
            pass

    def fail(
        self, stage: ProviderStage, failure_class: FailureClass, http_status: int | None = None
    ) -> None:
        if not self._failure_seen:
            self.emit(stage, failure_class, http_status)


_call: ContextVar[ObservedCall | None] = ContextVar("provider_observed_call", default=None)


@contextmanager
def observing(call: ObservedCall) -> Iterator[None]:
    token = _call.set(call)
    try:
        yield
    finally:
        _call.reset(token)


def observe(
    stage: ProviderStage,
    failure_class: FailureClass = FailureClass.NONE,
    http_status: int | None = None,
) -> None:
    call = _call.get()
    if call is not None:
        call.emit(stage, failure_class, http_status)


def observe_failure(
    stage: ProviderStage, failure_class: FailureClass, http_status: int | None = None
) -> None:
    call = _call.get()
    if call is not None:
        call.fail(stage, failure_class, http_status)


def exception_class(stage: ProviderStage, error: Exception) -> FailureClass:
    # Type/control-flow classification only. The exception is never retained or sent to a sink.
    if isinstance(error, TimeoutError):
        return FailureClass.TIMEOUT
    if stage in {ProviderStage.CURRENT_STATE_FAILED, ProviderStage.CREDENTIAL_RESOLUTION_FAILED}:
        # QueryCanceled is a storage failure; its type alone does not establish
        # whether a deadline, an operator cancellation or another DB cause applied.
        if isinstance(error, psycopg.DatabaseError):
            return FailureClass.STORAGE_ERROR
        if isinstance(
            error, (AccessDeniedError, CredentialError, ExecutionError, ProviderBoundaryError)
        ):
            return FailureClass.BOUNDARY_REJECTED
        return FailureClass.INTERNAL_ERROR
    if isinstance(error, ssl.SSLError):
        return FailureClass.TLS_ERROR
    if isinstance(error, (json.JSONDecodeError, UnicodeError)):
        return FailureClass.DECODE_ERROR
    if isinstance(error, ValidationError) or (
        isinstance(error, ValueError) and stage is ProviderStage.VALIDATION_FAILED
    ):
        return FailureClass.SCHEMA_ERROR
    if isinstance(error, ValueError) and stage is ProviderStage.DECODE_FAILED:
        return FailureClass.DECODE_ERROR
    if isinstance(error, ProviderBoundaryError):
        return FailureClass.BOUNDARY_REJECTED
    return FailureClass.INTERNAL_ERROR
