"""Offline characterization of diagnostic gaps; no production logger is introduced."""

import http.client
import json
import ssl
import traceback
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Literal, cast
from uuid import UUID, uuid4

import pytest
from pydantic import JsonValue, SecretStr
from test_deepseek_protocol import configured, response
from test_deepseek_protocol import deepseek as deepseek
from test_model_credentials import MATERIAL, Fixture
from test_provider_http import OfflineConnection, OfflineWire
from test_provider_http import wire as wire

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.model_credentials.service import ModelCredentialService
from agent_platform_api.provider_boundary import ProviderBoundaryError
from agent_platform_api.provider_execution.domain import (
    ProviderAdmission,
    ProviderClaim,
    ProviderCompletion,
)
from agent_platform_api.provider_execution.repository import ProviderExecutionRepository
from agent_platform_api.provider_execution.service import ProviderExecutionService
from agent_platform_api.provider_http import ProviderHttpClient, ProviderUsageResult

SECRET = "SYNTHETIC_DIAGNOSTIC_SECRET_MARKER"


def private_output(caplog: pytest.LogCaptureFixture, capsys: pytest.CaptureFixture[str]) -> None:
    captured = capsys.readouterr()
    for marker in (SECRET, MATERIAL):
        assert marker not in captured.out + captured.err + caplog.text
    assert all(record.exc_info is None and record.stack_info is None for record in caplog.records)


