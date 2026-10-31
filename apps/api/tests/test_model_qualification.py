"""Qualification facts and fresh Business admission with memory-only ports."""

import socket
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, cast
from uuid import NAMESPACE_URL, uuid4, uuid5

import psycopg
import pytest
from dsh_integration_support import CountingTransport, IntegrationCase
from pydantic import JsonValue, SecretStr

from agent_platform_api.analyst.domain import AnalystError
from agent_platform_api.analyst.provider_service import ProviderAnalystService
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.model_credentials.domain import CredentialError
from agent_platform_api.model_credentials.service import ModelCredentialService
from agent_platform_api.provider_execution.configured_model import (
    ConfiguredModelRuntime,
    ModelExecutionPolicy,
)
from agent_platform_api.provider_execution.domain import (
    ExecutionError,
    ProviderAdmission,
    ProviderClaim,
)
from agent_platform_api.provider_execution.service import ProviderExecutionService
from agent_platform_api.provider_http import ProviderUsageResult


class SyntheticTransport:
    evidence_kind: Literal["synthetic_transport", "real_provider"] = "synthetic_transport"

    def __init__(self) -> None:
        self.sent = 0
        self.after: Callable[[], None] = lambda: None

    def run_claim(
        self,
        claim: ProviderClaim,
        admission: ProviderAdmission,
        context: JsonValue,
        resolve: Callable[[], SecretStr],
        cancelled: Callable[[], bool],
    ) -> ProviderUsageResult:
        assert not cancelled()
        resolve()
        self.sent += 1
        self.after()
        if claim.source == "analyst_job":
            return ProviderUsageResult(
                {"kind": "questions", "questions": ["Who approves this fictional request?"]},
                1,
                5,
                2,
            )
        return ProviderUsageResult("Synthetic OK", 1, 5, 2, "connection_probe")


class MemoryRuntime(ConfiguredModelRuntime):
    def __init__(self, case: IntegrationCase, policy: ModelExecutionPolicy) -> None:
        self.case, self.current_policy = case, policy
        self.wire = SyntheticTransport()
        super().__init__(
            "unused-offline", case.credentials, case.access, lambda: self.current_policy, self.wire
        )
        self.metadata, self.repository = case.metadata, case.ledger

    def _execution(self) -> tuple[ModelCredentialService, ProviderExecutionService]:
        return self.credentials, ProviderExecutionService(
            self.repository,
            self.credentials,
            self.access,
            self.metadata,
            self.case.egress,
            transport=self.wire,
        )


@pytest.fixture(autouse=True)
def offline(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*_args: object, **_kwargs: object) -> Any:
        raise AssertionError("qualification tests must not use DB or network")

    monkeypatch.setattr(psycopg, "connect", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)


@pytest.fixture
def runtime(monkeypatch: pytest.MonkeyPatch) -> MemoryRuntime:
    case = IntegrationCase()
    binding = case.credential_repository.binding
    assert binding is not None
    identity = uuid5(
        NAMESPACE_URL,
        f"model-binding:{case.registry_id}:{binding.registry_revision}:{binding.generation}",
    )
    case.metadata.policy = case.metadata.policy.model_copy(update={"id": identity})
    template = case.admission()
    case.state.data["admissions"].clear()
    options = template.configuration.deepseek
    assert options is not None
    policy = ModelExecutionPolicy(
        id=uuid4(),
        purpose="configured_model_execution",
        registry_id=case.registry_id,
        execution_approval_reference="Synthetic business approval",
        allow_analyst=True,
        endpoint="https://api.deepseek.com/chat/completions",
        provider=template.configuration.evidence.provider,
        destination=template.configuration.evidence.destination,
        budget=template.configuration.budget_reference,
        currency="USD",
        max_cost_minor_units=10,
        total_minor_units=20,
        attempt_limit=2,
        deepseek=options,
        allowed_addresses=("1.1.1.1",),
        expires_at=datetime.now(UTC) + timedelta(hours=1),
        approved_by="Synthetic fixture",
        approval_reference="No real request authorized",
    )
    result = MemoryRuntime(case, policy)
    accepted, _, _ = case.accept_probe(cast(CountingTransport, result.wire))
    assert case.credentials.run_once(accepted.id, uuid4()).status == "passed"
    saved = case.credential_repository.test(accepted.id)
    assert saved is not None and saved.provider_admission_id is not None
    original = case.ledger.admission(saved.provider_admission_id)
    assert original is not None
    operator = original.configuration.model_copy(
        update={"budget_reference": policy.budget.model_copy(update={"version": str(original.id)})}
    )
    case.state.data["admissions"][original.id] = original.model_copy(
        update={
            "configuration": operator,
            "probe_policy_hash": snapshot_hash(policy.model_dump(mode="json")),
            "probe_budget_parent_version": policy.budget.version,
        }
    )
    # The synthetic persisted ledger proof carries the updated immutable evidence hash.
    claim = case.ledger.claim(accepted.id)
    assert claim is not None
    case.state.data["claims"][claim.id] = claim.model_copy(
        update={"evidence_hash": snapshot_hash(operator.evidence.model_dump(mode="json"))}
    )

    class Rows:
        def __init__(self, value: tuple[object, ...] | None) -> None:
            self.value = value

        def fetchone(self) -> tuple[object, ...] | None:
            return self.value

    class Connection:
        def execute(self, query: str, parameters: tuple[object, ...]) -> Rows:
            if "FROM platform_model_credentials.connection_test" in query:
                tests = [
                    item.result
                    for item in case.credential_repository.tests.values()
                    if (
                        item.result.registry_id,
                        item.result.registry_revision,
                        item.result.credential_generation,
                    )
                    == parameters
                ]
                tests.sort(key=lambda item: (item.created_at, item.id), reverse=True)
                return Rows((tests[0].id,) if tests else None)
            assert "FROM platform_provider_execution.admission WHERE budget_id=%s" in query
            admissions = [
                item
                for item in case.state.data["admissions"].values()
                if item.configuration.budget_reference.resource_id == parameters[0]
            ]
            return Rows((len(admissions), sum(item.total_minor_units for item in admissions)))

    @contextmanager
    def connection(_dsn: str) -> Iterator[Connection]:
        yield Connection()

    monkeypatch.setattr(
        "agent_platform_api.provider_execution.configured_model.platform_connection", connection
    )
    monkeypatch.setattr(
        "agent_platform_api.provider_execution.manual_probe.platform_connection", connection
    )
    return result


