"""Bounded A3 HTTP seam. No supplier/config selection, retries, redirects or proxy defaults."""

import http.client
import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from pydantic import Field, JsonValue, SecretStr, TypeAdapter, ValidationError

from agent_platform_api import openai_compatible_protocol
from agent_platform_api.agent.failure_diagnosis_domain import FailureDiagnosisOutput
from agent_platform_api.agent.instruction_repair_domain import InstructionRepairOutput
from agent_platform_api.agent.router import IntentClassification
from agent_platform_api.agent.routing_case_domain import RoutingCaseOutput
from agent_platform_api.analyst.domain import AnalystResponse, parse_provider_analyst_output
from agent_platform_api.analytics.model_output import AnalyticsModelOutput
from agent_platform_api.business.domain import Definition, ResourceReference
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.dataqa.model_output import DataQaModelOutput
from agent_platform_api.datasets.model_output import DatasetAnalysisOutput
from agent_platform_api.deepseek_protocol import parse_response_with_usage, prepare_request
from agent_platform_api.persistence.connection import require_standalone_dispatch
from agent_platform_api.provider_boundary import (
    ANALYST_EXECUTION_PROFILE,
    ANALYTICS_MODEL_EXECUTION_PROFILE,
    DATAQA_MODEL_EXECUTION_PROFILE,
    DATASET_ANALYSIS_EXECUTION_PROFILE,
    FAILURE_DIAGNOSIS_EXECUTION_PROFILE,
    INSTRUCTION_REPAIR_EXECUTION_PROFILE,
    ROUTING_CASE_EXECUTION_PROFILE,
    ProviderBoundaryError,
    ProviderOperatorConfiguration,
    RealProviderEvidence,
    chat_options,
    openai_operation_endpoint,
    require_provider_configuration,
)
from agent_platform_api.provider_execution.deadline import NetworkDeadline
from agent_platform_api.provider_execution.domain import PRE_SEND_FAILURE_CODES, ExecutionError
from agent_platform_api.provider_execution.observer import (
    FailureClass,
    ProviderStage,
    exception_class,
    observe,
    observe_failure,
)


@dataclass(frozen=True, repr=False)
class ProviderUsageResult:
    output: JsonValue
    cost_minor_units: int
    input_tokens: int
    output_tokens: int
    # A connection probe is plain completed text, not an Analyst business response.
    # Existing transports keep their original typed Analyst result by default.
    content_kind: Literal[
        "analyst",
        "connection_probe",
        "agent_intent",
        "routing_case_generation",
        "instruction_repair",
        "analytics_model",
        "dataset_analysis",
        "dataqa_model",
        "failure_diagnosis",
        "agent_session_step",
        "analyst_route",
    ] = "analyst"
    # An Embedding connection probe: the vector length the provider actually returned.
    measured_dimensions: int | None = None


class _ProviderResponse(Definition):
    request_id: UUID
    evidence_hash: str = Field(pattern="^[a-f0-9]{64}$")
    input_hash: str = Field(pattern="^[a-f0-9]{64}$")
    cost_minor_units: int = Field(ge=0, strict=True)
    currency: str = Field(pattern="^[A-Z]{3}$")
    output: JsonValue


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("duplicate_provider_json_field")
        value[key] = item
    return value


def _invalid_constant(_constant: str) -> None:
    raise ValueError("non_finite_provider_json_value")


