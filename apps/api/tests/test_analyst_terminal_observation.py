"""Characterize a terminal receipt behind a retained generating turn, without real I/O."""

from collections.abc import Callable
from copy import deepcopy
from uuid import uuid4

import psycopg
import pytest
from dsh_integration_support import FIXTURE_TOKEN
from pydantic import JsonValue, SecretStr
from test_model_qualification import MemoryRuntime
from test_model_qualification import offline as offline
from test_model_qualification import runtime as runtime

from agent_platform_api.analyst.domain import AnalystError
from agent_platform_api.analyst.provider_service import ProviderAnalystService
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.repository import PolicySnapshot
from agent_platform_api.model_credentials.domain import CredentialError
from agent_platform_api.model_credentials.service import ModelCredentialService
from agent_platform_api.provider_boundary import ProviderBoundaryError
from agent_platform_api.provider_execution.domain import (
    ExecutionError,
    ProviderAdmission,
    ProviderClaim,
    ProviderResultRejected,
)
from agent_platform_api.provider_execution.observer import (
    FailureClass,
    ProviderStage,
    ProviderStageEvent,
    observe,
)
from agent_platform_api.provider_execution.service import ProviderExecutionService
from agent_platform_api.provider_http import ProviderUsageResult

PRIVATE_DIAGNOSTIC = "synthetic-private-database-error-not-for-observer"


class Capture:
    def __init__(self, *, fails: bool) -> None:
        self.events: list[ProviderStageEvent] = []
        self.fails = fails

    def observe(self, event: ProviderStageEvent) -> None:
        self.events.append(event)
        if self.fails:
            raise RuntimeError(PRIVATE_DIAGNOSTIC)


