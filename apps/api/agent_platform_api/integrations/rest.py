import http.client
import ipaddress
import json
import socket
import ssl
from typing import Literal, Self
from urllib.parse import urlencode, urlsplit
from uuid import UUID

from pydantic import Field, ValidationError, model_validator

from agent_platform_api.capability.contracts import CapabilityContract
from agent_platform_api.capability.errors import CapabilityError
from agent_platform_api.capability.models import ContractModel
from agent_platform_api.capability.provider import ProviderRequest, ProviderResult
from agent_platform_api.capability.schema import validate_payload
from agent_platform_api.persistence.connection import require_standalone_dispatch

from .credentials import CredentialPort, CredentialUnavailable


class RestBinding(ContractModel):
    """Reviewed adapter configuration, not a Business or Enterprise Capability payload."""

    id: UUID
    revision: int = Field(ge=1)
    source_id: UUID
    environment: Literal["TEST", "PROD"]
    origin: str = Field(max_length=500)
    path: str = Field(max_length=1000)
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE"] = "GET"
    approved_addresses: tuple[str, ...] = Field(min_length=1, max_length=20)
    enabled: bool = True
    authentication: Literal["none", "bearer"] = "none"
    credential_ref: UUID | None = None

    @model_validator(mode="after")
    def bounded_endpoint(self) -> Self:
        if (self.authentication == "bearer") != (self.credential_ref is not None):
            raise ValueError("authentication requires a controlled credential reference")
        parsed = urlsplit(self.origin)
        if (
            parsed.scheme not in ("http", "https")
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
            or parsed.path not in ("", "/")
        ):
            raise ValueError("origin must not contain credentials, path or parameters")
        if (
            not self.path.startswith("/")
            or self.path.startswith("//")
            or any(char in self.path for char in ("?", "#", "\r", "\n", "\x00", "\\"))
        ):
            raise ValueError("fixed relative path required")
        for address in self.approved_addresses:
            ip = ipaddress.ip_address(address)
            if ip.is_unspecified or ip.is_multicast or ip.is_link_local:
                raise ValueError("unsafe destination")
            if parsed.scheme == "http" and not (ip.is_loopback and self.environment == "TEST"):
                raise ValueError("TLS required outside the explicit TEST loopback fixture")
        return self


class RestProvider:
    def __init__(self, binding: RestBinding, credentials: CredentialPort | None = None) -> None:
        self.binding = RestBinding.model_validate(binding.model_dump(mode="json"))
        self.credentials = credentials

    def execute(self, contract: CapabilityContract, request: ProviderRequest) -> ProviderResult:
        require_standalone_dispatch()
        binding = self.binding
        if (
            not binding.enabled
            or contract.environment != "TEST"
            or (
                contract.provider.source_id,
                contract.provider.binding_id,
                contract.provider.revision,
                contract.environment,
            )
            != (binding.source_id, binding.id, binding.revision, binding.environment)
        ):
            return ProviderResult(outcome="failure", code="binding_mismatch")
        if contract.kind == "Event" or (contract.kind == "Query") != (binding.method == "GET"):
            return ProviderResult(outcome="failure", code="unsupported_operation")
        is_action = contract.kind == "Action"
        try:
            contract = CapabilityContract.model_validate(contract.model_dump(mode="json"))
            request = ProviderRequest.model_validate(request.model_dump(mode="json"))
            validate_payload(contract.input_schema, request.input)
            if not is_action and any(
                isinstance(value, dict | list) for value in request.input.values()
            ):
                raise CapabilityError("unsupported_query_mapping")
        except (CapabilityError, ValidationError):
            return ProviderResult(outcome="failure", code="invalid_input")
        headers = {"Accept": "application/json", "X-Trace-ID": str(request.trace_id)}
        if binding.credential_ref is not None:
            try:
                if self.credentials is None:
                    raise CredentialUnavailable()
                secret = self.credentials.resolve(binding.credential_ref, binding.environment)
                if not secret.bearer_token or any(
                    char in secret.bearer_token for char in "\r\n\x00"
                ):
                    raise CredentialUnavailable()
                headers["Authorization"] = "Bearer " + secret.bearer_token
            except CredentialUnavailable:
                return ProviderResult(outcome="failure", code="credential_unavailable")
        if is_action:
            headers["Idempotency-Key"] = request.idempotency_key
            headers["Content-Type"] = "application/json"
        parsed = urlsplit(binding.origin)
        host = parsed.hostname
        assert host is not None
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        connection = http.client.HTTPConnection(host, port, timeout=contract.timeout_seconds)
        try:
            # Resolve once, intersect the reviewed allowlist, then connect to that literal address.
            # Redirects are never followed; the Host/TLS name remains the reviewed origin.
            addresses = {
                address
                for address in (
                    record[4][0]
                    for record in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
                )
                if isinstance(address, str)
            }
            allowed = addresses.intersection(binding.approved_addresses)
            if not allowed:
                return ProviderResult(outcome="failure", code="destination_not_approved")
            connection.sock = socket.create_connection(
                (sorted(allowed)[0], port), contract.timeout_seconds
            )
            if parsed.scheme == "https":
                connection.sock = ssl.create_default_context().wrap_socket(
                    connection.sock, server_hostname=host
                )
            query = "" if is_action else urlencode(request.input)
            path = binding.path + ("?" + query if query else "")
            connection.request(
                binding.method,
                path,
                body=json.dumps(request.input, allow_nan=False).encode() if is_action else None,
                headers=headers,
            )
            response = connection.getresponse()
            if response.status not in (200, 201, 202):
                return ProviderResult(
                    outcome="result_unknown"
                    if is_action
                    else "retryable_failure"
                    if response.status in (429, 502, 503, 504)
                    else "failure",
                    code="http_rejected",
                )
            if (
                response.getheader("Content-Type", "").split(";", 1)[0].strip()
                != "application/json"
            ):
                return ProviderResult(
                    outcome="result_unknown" if is_action else "failure", code="invalid_response"
                )
            body = response.read(1048577)
            if len(body) > 1048576:
                return ProviderResult(
                    outcome="result_unknown" if is_action else "failure", code="response_too_large"
                )
            output = json.loads(body)
            validate_payload(contract.output_schema, output)
            if not isinstance(output, dict):
                return ProviderResult(
                    outcome="result_unknown" if is_action else "failure", code="invalid_response"
                )
            return ProviderResult(
                outcome="pending" if response.status == 202 else "response",
                code="received",
                output=output,
            )
        except (OSError, http.client.HTTPException):
            return ProviderResult(
                outcome="result_unknown" if is_action else "retryable_failure",
                code="provider_unavailable",
            )
        except (ValueError, CapabilityError, RecursionError):
            return ProviderResult(
                outcome="result_unknown" if is_action else "failure", code="invalid_response"
            )
        finally:
            connection.close()