def qualification(runtime: MemoryRuntime) -> Any:
    return runtime.qualification(runtime.case.registry_id, runtime.case.actor, uuid4())


def test_expired_connection_admission_does_not_expire_current_business_proof(
    runtime: MemoryRuntime,
) -> None:
    identity, original = next(iter(runtime.case.state.data["admissions"].items()))
    runtime.case.state.data["admissions"][identity] = original.model_copy(
        update={
            "created_at": datetime.now(UTC) - timedelta(hours=2),
            "expires_at": datetime.now(UTC) - timedelta(hours=1),
        }
    )
    result = qualification(runtime)
    assert result.test.status == "passed" and result.runtime_eligible
    assert result.runtime_blocker is None
    assert len(runtime.case.state.data["admissions"]) == runtime.wire.sent == 1


def test_new_business_policy_does_not_require_a_second_connection(runtime: MemoryRuntime) -> None:
    runtime.current_policy = runtime.current_policy.model_copy(
        update={
            "execution_approval_reference": "A fresh explicitly reviewed Business approval",
            "expires_at": datetime.now(UTC) + timedelta(hours=2),
        }
    )
    result = qualification(runtime)
    assert result.runtime_eligible and result.runtime_blocker is None
    assert runtime.wire.sent == 1


@pytest.mark.parametrize(
    "field", ["source", "source_id", "owner_id", "admission_id", "context_hash", "evidence_hash"]
)
def test_unrelated_claim_never_becomes_connection_proof(runtime: MemoryRuntime, field: str) -> None:
    identity, claim = next(iter(runtime.case.state.data["claims"].items()))
    value: object = (
        "analyst_job" if field == "source" else ("0" * 64 if field.endswith("hash") else uuid4())
    )
    runtime.case.state.data["claims"][identity] = claim.model_copy(update={field: value})
    observed = qualification(runtime)
    assert not observed.runtime_eligible and observed.runtime_blocker == "connection_unverified"
    assert runtime.wire.sent == 1


def test_real_transport_never_reuses_synthetic_proof(runtime: MemoryRuntime) -> None:
    runtime.wire.evidence_kind = "real_provider"
    observed = qualification(runtime)
    assert observed.test.evidence_kind == "synthetic_transport"
    assert not observed.runtime_eligible and observed.runtime_blocker == "connection_unverified"
    assert runtime.wire.sent == 1


@pytest.mark.parametrize("part", ["owner", "admission", "generation", "receipt", "completed"])
def test_broken_persisted_proof_associations_fail_closed(runtime: MemoryRuntime, part: str) -> None:
    identity, saved = next(iter(runtime.case.credential_repository.tests.items()))
    if part == "owner":
        runtime.case.credential_repository.tests[identity] = replace(saved, owner_id=uuid4())
    elif part == "admission":
        runtime.case.credential_repository.tests[identity] = replace(
            saved, provider_admission_id=uuid4()
        )
    elif part == "generation":
        runtime.case.credential_repository.tests[identity] = replace(
            saved, binding=replace(saved.binding, generation=uuid4())
        )
    elif part == "receipt":
        receipt = runtime.case.state.data["completions"][identity]
        runtime.case.state.data["completions"][identity] = receipt.model_copy(
            update={"claim_id": uuid4()}
        )
    else:
        runtime.case.credential_repository.tests[identity] = replace(
            saved, result=saved.result.model_copy(update={"completed_at": None})
        )
    result = qualification(runtime)
    assert not result.runtime_eligible and result.runtime_blocker == "connection_unverified"
    assert runtime.wire.sent == 1