@pytest.mark.parametrize(
    ("fault", "code", "unknown", "requests"),
    [
        ("connect_timeout", "provider_timeout", False, 0),
        ("tls", "provider_configuration_unavailable", False, 0),
        ("request_timeout", "provider_timeout", True, 1),
        ("http_401", "provider_invalid_key", True, 1),
        ("http_403", "provider_invalid_key", True, 1),
        ("http_429", "provider_response_unproven", True, 1),
        ("http_500", "provider_response_unproven", True, 1),
        ("http_503", "provider_response_unproven", True, 1),
        ("json", "provider_response_unproven", True, 1),
        ("utf8", "provider_response_unproven", True, 1),
        ("empty", "provider_response_unproven", True, 1),
        ("reasoning_only", "provider_response_unproven", True, 1),
        ("truncated", "provider_response_unproven", True, 1),
        ("output_bytes", "provider_output_limit_exceeded", True, 1),
    ],
)
def test_fault_matrix_preserves_fixed_errors_without_secret_logging_or_retry(
    deepseek: OfflineWire,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
    fault: str,
    code: str,
    unknown: bool,
    requests: int,
) -> None:
    caplog.set_level("DEBUG")
    config = configured()
    connection = OfflineConnection(deepseek)
    if fault in {"connect_timeout", "tls"}:
        monkeypatch.setattr(connection, "sock", None)

        def connect() -> None:
            if fault == "tls":
                raise ssl.SSLCertVerificationError(SECRET)
            raise TimeoutError(SECRET)

        monkeypatch.setattr(connection, "connect", connect, raising=False)
    elif fault == "request_timeout":
        original = connection.request

        def request(method: str, path: str, *, body: bytes, headers: dict[str, str]) -> None:
            original(method, path, body=body, headers=headers)
            raise TimeoutError(SECRET)

        monkeypatch.setattr(connection, "request", request)
    elif fault.startswith("http_"):
        deepseek.status = int(fault.removeprefix("http_"))
        deepseek.raw = SECRET.encode()
    elif fault == "json":
        deepseek.raw = (SECRET + "{").encode()
    elif fault == "utf8":
        deepseek.raw = SECRET.encode() + b"\xff"
    elif fault == "output_bytes":
        deepseek.raw = SECRET.encode() + b"x" * config.max_output_bytes
    else:
        raw = response()
        raw["id"] = SECRET
        message = raw["choices"][0]["message"]
        if fault == "empty":
            message["content"] = ""
        elif fault == "reasoning_only":
            message["content"], message["reasoning_content"] = None, SECRET
        else:
            raw["choices"][0]["finish_reason"] = "length"
            message["content"] = SECRET
        deepseek.raw = json.dumps(raw).encode()
    client = ProviderHttpClient(
        config,
        lambda _ref: SecretStr(SECRET),
        connection_factory=lambda _host, _port, _timeout: cast(
            http.client.HTTPSConnection, connection
        ),
    )
    with pytest.raises(ProviderBoundaryError) as caught:
        client.generate(
            evidence=config.evidence,
            context_kind=config.allowed_context,
            context={"input": SECRET},
        )
    assert str(caught.value) == code and caught.value.outcome_unknown is unknown
    assert SECRET not in str(caught.value) + repr(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None or caught.value.__suppress_context__
    assert SECRET not in "".join(traceback.format_exception(caught.value))
    assert len(deepseek.requests) == requests and deepseek.closed == 1
    private_output(caplog, capsys)


class ReceiptFailureLedger(ProviderExecutionRepository):
    """Test-only committed-claim / failed-receipt seam; no DSN or PostgreSQL."""

    def __init__(self, fixture: Fixture) -> None:
        binding = fixture.provision()
        identity, policy = uuid4(), uuid4()
        config = configured().model_dump()
        config["allowed_context"] = "analyst-context/1"
        config["evidence"].update(
            {
                "pool": "platform_ai",
                "task": "business_modeling",
                "egress_classification": "Public",
                "model": {
                    "resource_id": binding.registry_id,
                    "version": str(binding.registry_revision),
                },
                "policy": {"resource_id": policy, "version": "1"},
                "credential_reference": {"resource_id": binding.generation, "version": "1"},
                "approval": {"resource_id": identity, "version": "1"},
            }
        )
        self.record = ProviderAdmission.model_validate(
            {
                "id": identity,
                "owner_id": binding.owner_id,
                "registry_id": binding.registry_id,
                "registry_revision": binding.registry_revision,
                "credential_generation": binding.generation,
                "policy_id": policy,
                "policy_revision": 1,
                "provider_name": "synthetic",
                "model_name": "deepseek-flash",
                "configuration": config,
                "allowed_addresses": ["8.8.8.8"],
                "total_minor_units": 10,
                "attempt_limit": 1,
                "created_at": datetime.now(UTC),
                "expires_at": datetime.now(UTC) + timedelta(hours=1),
                "trace_id": uuid4(),
            }
        )
        self.claims: dict[UUID, ProviderClaim] = {}
        self.receipts: list[ProviderCompletion] = []

    @contextmanager
    def transaction(self) -> Iterator[None]:
        yield

    def admission(self, identity: UUID) -> ProviderAdmission | None:
        return self.record if identity == self.record.id else None

    def revoked(self, identity: UUID) -> bool:
        return False

    def reserve(self, claim: ProviderClaim) -> bool:
        if claim.id in self.claims:
            return False
        self.claims[claim.id] = claim
        return True

    def workload_current(self, claim: ProviderClaim, admission: ProviderAdmission) -> bool:
        return claim.id in self.claims

    def complete(self, completion: ProviderCompletion) -> None:
        self.receipts.append(completion)
        raise RuntimeError(SECRET)

    def completion(self, identity: UUID) -> ProviderCompletion | None:
        return None


class OfflineExecution(ProviderExecutionService):
    """Isolate exception/receipt orchestration; not evidence of authorization or DB atomicity."""

    def __init__(self, credentials: ModelCredentialService, ledger: ReceiptFailureLedger) -> None:
        self.repository, self.credentials = ledger, credentials
        self._observer = None
        self.transport = self
        self.admitted_ids = frozenset({ledger.record.id})
        self.calls = 0
        self.transport_failed = False

    evidence_kind: Literal["synthetic_transport"] = "synthetic_transport"

    def _current(
        self,
        admission: ProviderAdmission,
        subject: Subject,
        trace: UUID,
        source: Literal["connection_test", "analyst_job", "agent_intent"],
        business: UUID | None,
    ) -> tuple[tuple[UUID, int], ...]:
        return ((UUID(int=77), 1),)

    def run(
        self,
        admission: ProviderAdmission,
        context: JsonValue,
        resolve: Callable[[], SecretStr],
        cancelled: Callable[[], bool],
    ) -> ProviderUsageResult:
        self.calls += 1
        if self.transport_failed:
            raise TimeoutError(SECRET)
        return ProviderUsageResult({"kind": "questions", "questions": ["Synthetic?"]}, 1, 20, 10)


@pytest.mark.parametrize("transport_failed", [False, True])
def test_receipt_write_failure_stays_unknown_and_cannot_dispatch_again(
    wire: OfflineWire,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
    transport_failed: bool,
) -> None:
    caplog.set_level("DEBUG")
    fixture = Fixture(synthetic=False)
    ledger = ReceiptFailureLedger(fixture)
    execution = OfflineExecution(fixture.service, ledger)
    execution.transport_failed = transport_failed
    fixture.service.configure_provider(execution, {fixture.registry_id: ledger.record.id})
    test_id = fixture.accept()
    result = fixture.service.run_once(test_id, uuid4())
    assert result.status == "unknown" and result.code == "connection_test_unknown"
    assert result.attempt_count == 1 and result.provider_completion_id is None
    assert execution.calls == len(ledger.claims) == len(ledger.receipts) == 1
    claim = ledger.claims[test_id]
    assert claim.reserved_minor_units == ledger.record.configuration.max_cost_minor_units
    assert ledger.receipts[0].status == ("unknown" if transport_failed else "passed")
    assert SECRET not in repr(ledger.claims) + repr(ledger.receipts)
    assert ledger.completion(test_id) is None  # Attempted receipt is not durable evidence.
    assert fixture.service.run_once(test_id, uuid4()) == result
    assert execution.calls == 1 and not wire.requests
    assert SECRET not in result.model_dump_json() + repr(fixture.repository.persisted)
    private_output(caplog, capsys)