@pytest.mark.parametrize("sink_fails", [False, True])
@pytest.mark.parametrize("phase", ["current", "credential"])
@pytest.mark.parametrize(
    "fault,classification",
    [
        ("deadline", FailureClass.TIMEOUT),
        ("query_cancelled", FailureClass.STORAGE_ERROR),
        ("transient_storage", FailureClass.INTERNAL_ERROR),
        ("permission", FailureClass.BOUNDARY_REJECTED),
        ("credential", FailureClass.BOUNDARY_REJECTED),
        ("policy", FailureClass.BOUNDARY_REJECTED),
    ],
)
def test_callback_fault_retains_first_private_cause_without_reinvocation(
    runtime: MemoryRuntime,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
    fault: str,
    classification: FailureClass,
    phase: str,
    sink_fails: bool,
) -> None:
    """Real worker/current checks; only the transport and one metadata read are synthetic.

    This proves the control-flow mechanism, not the root cause of any real call.
    No sleep/timeout, Postgres server, socket or upstream request is involved.
    """
    case = runtime.case
    conversation, turn = case.start_turn()
    analyst = ProviderAnalystService(case.analyst.service, runtime.repository)
    original_snapshot = case.security.policy_snapshot
    authority = original_snapshot()
    pending, faults, dispatches = False, 0, 0
    captured = Capture(fails=sink_fails)
    original_execution = runtime._execution

    def execution() -> tuple[ModelCredentialService, ProviderExecutionService]:
        credentials, provider = original_execution()
        provider._observer = captured
        return credentials, provider

    def current_snapshot() -> PolicySnapshot:
        nonlocal pending, faults
        if pending:
            pending = False
            faults += 1
            if fault == "deadline":
                raise TimeoutError("platform_database_deadline")
            if fault == "query_cancelled":
                raise psycopg.errors.QueryCanceled(PRIVATE_DIAGNOSTIC)
            if fault == "permission":
                raise AccessDeniedError()
            if fault == "credential":
                raise CredentialError("credential_unavailable")
            if fault == "policy":
                raise ExecutionError("provider_policy_unqualified")
            raise RuntimeError(PRIVATE_DIAGNOSTIC)
        return original_snapshot()

    def run_claim(
        claim: ProviderClaim,
        admission: ProviderAdmission,
        context: JsonValue,
        resolve: Callable[[], SecretStr],
        cancelled: Callable[[], bool],
    ) -> ProviderUsageResult:
        nonlocal pending, dispatches
        assert claim.source == "analyst_job" and claim.business_id == admission.business_id
        assert isinstance(context, dict)
        assert not cancelled()
        if phase == "credential":
            pending = True
            resolve()  # Current checks reject before any synthetic request enters.
            raise AssertionError("the injected credential callback failure must propagate")
        resolve()  # Only the existing memory fixture's synthetic credential.
        runtime.wire.sent += 1
        dispatches += 1
        observe(ProviderStage.REQUEST_ENTERED)
        pending = True
        assert cancelled()  # The real service catches this one transient read fault.
        raise ProviderBoundaryError("provider_cancelled", outcome_unknown=True)

    monkeypatch.setattr(runtime, "_execution", execution)
    monkeypatch.setattr(case.security, "policy_snapshot", current_snapshot)
    monkeypatch.setattr(runtime.wire, "run_claim", run_claim)
    with pytest.raises(ProviderResultRejected, match="^provider_current_state_rejected$"):
        runtime.run_analyst(
            case.registry_id, conversation.id, turn.id, case.actor, uuid4(), analyst
        )

    expected_dispatches = 1 if phase == "current" else 0
    assert faults == 1 and dispatches == expected_dispatches
    assert not pending and not runtime.slot.locked()
    assert original_snapshot() == authority and case.security.policy_snapshot() == authority
    assert all(decision.allowed for decision in case.security.audits)
    retained = analyst.repository.turn(conversation.id, turn.id)
    assert retained.status == "generating" and retained.revision == 2 and retained.job is not None
    claim = case.ledger.claim(retained.job.id)
    receipt = case.ledger.completion(retained.job.id)
    assert claim is not None and claim.source == "analyst_job"
    assert receipt is not None
    assert receipt.status == ("unknown" if phase == "current" else "blocked")
    assert receipt.diagnostic_code == ("timeout" if fault == "deadline" else "unknown")
    assert (
        receipt.evidence_kind,
        receipt.cost_minor_units,
        receipt.input_tokens,
        receipt.output_tokens,
        receipt.output_hash,
    ) == (None, None, None, None, None)
    assert retained.proposal_id is None and not case.state.data["proposals"]
    assert case.modeling.get(conversation.business_id).revision == 1

    # Preserve the first private cause instead of replacing it with the later
    # cancellation/credential wrapper. Sink failure never changes accounting.
    expected_stages = [ProviderStage.DISPATCH_ENTERED]
    if phase == "current":
        expected_stages.append(ProviderStage.REQUEST_ENTERED)
    expected_stages.extend(
        [
            ProviderStage.CURRENT_STATE_FAILED
            if phase == "current"
            else ProviderStage.CREDENTIAL_RESOLUTION_FAILED,
            ProviderStage.RECEIPT_COMMITTED,
        ]
    )
    assert [event.stage for event in captured.events] == expected_stages
    assert captured.events[-2].failure_class is classification
    assert all(event.claim_id == claim.id for event in captured.events)

    saved = deepcopy(case.state.data)
    # A UI polling only the stored turn status keeps seeing generating. Polling
    # changes neither the stored claim nor the known terminal completion.
    with case.access.authenticated(FIXTURE_TOKEN):
        for _ in range(5):
            assert case.analyst.get_turn(conversation.id, turn.id).status == "generating"
            assert len(case.analyst.messages(conversation.id)) == 1
    assert case.state.data == saved and dispatches == expected_dispatches

    # Neither a read nor an explicit repeat may reset unknown work to accepted.
    with pytest.raises(AnalystError, match="^analyst_turn_not_accepted$"):
        runtime.run_analyst(
            case.registry_id, conversation.id, turn.id, case.actor, uuid4(), analyst
        )
    assert case.state.data == saved and dispatches == expected_dispatches
    assert not runtime.slot.locked()
    observed: list[dict[str, str | int]] = [event.projection() for event in captured.events]
    output = capsys.readouterr()
    assert PRIVATE_DIAGNOSTIC not in repr(observed) + caplog.text + output.out + output.err
