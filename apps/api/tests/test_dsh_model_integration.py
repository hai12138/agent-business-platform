"""Real DSH + platform service integration, with only synthetic in-memory persistence.

Run through the task's OS deny-network launcher. Its pytest plugin supplies the explicit
non-secret paths/hash as config.dsh_integration_tools. There is no environment discovery,
DB fallback, provider access, deployment, durable PostgreSQL or service-restart claim.
"""

import json
import os
import socket
import time
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import NoReturn, Protocol
from uuid import uuid4

import pytest
from dsh_integration_support import (
    FIXTURE_KEY,
    FIXTURE_TOKEN,
    CountingTransport,
    IntegrationCase,
    MemoryAnalystRepository,
    MemoryBusinessRepository,
)
from pydantic import JsonValue, SecretStr, TypeAdapter

from agent_platform_api.analyst.application import AnalystApplication
from agent_platform_api.analyst.domain import AnalystConfirmationRequest
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.application import ModelingApplication
from agent_platform_api.business.errors import RevisionConflict
from agent_platform_api.business.service import ModelingService
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.provider_execution.domain import (
    CONNECTION_PROBE,
    ExecutionError,
    ProviderAdmission,
    ProviderClaim,
)
from agent_platform_api.provider_http import ProviderUsageResult


class TransportFactory(Protocol):
    def __call__(
        self,
        text: str = "Synthetic OK",
        *,
        usage: bool = True,
        after: Callable[[], None] | None = None,
    ) -> CountingTransport: ...


@pytest.fixture(autouse=True)
def forbid_python_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def denied(*_args: object, **_kwargs: object) -> NoReturn:
        raise AssertionError("offline integration attempted a network operation")

    monkeypatch.setattr(socket, "create_connection", denied)
    monkeypatch.setattr(socket, "getaddrinfo", denied)
    monkeypatch.setattr(socket.socket, "connect", denied)
    monkeypatch.setattr(socket.socket, "connect_ex", denied)


@pytest.fixture
def transport_factory(request: pytest.FixtureRequest, tmp_path: Path) -> TransportFactory:
    from agent_platform_api.provider_execution.dsh_offline import DshOfflineExecutionTransport

    tools: object = getattr(request.config, "dsh_integration_tools", None)
    if tools is None:
        pytest.fail("explicit OS-isolated dsh_integration_tools required; no implicit runtime")
    assert isinstance(tools, dict)
    assert set(tools) == {"node", "runner", "bundle", "bundle_sha256", "python"}
    node, runner, bundle, python = (tools[key] for key in ("node", "runner", "bundle", "python"))
    pin = tools["bundle_sha256"]
    assert isinstance(node, Path) and isinstance(runner, Path)
    assert isinstance(bundle, Path) and isinstance(python, Path) and isinstance(pin, str)

    def make(
        text: str = "Synthetic OK", *, usage: bool = True, after: Callable[[], None] | None = None
    ) -> CountingTransport:
        fixture: dict[str, JsonValue] = {
            "status": 200,
            "text": text,
            "finish_reason": "stop",
            "mode": "complete",
            "delay_ms": 0,
            "usage": {
                "prompt_tokens": 5,
                "completion_tokens": 2,
                "total_tokens": 7,
                "prompt_cache_hit_tokens": 1,
                "prompt_cache_miss_tokens": 4,
            }
            if usage
            else None,
        }
        transport = DshOfflineExecutionTransport(
            node=node,
            runner=runner,
            bundle=bundle,
            bundle_sha256=pin,
            python=python,
            index_root=tmp_path / str(uuid4()),
            fixture=fixture,
            allowed_credential=FIXTURE_KEY,
        )
        return CountingTransport(transport, after=after)

    return make


