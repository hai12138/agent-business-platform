"""Bounded A3 HTTP seam. No supplier/config selection, retries, redirects or proxy defaults."""

import http.client
import json
import time
from collections.abc import Callable
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from pydantic import Field, JsonValue, SecretStr, TypeAdapter

from agent_platform_api.agent.router import IntentClassification
from agent_platform_api.analyst.domain import AnalystResponse
from agent_platform_api.business.domain import Definition, ResourceReference
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.persistence.connection import require_standalone_dispatch
from agent_platform_api.provider_boundary import (
    ProviderBoundaryError,
    ProviderOperatorConfiguration,
    RealProviderEvidence,
    require_provider_configuration,
)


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
    The operator's upstream protocol must enforce the sent per-call hard budget.
    """

    def __init__(
        self,
        configuration: ProviderOperatorConfiguration | None,
        resolve_credential: Callable[[ResourceReference], SecretStr],
    ) -> None:
        self._configuration = configuration
        self._resolve_credential = resolve_credential

    def generate(
        self,
        *,
        evidence: RealProviderEvidence,
        context_kind: str,
        context: JsonValue,
        cancelled: Callable[[], bool] = lambda: False,
    ) -> JsonValue:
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
        connection: http.client.HTTPSConnection | None = None
        attempted = False
        try:
            try:
                secret = self._resolve_credential(evidence.credential_reference).get_secret_value()
            except Exception:
                raise ProviderBoundaryError("provider_credential_unavailable") from None
            if (
                not secret
                or len(secret) > 8192
                or any(not 33 <= ord(char) <= 126 for char in secret)
            ):
                raise ProviderBoundaryError("provider_credential_unavailable")
            target = urlsplit(configuration.endpoint)
            if target.hostname is None:
                raise ProviderBoundaryError("provider_configuration_unavailable")
            request_id = uuid4()
            evidence_hash = snapshot_hash(evidence.model_dump(mode="json"))
            input_hash = snapshot_hash({"context_kind": context_kind, "context": context})
            request = json.dumps(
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
            connection = http.client.HTTPSConnection(
                target.hostname, target.port or 443, timeout=configuration.timeout_seconds
            )
            deadline = time.monotonic() + configuration.timeout_seconds
            if cancelled():
                raise ProviderBoundaryError("provider_cancelled")
            attempted = True
            connection.request(
                "POST",
                target.path or "/",
                body=request,
                headers={
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                    "Authorization": "Bearer " + secret,
                },
            )
            response = connection.getresponse()
            if response.status != 200 or response.getheader("Content-Type", "").split(";")[0] != (
                "application/json"
            ):
                raise ProviderBoundaryError("provider_response_unproven", outcome_unknown=True)
            parts: list[bytes] = []
            size = 0
            # Bound the entire response envelope, and enforce a total read deadline.
            while True:
                remaining = deadline - time.monotonic()
                if cancelled():
                    raise ProviderBoundaryError("provider_cancelled", outcome_unknown=True)
                if remaining <= 0:
                    raise TimeoutError
                if connection.sock is not None:
                    connection.sock.settimeout(remaining)
                chunk = response.read1(min(65536, configuration.max_output_bytes + 1 - size))
                if cancelled():
                    raise ProviderBoundaryError("provider_cancelled", outcome_unknown=True)
                if time.monotonic() >= deadline:
                    raise TimeoutError
                if not chunk:
                    break
                parts.append(chunk)
                size += len(chunk)
                if size > configuration.max_output_bytes:
                    raise ProviderBoundaryError(
                        "provider_output_limit_exceeded", outcome_unknown=True
                    )
            parsed = _ProviderResponse.model_validate(
                json.loads(
                    b"".join(parts).decode("utf-8"),
                    object_pairs_hook=_unique_object,
                    parse_constant=_invalid_constant,
                )
            )
            if (
                parsed.request_id != request_id
                or parsed.evidence_hash != evidence_hash
                or parsed.input_hash != input_hash
                or parsed.currency != configuration.currency
                or parsed.cost_minor_units > configuration.max_cost_minor_units
            ):
                raise ProviderBoundaryError("provider_response_unproven", outcome_unknown=True)
            if evidence.task == "intent_classification":
                IntentClassification.model_validate(parsed.output)
            else:
                TypeAdapter(AnalystResponse).validate_python(parsed.output)
            return parsed.output
        except ProviderBoundaryError:
            raise
        except Exception:
            # No exception chaining: URLs, credentials, payloads and server text stay private.
            raise ProviderBoundaryError(
                "provider_response_unproven" if attempted else "provider_configuration_unavailable",
                outcome_unknown=attempted,
            ) from None
        finally:
            if connection is not None:
                try:
                    connection.close()
                except Exception:
                    # A cleanup diagnostic must not leak secrets or replace the verified outcome.
                    pass