class ProviderHttpClient:
    """Trusted single-call transport; callers must durably claim before calling.

    `s5-structured-json/1` is a contract-test seam, not a claim that an unselected
    supplier implements this protocol. Only explicit operator composition may use
    it. Credentials are resolved after admission and never serialized/logged.
    DeepSeek uses an explicit unexpired operator price ceiling and a conservative
    full-context preflight, not an unsupported upstream budget field. Neither
    protocol supplies durable aggregate-budget accounting or deployment wiring.
    """

    def __init__(
        self,
        configuration: ProviderOperatorConfiguration | None,
        resolve_credential: Callable[[ResourceReference], SecretStr],
        *,
        connection_factory: Callable[[str, int, int], http.client.HTTPConnection] | None = None,
    ) -> None:
        self._configuration = configuration
        self._resolve_credential = resolve_credential
        self._connection_factory = connection_factory

    def generate(
        self,
        *,
        evidence: RealProviderEvidence,
        context_kind: str,
        context: JsonValue,
        cancelled: Callable[[], bool] = lambda: False,
    ) -> JsonValue:
        return self.generate_with_usage(
            evidence=evidence, context_kind=context_kind, context=context, cancelled=cancelled
        ).output

    def generate_with_usage(
        self,
        *,
        evidence: RealProviderEvidence,
        context_kind: str,
        context: JsonValue,
        cancelled: Callable[[], bool] = lambda: False,
        network_deadline: NetworkDeadline | None = None,
    ) -> ProviderUsageResult:
        require_standalone_dispatch()
        # JSON validation rejects arbitrary provider-private Python objects.
        try:
            context = TypeAdapter(JsonValue).validate_python(context)
            encoded = json.dumps(context, ensure_ascii=False, allow_nan=False).encode("utf-8")
        except Exception:
            raise ProviderBoundaryError("provider_input_invalid") from None
        configuration = require_provider_configuration(
            self._configuration,
            evidence=evidence,
            context_kind=context_kind,
            input_bytes=len(encoded),
        )
        evidence = configuration.evidence
        if cancelled():
            raise ProviderBoundaryError("provider_cancelled")
        wire_request: bytes | None = None
        if configuration.protocol == "deepseek-chat/1":
            wire_request = prepare_request(configuration, context)
        elif configuration.protocol == "openai-compatible/1":
            options = configuration.openai_compatible
            if options is None or options.model_type != "Chat":
                raise ProviderBoundaryError("provider_protocol_unqualified")
            wire_request = openai_compatible_protocol.prepare_request(configuration, context)
        analyst_answer = (
            configuration.protocol == "openai-compatible/1"
            and configuration.execution_profile == ANALYST_EXECUTION_PROFILE
        )
        streaming = (
            configuration.protocol == "openai-compatible/1"
            and openai_compatible_protocol.reasoning_requested(configuration)
        )
        wire_limit = (
            openai_compatible_protocol.STREAM_WIRE_LIMIT
            if streaming
            else configuration.max_output_bytes
        )
        connection: http.client.HTTPConnection | None = None
        attempted = False
        failure_stage = ProviderStage.DISPATCH_FAILED

        def price_deadline() -> float:
            # Sample monotonic first so mapping a wall-clock price cutoff cannot
            # extend its validity by the time spent obtaining the wall-clock sample.
            started = time.monotonic()
            options = chat_options(configuration)
            if configuration.protocol not in ("deepseek-chat/1", "openai-compatible/1"):
                return float("inf")
            if options is None:
                raise ProviderBoundaryError("provider_price_unavailable")
            remaining = (options.price_valid_until - datetime.now(UTC)).total_seconds()
            if remaining <= 0:
                raise ProviderBoundaryError("provider_price_unavailable")
            return started + remaining

        def credential() -> str:
            try:
                value = self._resolve_credential(evidence.credential_reference).get_secret_value()
            except Exception:
                raise ProviderBoundaryError("provider_credential_unavailable") from None
            if not value or len(value) > 8192 or any(not 33 <= ord(char) <= 126 for char in value):
                raise ProviderBoundaryError("provider_credential_unavailable")
            return value

        try:
            # Preserve the archived offline wire seam. Admitted production dispatch
            # always supplies its shared network deadline and pinned connection.
            legacy_secret = credential() if network_deadline is None else None
            target = urlsplit(configuration.endpoint)
            if target.hostname is None:
                raise ProviderBoundaryError("provider_configuration_unavailable")
            request_id = uuid4()
            evidence_hash = snapshot_hash(evidence.model_dump(mode="json"))
            input_hash = snapshot_hash({"context_kind": context_kind, "context": context})
            request = (
                wire_request
                if wire_request is not None
                else json.dumps(
                    {
                        "protocol": configuration.protocol,
                        "request_id": str(request_id),
                        "evidence": evidence.model_dump(mode="json"),
                        "evidence_hash": evidence_hash,
                        "input_hash": input_hash,
                        "context_kind": context_kind,
                        "context": context,
                        "budget_reference": configuration.budget_reference.model_dump(mode="json"),
                        "max_cost_minor_units": configuration.max_cost_minor_units,
                        "currency": configuration.currency,
                        "max_output_bytes": configuration.max_output_bytes,
                    },
                    ensure_ascii=False,
                    allow_nan=False,
                ).encode("utf-8")
            )
            port = target.port or (443 if target.scheme == "https" else 80)
            connection = (
                self._connection_factory(target.hostname, port, configuration.timeout_seconds)
                if self._connection_factory is not None
                else (
                    http.client.HTTPSConnection(
                        target.hostname, port, timeout=configuration.timeout_seconds
                    )
                    if target.scheme == "https"
                    else http.client.HTTPConnection(
                        target.hostname, port, timeout=configuration.timeout_seconds
                    )
                )
            )
            deadline = (
                network_deadline.expires
                if network_deadline is not None
                else time.monotonic() + configuration.timeout_seconds
            )
            deadline = min(deadline, price_deadline())
            if network_deadline is not None:
                network_deadline.limit(deadline)
            # Finish TLS without a credential; a revoke during handshake must deny send.
            failure_stage = ProviderStage.TLS_FAILED
            if connection.sock is None:
                connection.connect()
            observe(ProviderStage.TLS_CONNECTED)
            failure_stage = ProviderStage.DISPATCH_FAILED
            # A price can expire while DNS/TLS or the authority transaction blocks.
            # Check after TLS before key resolution, then again immediately pre-send.
            deadline = min(deadline, price_deadline())
            if cancelled():
                raise ProviderBoundaryError("provider_cancelled")
            deadline = min(deadline, price_deadline())
            secret = credential() if legacy_secret is None else legacy_secret
            if cancelled():
                raise ProviderBoundaryError("provider_cancelled")
            deadline = min(deadline, price_deadline())
            if network_deadline is not None:
                network_deadline.limit(deadline)
            if time.monotonic() >= deadline:
                raise TimeoutError
            attempted = True
            failure_stage = ProviderStage.REQUEST_FAILED
            # Entry alone proves neither a socket write nor supplier acceptance.
            observe(ProviderStage.REQUEST_ENTERED)
            connection.request(
                "POST",
                (
                    urlsplit(openai_operation_endpoint(configuration.endpoint, "Chat")).path or "/"
                    if configuration.protocol == "openai-compatible/1"
                    else target.path or "/"
                ),
                body=request,
                headers={
                    "Content-Type": "application/json",
                    "Accept": "text/event-stream" if streaming else "application/json",
                    "Authorization": "Bearer " + secret,
                },
            )
            failure_stage = ProviderStage.HTTP_STATUS_FAILED
            response = connection.getresponse()
            observe(ProviderStage.HTTP_STATUS_RECEIVED, http_status=response.status)
            if response.status in (401, 403):
                observe_failure(
                    ProviderStage.HTTP_REJECTED, FailureClass.HTTP_REJECTED, response.status
                )
                raise ProviderBoundaryError("provider_invalid_key", outcome_unknown=True)
            if response.status != 200 or response.getheader("Content-Type", "").split(";")[0] != (
                "text/event-stream" if streaming else "application/json"
            ):
                observe_failure(
                    ProviderStage.HTTP_REJECTED, FailureClass.HTTP_REJECTED, response.status
                )
                raise ProviderBoundaryError("provider_response_unproven", outcome_unknown=True)
            parts: list[bytes] = []
            size = 0
            failure_stage = ProviderStage.RESPONSE_READ_FAILED
            # Bound the entire response envelope, and enforce a total read deadline.
            while True:
                remaining = deadline - time.monotonic()
                if cancelled():
                    raise ProviderBoundaryError("provider_cancelled", outcome_unknown=True)
                if remaining <= 0:
                    raise TimeoutError
                if connection.sock is not None:
                    connection.sock.settimeout(remaining)
                chunk = response.read1(min(65536, wire_limit + 1 - size))
                if cancelled():
                    raise ProviderBoundaryError("provider_cancelled", outcome_unknown=True)
                if time.monotonic() >= deadline:
                    raise TimeoutError
                if not chunk:
                    break
                parts.append(chunk)
                size += len(chunk)
                if size > wire_limit:
                    observe_failure(ProviderStage.RESPONSE_READ_FAILED, FailureClass.OUTPUT_LIMIT)
                    raise ProviderBoundaryError(
                        "provider_output_limit_exceeded", outcome_unknown=True
                    )
            failure_stage = ProviderStage.DECODE_FAILED
            if streaming:
                observe(ProviderStage.RESPONSE_DECODED)
                failure_stage = ProviderStage.VALIDATION_FAILED
                output, cost, input_tokens, output_tokens = (
                    openai_compatible_protocol.parse_stream_with_usage(
                        configuration, b"".join(parts), text_answer=analyst_answer
                    )
                )
                raw = None
            else:
                raw = json.loads(
                    b"".join(parts).decode("utf-8"),
                    object_pairs_hook=_unique_object,
                    parse_constant=_invalid_constant,
                )
                observe(ProviderStage.RESPONSE_DECODED)
                failure_stage = ProviderStage.VALIDATION_FAILED
            if streaming:
                pass
            elif configuration.protocol == "deepseek-chat/1":
                output, cost, input_tokens, output_tokens = parse_response_with_usage(
                    configuration, raw
                )
            elif configuration.protocol == "openai-compatible/1":
                output, cost, input_tokens, output_tokens = (
                    openai_compatible_protocol.parse_response_with_usage(
                        configuration, raw, text_answer=analyst_answer
                    )
                )
            else:
                parsed = _ProviderResponse.model_validate(raw)
                if (
                    parsed.request_id != request_id
                    or parsed.evidence_hash != evidence_hash
                    or parsed.input_hash != input_hash
                    or parsed.currency != configuration.currency
                    or parsed.cost_minor_units > configuration.max_cost_minor_units
                ):
                    raise ProviderBoundaryError("provider_response_unproven", outcome_unknown=True)
                output = parsed.output
                cost, input_tokens, output_tokens = parsed.cost_minor_units, 0, 0
            routing_cases = configuration.execution_profile == ROUTING_CASE_EXECUTION_PROFILE
            instruction_repair = (
                configuration.execution_profile == INSTRUCTION_REPAIR_EXECUTION_PROFILE
            )
            failure_diagnosis = (
                configuration.execution_profile == FAILURE_DIAGNOSIS_EXECUTION_PROFILE
            )
            analytics_model = configuration.execution_profile == ANALYTICS_MODEL_EXECUTION_PROFILE
            dataset_analysis = configuration.execution_profile == DATASET_ANALYSIS_EXECUTION_PROFILE
            dataqa_model = configuration.execution_profile == DATAQA_MODEL_EXECUTION_PROFILE
            try:
                if evidence.task == "intent_classification":
                    IntentClassification.model_validate(output)
                elif routing_cases:
                    RoutingCaseOutput.model_validate(output)
                elif instruction_repair:
                    InstructionRepairOutput.model_validate(output)
                elif analytics_model:
                    AnalyticsModelOutput.model_validate(output)
                elif dataset_analysis:
                    DatasetAnalysisOutput.model_validate(output)
                elif dataqa_model:
                    DataQaModelOutput.model_validate(output)
                elif failure_diagnosis:
                    FailureDiagnosisOutput.model_validate(output)
                elif analyst_answer:
                    # Same verdict the isolated child gives: a malformed answer is a structural
                    # rejection of a completed (metered) call, never model text.
                    assert isinstance(output, str)
                    output = parse_provider_analyst_output(output).model_dump(mode="json")
                else:
                    TypeAdapter(AnalystResponse).validate_python(output)
            except ValidationError:
                raise ProviderBoundaryError(
                    "provider_output_schema_invalid", outcome_unknown=True
                ) from None
            observe(ProviderStage.RESPONSE_VALIDATED)
            return ProviderUsageResult(
                output,
                cost,
                input_tokens,
                output_tokens,
                "agent_intent"
                if evidence.task == "intent_classification"
                else "routing_case_generation"
                if routing_cases
                else "instruction_repair"
                if instruction_repair
                else "analytics_model"
                if analytics_model
                else "dataset_analysis"
                if dataset_analysis
                else "dataqa_model"
                if dataqa_model
                else "failure_diagnosis"
                if failure_diagnosis
                else "analyst",
            )
        except ProviderBoundaryError as error:
            observe_failure(failure_stage, exception_class(failure_stage, error))
            raise
        except TimeoutError as error:
            observe_failure(failure_stage, exception_class(failure_stage, error))
            raise ProviderBoundaryError("provider_timeout", outcome_unknown=attempted) from None
        except Exception as error:
            observe_failure(failure_stage, exception_class(failure_stage, error))
            # No exception chaining: URLs, credentials, payloads and server text stay private.
            unsent_code = (
                str(error)
                if not attempted
                and isinstance(error, ExecutionError)
                and str(error) in PRE_SEND_FAILURE_CODES
                else "provider_configuration_unavailable"
            )
            raise ProviderBoundaryError(
                "provider_response_unproven" if attempted else unsent_code,
                outcome_unknown=attempted,
            ) from None
        finally:
            if connection is not None:
                try:
                    connection.close()
                except Exception:
                    # A cleanup diagnostic must not leak secrets or replace the verified outcome.
                    pass