@pytest.mark.parametrize(
    "probe_text",
    ["Plain text connection proof", "x" * (64 * 1024)],
    ids=["small", "large"],
)
def test_plain_probe_uses_dsh_and_platform_accounting_once(
    transport_factory: TransportFactory,
    probe_text: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Large synthetic text exercises stdio byte delivery, not a real tokenizer.
    if len(probe_text) == 64 * 1024:
        original_read = os.read

        def slow_pipe_read(descriptor: int, count: int) -> bytes:
            if count == 65536:
                time.sleep(0.1)
            return original_read(descriptor, count)

        monkeypatch.setattr(
            "agent_platform_api.provider_execution.dsh_offline.os.read", slow_pipe_read
        )
    case, transport = IntegrationCase(), transport_factory(probe_text)
    accepted, command, execution = case.accept_probe(transport)
    assert transport.calls == 0 and accepted.status == "accepted"
    assert case.credentials.get_test(case.registry_id, accepted.id, case.actor, uuid4()) == accepted
    result = case.credentials.run_once(accepted.id, uuid4())
    assert result.status == "passed" and result.attempt_count == 1, json.dumps(transport.evidence())
    assert result.evidence_kind == "synthetic_transport"
    receipt = case.ledger.completion(accepted.id)
    assert receipt is not None
    assert receipt.status == "passed" and receipt.claim_id == result.provider_completion_id
    assert receipt.input_tokens == 5 and receipt.output_tokens == 2
    assert receipt.cost_minor_units is not None and receipt.output_hash is not None
    assert len(receipt.output_hash) == 64
    assert receipt.output_hash == snapshot_hash({"output": probe_text})
    assert case.credentials.accept_test(case.registry_id, command, case.actor, uuid4()) == result
    assert case.credentials.run_once(accepted.id, uuid4()) == result
    assert transport.calls == transport.inner.sent == len(case.state.data["claims"]) == 1
    assert all(decision.allowed for decision in case.security.audits)
    claim = case.ledger.claim(accepted.id)
    assert claim is not None
    assert claim.source == "connection_test" and claim.source_id == accepted.id
    assert claim.reserved_minor_units == 10
    execution.require_current_result(accepted.id, case.actor, uuid4())
    with pytest.raises(ExecutionError, match="^provider_already_claimed$"):
        execution.execute(
            claim.admission_id,
            "connection_test",
            accepted.id,
            TypeAdapter(JsonValue).validate_python(CONNECTION_PROBE),
            subject=case.actor,
            trace=uuid4(),
        )
    assert transport.calls == transport.inner.sent == 1


def test_current_permission_denial_is_not_a_mock_allow(transport_factory: TransportFactory) -> None:
    case, transport = IntegrationCase(), transport_factory()
    accepted, _command, execution = case.accept_probe(transport)
    case.security.revoke_all()
    admission_id = next(iter(execution.admitted_ids))
    with pytest.raises(AccessDeniedError):
        execution.execute(
            admission_id,
            "connection_test",
            accepted.id,
            TypeAdapter(JsonValue).validate_python(CONNECTION_PROBE),
            subject=case.actor,
            trace=uuid4(),
        )
    assert transport.calls == 0 and not case.state.data["claims"]
    assert case.security.audits[-1].allowed is False
    result = case.credentials.run_once(accepted.id, uuid4())
    assert result.status == "blocked" and result.attempt_count == 0
    assert transport.calls == 0


def test_missing_usage_never_qualifies_or_retries(transport_factory: TransportFactory) -> None:
    case, transport = IntegrationCase(), transport_factory(usage=False)
    accepted, command, _execution = case.accept_probe(transport)
    result = case.credentials.run_once(accepted.id, uuid4())
    assert result.status == "unknown" and result.attempt_count == 1
    assert result.provider_completion_id is None and result.evidence_kind is None
    receipt = case.ledger.completion(accepted.id)
    assert receipt is not None
    assert receipt.status == "unknown"
    assert (
        receipt.cost_minor_units,
        receipt.input_tokens,
        receipt.output_tokens,
        receipt.output_hash,
        receipt.evidence_kind,
    ) == (None, None, None, None, None)
    assert case.credentials.accept_test(case.registry_id, command, case.actor, uuid4()) == result
    assert case.credentials.run_once(accepted.id, uuid4()) == result
    assert transport.calls == transport.inner.sent == len(case.state.data["claims"]) == 1


def test_missing_mandatory_egress_denies_before_claim_and_dsh(
    transport_factory: TransportFactory,
) -> None:
    case, transport = IntegrationCase(), transport_factory()
    accepted, _command, execution = case.accept_probe(transport)
    case.egress.rows.clear()
    with pytest.raises(ExecutionError, match="^provider_egress_denied$"):
        execution.execute(
            next(iter(execution.admitted_ids)),
            "connection_test",
            accepted.id,
            TypeAdapter(JsonValue).validate_python(CONNECTION_PROBE),
            subject=case.actor,
            trace=uuid4(),
        )
    assert transport.calls == transport.inner.sent == 0
    assert not case.state.data["claims"] and not case.state.data["completions"]


def test_permission_revoked_after_dsh_return_keeps_accounting_without_passing(
    transport_factory: TransportFactory,
) -> None:
    case = IntegrationCase()
    transport = transport_factory(after=case.security.revoke_all)
    accepted, _command, _execution = case.accept_probe(transport)
    result = case.credentials.run_once(accepted.id, uuid4())
    assert result.status == "blocked" and result.attempt_count == 1, json.dumps(
        transport.evidence()
    )
    assert result.provider_completion_id is None and result.evidence_kind is None
    receipt = case.ledger.completion(accepted.id)
    assert receipt is not None and receipt.status == "passed"
    assert case.security.audits[-1].allowed is False
    assert transport.calls == transport.inner.sent == 1
    assert case.credentials.run_once(accepted.id, uuid4()) == result
    assert transport.calls == 1


def test_business_dsh_proposal_needs_confirmation_and_survives_repository_reconstruction(
    transport_factory: TransportFactory,
) -> None:
    case = IntegrationCase()
    conversation, turn = case.start_turn()
    original = case.modeling.get(conversation.business_id)
    expected_purpose = "Track fictional filing requests with Human confirmation"
    output = {
        "kind": "interview",
        "interview": {
            "statement": "Clarify the fictional filing goal",
            "operations": [
                {
                    "kind": "set_metadata",
                    "value": {
                        **original.blueprint.metadata.model_dump(mode="json"),
                        "purpose": expected_purpose,
                    },
                }
            ],
        },
    }
    transport = transport_factory(json.dumps(output))
    worker = case.analyst_worker(conversation, turn, transport)
    assert turn.status == "accepted" and transport.calls == 0
    try:
        completed = worker.run(conversation.id, turn.id)
    except Exception:
        pytest.fail(json.dumps(transport.evidence()), pytrace=False)
    assert completed.status == "proposal" and completed.evidence_kind == "synthetic_transport"
    assert case.modeling.get(conversation.business_id) == original
    with case.access.authenticated(FIXTURE_TOKEN):
        proposal = case.analyst.get_proposal(conversation.id, turn.id)
        assert proposal.status == "pending" and proposal.base_revision == 1
        command = AnalystConfirmationRequest(
            proposal_id=proposal.id,
            expected_conversation_revision=1,
            expected_business_revision=1,
            idempotency_key="integration-confirm",
        )
        with pytest.raises(RevisionConflict):
            case.analyst.confirm(
                conversation.id,
                turn.id,
                command.model_copy(
                    update={
                        "expected_business_revision": 2,
                        "idempotency_key": "integration-stale-confirm",
                    }
                ),
            )
        assert case.modeling.get(conversation.business_id) == original
        assert case.analyst.get_proposal(conversation.id, turn.id).status == "pending"
        confirmed = case.analyst.confirm(conversation.id, turn.id, command)
        assert case.analyst.confirm(conversation.id, turn.id, command) == confirmed
    assert confirmed.business_revision == 2 and confirmed.actor_id == case.actor.id
    assert (
        transport.calls == transport.inner.sent == 1
        and len(case.modeling.history(conversation.business_id)) == 2
    )
    # Reconstruct actual application/domain services over retained fixture state only.
    fresh_modeling = ModelingService(MemoryBusinessRepository(case.state))
    fresh = AnalystApplication(
        ModelingApplication(case.access, fresh_modeling), MemoryAnalystRepository(case.state)
    )
    with case.access.authenticated(FIXTURE_TOKEN):
        assert fresh.get(conversation.id) == conversation
        assert fresh.get_turn(conversation.id, turn.id) == completed
        assert fresh.get_proposal(conversation.id, turn.id).status == "confirmed"
        assert fresh.confirm(conversation.id, turn.id, command) == confirmed
    draft = fresh_modeling.get(conversation.business_id)
    assert draft.id == original.id and draft.draft_id == original.draft_id and draft.revision == 2
    assert draft.blueprint.metadata.purpose == expected_purpose
    assert transport.calls == 1


def test_exhausted_admission_budget_prevents_dsh_dispatch(
    transport_factory: TransportFactory,
) -> None:
    case, transport = IntegrationCase(), transport_factory()
    accepted, _command, execution = case.accept_probe(transport)
    admission_id = next(iter(execution.admitted_ids))
    admission = case.ledger.admission(admission_id)
    assert admission is not None
    admission = ProviderAdmission.model_validate({**admission.model_dump(), "attempt_limit": 2})
    case.state.data["admissions"][admission.id] = admission
    prior_id = uuid4()
    # Synthetic previously consumed reservation. No transport or authority is mocked.
    prior = ProviderClaim(
        id=prior_id,
        source_id=prior_id,
        source="connection_test",
        admission_id=admission.id,
        owner_id=case.actor.id,
        context_hash=snapshot_hash({**CONNECTION_PROBE}),
        evidence_hash=snapshot_hash(admission.configuration.evidence.model_dump(mode="json")),
        reserved_minor_units=admission.total_minor_units,
        egress_revisions=tuple((row.id, row.revision) for row in case.egress.policies()),
        created_at=datetime.now(UTC),
        trace_id=uuid4(),
    )
    assert case.ledger.reserve(prior)
    assert len(case.state.data["claims"]) < admission.attempt_limit
    with pytest.raises(ExecutionError, match="^provider_budget_exhausted$"):
        execution.execute(
            admission.id,
            "connection_test",
            accepted.id,
            TypeAdapter(JsonValue).validate_python(CONNECTION_PROBE),
            subject=case.actor,
            trace=uuid4(),
        )
    assert transport.calls == transport.inner.sent == 0
    assert case.ledger.claim(accepted.id) is None
    assert case.state.data["claims"] == {prior_id: prior}
    assert not case.state.data["completions"]
    assert case.credentials.get_test(case.registry_id, accepted.id, case.actor, uuid4()) == accepted
    assert accepted.status == "accepted" and accepted.attempt_count == 0


def test_analyst_claim_rejects_connection_probe_content_kind(
    transport_factory: TransportFactory,
) -> None:
    class ProbeLabelTransport(CountingTransport):
        def run_claim(
            self,
            claim: ProviderClaim,
            admission: ProviderAdmission,
            context: JsonValue,
            resolve: Callable[[], SecretStr],
            cancelled: Callable[[], bool],
        ) -> ProviderUsageResult:
            actual = super().run_claim(claim, admission, context, resolve, cancelled)
            # Deliberately corrupt only the type label after genuine DSH completion.
            return replace(actual, content_kind="connection_probe")

    case = IntegrationCase()
    conversation, turn = case.start_turn()
    original = case.modeling.get(conversation.business_id)
    response = {
        "kind": "interview",
        "interview": {
            "statement": "Clarify the fictional filing goal",
            "operations": [
                {
                    "kind": "set_metadata",
                    "value": {
                        **original.blueprint.metadata.model_dump(mode="json"),
                        "purpose": "This result must never enter Draft",
                    },
                }
            ],
        },
    }
    transport = ProbeLabelTransport(transport_factory(json.dumps(response)).inner)
    worker = case.analyst_worker(conversation, turn, transport)
    from agent_platform_api.provider_execution.domain import ProviderResultRejected

    with pytest.raises(ProviderResultRejected, match="^provider_call_unknown$"):
        worker.run(conversation.id, turn.id)
    assert transport.calls == transport.inner.sent == 1, json.dumps(transport.evidence())
    observed = transport.inner.last_observation
    assert observed is not None and observed.get("content_state") == "analyst_valid", json.dumps(
        transport.evidence()
    )
    assert case.modeling.get(conversation.business_id) == original
    assert not case.state.data["proposals"] and not case.state.data["confirmations"]
    assert len(case.modeling.history(conversation.business_id)) == 1
    stored = case.analyst.service.repository.turn(conversation.id, turn.id)
    assert stored.status == "generating" and stored.proposal_id is None
    receipts = tuple(case.state.data["completions"].values())
    assert len(receipts) == 1 and receipts[0].status == "unknown"
    assert receipts[0].output_hash is None and receipts[0].evidence_kind is None