def test_qualification_read_never_resolves_key_or_persists_candidate(
    runtime: MemoryRuntime,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbidden(*_args: object, **_kwargs: object) -> Any:
        raise AssertionError("qualification cannot resolve a secret or admit a workload")

    monkeypatch.setattr(runtime.credentials.store, "resolve", forbidden)
    monkeypatch.setattr(runtime.repository, "admit", forbidden)
    assert qualification(runtime).runtime_eligible
    assert qualification(runtime).runtime_eligible
    assert (
        len(runtime.case.state.data["admissions"])
        == len(runtime.case.state.data["claims"])
        == runtime.wire.sent
        == 1
    )


def test_latest_unknown_does_not_fall_back_to_previous_pass(runtime: MemoryRuntime) -> None:
    old = next(iter(runtime.case.credential_repository.tests.values()))
    latest = old.result.model_copy(
        update={
            "id": uuid4(),
            "status": "unknown",
            "evidence_kind": None,
            "provider_completion_id": None,
            "code": "connection_test_unknown",
            "created_at": datetime.now(UTC),
            "completed_at": datetime.now(UTC),
        }
    )
    runtime.case.credential_repository.tests[latest.id] = replace(old, result=latest)
    observed = qualification(runtime)
    assert observed.test.id == latest.id and observed.test.status == "unknown"
    assert not observed.runtime_eligible and observed.runtime_blocker == "connection_unverified"
    assert len(runtime.case.state.data["claims"]) == runtime.wire.sent == 1


def test_business_preflight_uses_use_authority_not_test_connection(runtime: MemoryRuntime) -> None:
    runtime.case.security.policies = tuple(
        item for item in runtime.case.security.policies if item.action != "test_connection"
    )
    assert qualification(runtime).runtime_eligible
    with pytest.raises(AccessDeniedError):
        runtime.offer(runtime.case.registry_id, runtime.case.actor, uuid4())
    runtime.case.security.policies = tuple(
        item for item in runtime.case.security.policies if item.action != "use"
    )
    observed = qualification(runtime)
    assert not observed.runtime_eligible and observed.runtime_blocker == "permission_denied"
    assert runtime.wire.sent == 1


@pytest.mark.parametrize(
    "change,blocker",
    [
        ("business", "business_disabled"),
        ("closed", "runtime_unconfigured"),
        ("expiry", "runtime_unconfigured"),
        ("price", "runtime_unconfigured"),
        ("egress", "egress_denied"),
        ("credential", "credential_unavailable"),
        ("untested", "not_tested"),
        ("provider", "configuration_changed"),
    ],
)
def test_readiness_reports_current_gate_without_changing_evidence(
    runtime: MemoryRuntime,
    change: str,
    blocker: str,
) -> None:
    if change == "business":
        runtime.current_policy = runtime.current_policy.model_copy(update={"allow_analyst": False})
    elif change == "closed":
        runtime.closed = True
    elif change == "expiry":
        runtime.current_policy = runtime.current_policy.model_copy(
            update={"expires_at": datetime.now(UTC) - timedelta(seconds=1)}
        )
    elif change == "price":
        assert runtime.current_policy.deepseek is not None
        runtime.current_policy = runtime.current_policy.model_copy(
            update={
                "deepseek": runtime.current_policy.deepseek.model_copy(
                    update={"price_valid_until": datetime.now(UTC) - timedelta(seconds=1)}
                )
            }
        )
    elif change == "egress":
        runtime.case.egress.rows.clear()
    elif change == "credential":
        binding = runtime.case.credential_repository.binding
        assert binding is not None
        runtime.case.credential_repository.binding = replace(binding, revoked=True)
    elif change == "untested":
        runtime.case.credential_repository.tests.clear()
    else:
        runtime.current_policy = runtime.current_policy.model_copy(
            update={"provider_name": "Different"}
        )
    observed = qualification(runtime)
    assert not observed.runtime_eligible and observed.runtime_blocker == blocker
    assert len(runtime.case.state.data["claims"]) == runtime.wire.sent == 1


def exhausted(runtime: MemoryRuntime, mode: str) -> None:
    runtime.current_policy = ModelExecutionPolicy.model_validate(
        runtime.current_policy.model_dump()
        | {
            "total_minor_units": 10,
            "attempt_limit": 1,
            "analyst_budget_mode": mode,
        }
    )


def test_analyst_profile_ignores_aggregate_modes_but_preserves_probe_limit(
    runtime: MemoryRuntime,
) -> None:
    assert runtime.current_policy.analyst_budget_mode == "enforced"
    exhausted(runtime, "enforced")
    observed = qualification(runtime)
    assert observed.runtime_eligible and observed.runtime_blocker is None
    assert observed.analyst_execution_profile == "business-analyst-max/1"
    exhausted(runtime, "meter_only")
    assert qualification(runtime).runtime_eligible
    with pytest.raises(CredentialError, match="connection_test_capacity_exceeded"):
        runtime.offer(runtime.case.registry_id, runtime.case.actor, uuid4())
    assert len(runtime.case.state.data["admissions"]) == runtime.wire.sent == 1


def test_meter_only_business_has_fresh_exact_admission_and_one_send(runtime: MemoryRuntime) -> None:
    exhausted(runtime, "meter_only")
    historical = dict(runtime.case.state.data["admissions"])
    conversation, turn = runtime.case.start_turn()
    service = ProviderAnalystService(runtime.case.analyst.service, runtime.repository)
    runtime.run_analyst(
        runtime.case.registry_id, conversation.id, turn.id, runtime.case.actor, uuid4(), service
    )
    result = service.repository.turn(conversation.id, turn.id)
    assert result.status == "questions" and runtime.wire.sent == 2
    for identity, old in historical.items():
        assert runtime.case.state.data["admissions"][identity] == old
    fresh = [
        value
        for identity, value in runtime.case.state.data["admissions"].items()
        if identity not in historical
    ]
    assert len(fresh) == 1
    assert fresh[0].business_id == conversation.business_id and fresh[0].attempt_limit == 1
    assert fresh[0].probe_policy_hash is None and fresh[0].probe_budget_parent_version is None
    options = fresh[0].configuration.deepseek
    assert options is not None
    expected_reservation = (
        1048576 * options.input_minor_units_per_million
        + 65536 * options.output_minor_units_per_million
        + 999999
    ) // 1000000
    assert fresh[0].configuration.execution_profile == "business-analyst-max/1"
    assert (
        fresh[0].configuration.max_cost_minor_units
        == fresh[0].total_minor_units
        == expected_reservation
    )
    assert all(
        item.cost_minor_units == 1 for item in runtime.case.state.data["completions"].values()
    )
    with pytest.raises(AnalystError, match="analyst_turn_not_accepted"):
        runtime.run_analyst(
            runtime.case.registry_id, conversation.id, turn.id, runtime.case.actor, uuid4(), service
        )
    assert (
        len(runtime.case.state.data["admissions"])
        == len(runtime.case.state.data["claims"])
        == runtime.wire.sent
        == 2
    )


@pytest.mark.parametrize("deny", ["permission", "egress"])
def test_business_specific_gate_still_denies_before_admit_or_send(
    runtime: MemoryRuntime, deny: str
) -> None:
    exhausted(runtime, "meter_only")
    conversation, turn = runtime.case.start_turn()
    if deny == "permission":
        runtime.case.security.policies = tuple(
            item for item in runtime.case.security.policies if item.action != "propose"
        )
    else:
        runtime.case.egress.rows = [
            item for item in runtime.case.egress.rows if item.scope == "platform"
        ]
    assert qualification(runtime).runtime_eligible
    with pytest.raises((AccessDeniedError, ExecutionError)):
        runtime.run_analyst(
            runtime.case.registry_id,
            conversation.id,
            turn.id,
            runtime.case.actor,
            uuid4(),
            ProviderAnalystService(runtime.case.analyst.service, runtime.repository),
        )
    assert (
        len(runtime.case.state.data["admissions"])
        == len(runtime.case.state.data["claims"])
        == runtime.wire.sent
        == 1
    )


def test_late_permission_revoke_retains_usage_without_applying_result(
    runtime: MemoryRuntime,
) -> None:
    exhausted(runtime, "meter_only")
    conversation, turn = runtime.case.start_turn()
    runtime.wire.after = runtime.case.security.revoke_all
    service = ProviderAnalystService(runtime.case.analyst.service, runtime.repository)
    with pytest.raises(AccessDeniedError):
        runtime.run_analyst(
            runtime.case.registry_id, conversation.id, turn.id, runtime.case.actor, uuid4(), service
        )
    # Existing worker preserves the generating turn on authority loss; it neither
    # applies late output nor schedules a retry. Terminal UI recovery is separate.
    assert service.repository.turn(conversation.id, turn.id).status == "generating"
    assert all(
        item.status == "passed" and item.cost_minor_units == 1
        for item in runtime.case.state.data["completions"].values()
    )
    assert runtime.wire.sent == 2
