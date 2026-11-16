"""Private, opt-in observations. No logger, sink configuration, I/O or accounting authority."""

import json
import ssl
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, fields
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
    DSH_RECEIPT_RECEIVED = "dsh_receipt_received"
    DSH_BOUNDARY_REJECTED = "dsh_boundary_rejected"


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


# Local bridge vocabulary only. Never accept arbitrary upstream codes or exception text.
_DSH_VALUES = {
    "error_stage": frozenset(
        {
            "configuration",
            "dispatch",
            "authorization",
            "credential",
            "http",
            "stream",
            "content",
            "usage",
            "receipt",
        }
    ),
    "error_code": frozenset(
        {
            "invalid_config",
            "idempotency_conflict",
            "duplicate_in_flight",
            "state_changed",
            "credential_missing",
            "credential_invalid",
            "cancelled",
            "timeout",
            "internal_error",
            "auth_rejected",
            "quota_exceeded",
            "rate_limited",
            "invalid_request",
            "provider_server_error",
            "incomplete_response",
            "transport_error",
            "invalid_content",
            "usage_invalid",
            "usage_unavailable",
        }
    ),
    "transport_state": frozenset({"not_sent", "rejected", "complete", "unknown"}),
    "content_state": frozenset({"not_checked", "probe_ok", "analyst_valid", "invalid"}),
    "usage_state": frozenset({"reported", "unavailable", "invalid"}),
    "finish_reason": frozenset({"stop", "tool_calls", "max_tokens", "cancelled", "error"}),
    "cleanup_status": frozenset(
        {
            "not_started",
            "natural_exit",
            "terminated",
            "signal_denied",
            "cleanup_unproven",
        }
    ),
}
_DSH_BOUNDARY_CODES = frozenset(
    {
        "provider_configuration_invalid",
        "provider_price_unavailable",
        "provider_budget_insufficient",
        "provider_invalid_key",
        "provider_rejected",
        "provider_timeout",
        "provider_response_unproven",
        "provider_response_too_large",
        "provider_usage_unproven",
        "provider_cancelled",
        "provider_credential_unavailable",
        "provider_duplicate_dispatch",
        "provider_offline_credential_rejected",
        "provider_offline_pin_invalid",
        "provider_offline_cleanup_unproven",
    }
)


@dataclass(frozen=True, slots=True)
class DshReceiptDiagnostic:
    """Finite receipt facts, not a retained provider receipt or a public result DTO."""

    error_stage: str | None = None
    error_code: str | None = None
    error_http_status: int | None = None
    transport_state: str | None = None
    content_state: str | None = None
    usage_state: str | None = None
    finish_reason: str | None = None
    dispatch_count: int | None = None
    cleanup_status: str | None = None

    def __post_init__(self) -> None:
        for name, allowed in _DSH_VALUES.items():
            value = getattr(self, name)
            if value is not None and (type(value) is not str or value not in allowed):
                raise ValueError("invalid_dsh_observation")
        if self.error_http_status is not None and (
            type(self.error_http_status) is not int or not 100 <= self.error_http_status <= 599
        ):
            raise ValueError("invalid_dsh_observation")
        if self.dispatch_count is not None and (
            type(self.dispatch_count) is not int or self.dispatch_count not in (0, 1)
        ):
            raise ValueError("invalid_dsh_observation")

    def projection(self) -> dict[str, str | int]:
        return {
            "dsh_" + field.name: value
            for field in fields(self)
            if (value := getattr(self, field.name)) is not None
        }


@dataclass(frozen=True, slots=True)
class ProviderStageEvent:
    claim_id: UUID
    admission_id: UUID
    trace_id: UUID
    stage: ProviderStage
    failure_class: FailureClass
    elapsed_ms: int
    http_status: int | None = None
    dsh: DshReceiptDiagnostic | None = None
    boundary_code: str | None = None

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
            or self.dsh is not None
            and type(self.dsh) is not DshReceiptDiagnostic
            or self.boundary_code is not None
            and (
                type(self.boundary_code) is not str or self.boundary_code not in _DSH_BOUNDARY_CODES
            )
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
        if self.dsh is not None:
            value.update(self.dsh.projection())
        if self.boundary_code is not None:
            value["boundary_code"] = self.boundary_code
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
        *,
        dsh: DshReceiptDiagnostic | None = None,
        boundary_code: str | None = None,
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
                dsh,
                boundary_code,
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


def observe_dsh_receipt(receipt: object, cleanup: object) -> None:
    """Opt-in projection; unknown fields/values are omitted, never stringified."""
    call = _call.get()
    if call is None or type(receipt) is not dict:
        return
    try:
        error = receipt.get("error")
        error = error if type(error) is dict else {}
        raw = {
            "error_stage": error.get("stage"),
            "error_code": error.get("code"),
            "transport_state": receipt.get("transport_state"),
            "content_state": receipt.get("content_state"),
            "usage_state": receipt.get("usage_state"),
            "finish_reason": receipt.get("finish_reason"),
            "cleanup_status": cleanup,
        }
        allowed = {
            key: value if type(value) is str and value in _DSH_VALUES[key] else None
            for key, value in raw.items()
        }
        status, count = error.get("http_status"), receipt.get("dispatch_count")
        diagnostic = DshReceiptDiagnostic(
            **allowed,
            error_http_status=status if type(status) is int and 100 <= status <= 599 else None,
            dispatch_count=count if type(count) is int and count in (0, 1) else None,
        )
        call.emit(ProviderStage.DSH_RECEIPT_RECEIVED, dsh=diagnostic)
    except Exception:
        pass


def observe_dsh_boundary(code: object, cleanup: object) -> None:
    call = _call.get()
    if call is None:
        return
    try:
        diagnostic = DshReceiptDiagnostic(
            cleanup_status=cleanup
            if type(cleanup) is str and cleanup in _DSH_VALUES["cleanup_status"]
            else None
        )
        # A diagnostic supplements the original classified failure; it must not suppress it.
        call.emit(
            ProviderStage.DSH_BOUNDARY_REJECTED,
            dsh=diagnostic,
            boundary_code=code if type(code) is str and code in _DSH_BOUNDARY_CODES else None,
        )
    except Exception:
        pass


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
        if str(error) == "provider_output_not_json":
            return FailureClass.DECODE_ERROR
        if str(error) in ("provider_output_truncated", "provider_output_schema_invalid"):
            return FailureClass.SCHEMA_ERROR
        return FailureClass.BOUNDARY_REJECTED
    return FailureClass.INTERNAL_ERROR
