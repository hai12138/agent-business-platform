from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock
from uuid import UUID, uuid4

import pytest

from agent_platform_api.agent.routing_evaluation_domain import (
    ROUTING_PASS_THRESHOLD,
    routing_gate,
)
from agent_platform_api.agent.runtime_composition import AgentRuntimeServices
from agent_platform_api.release_governance.source import PlatformReleaseSource

A, B = UUID(int=1), UUID(int=2)


def _run(cases: list[UUID | None], capabilities: tuple[UUID, ...] = (A,)) -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid4(),
        integrity_hash="c" * 64,
        created_at=datetime(2026, 11, 11, 8, 0, tzinfo=UTC),
        capabilities=tuple(SimpleNamespace(publication_id=item) for item in capabilities),
        cases=tuple(SimpleNamespace(expected_publication_id=item) for item in cases),
    )


def _results(verdicts: list[str]) -> tuple[SimpleNamespace, ...]:
    return tuple(SimpleNamespace(case_index=i, verdict=v) for i, v in enumerate(verdicts))


def test_threshold_is_ninety_percent() -> None:
    assert ROUTING_PASS_THRESHOLD == 0.9


def test_passing_run_with_full_coverage_passes() -> None:
    gate = routing_gate(_run([A] * 9 + [None]), _results(["passed"] * 10))  # type: ignore[arg-type]
    assert gate.passed and gate.rate_percent == 100 and gate.has_negative
    assert gate.uncovered_publication_ids == ()


def test_exactly_ninety_percent_passes_and_just_below_does_not() -> None:
    cases = [A] * 9 + [None]
    assert routing_gate(_run(cases), _results(["passed"] * 9 + ["failed"])).passed  # type: ignore[arg-type]
    low = routing_gate(_run(cases), _results(["passed"] * 8 + ["failed"] * 2))  # type: ignore[arg-type]
    assert not low.passed and low.rate_percent == 80


def test_missing_capability_coverage_blocks_even_at_full_rate() -> None:
    gate = routing_gate(_run([A, None], (A, B)), _results(["passed", "passed"]))  # type: ignore[arg-type]
    assert not gate.passed and gate.uncovered_publication_ids == (B,)


def test_a_run_without_a_negative_case_blocks() -> None:
    gate = routing_gate(_run([A, A]), _results(["passed", "passed"]))  # type: ignore[arg-type]
    assert not gate.passed and not gate.has_negative


def test_errors_count_against_the_rate() -> None:
    gate = routing_gate(_run([A] * 9 + [None]), _results(["passed"] * 8 + ["error", "failed"]))  # type: ignore[arg-type]
    assert not gate.passed


def _reader(run: SimpleNamespace | None, verdicts: list[str]) -> PlatformReleaseSource:
    runtime = Mock(spec=AgentRuntimeServices)
    runtime.routing_evaluations = MagicMock()
    runtime.routing_evaluations.repository.latest_completed.return_value = run
    runtime.routing_evaluations.repository.results.return_value = _results(verdicts)
    assembly = Mock()
    assembly.repository.versions.return_value = ()
    return PlatformReleaseSource(assembly, runtime)


def _source() -> SimpleNamespace:
    return SimpleNamespace(
        version=SimpleNamespace(
            id=uuid4(),
            agent_id=uuid4(),
            integrity_hash="d" * 64,
            capabilities=(object(),),
            configuration=SimpleNamespace(data_qa_models=()),
        )
    )


def test_no_completed_run_for_the_version_blocks() -> None:
    check = _reader(None, [])._routing_check(_source())  # type: ignore[arg-type] # noqa: SLF001
    assert check.code == "routing_evaluation_passed" and not check.passed
    assert check.rate_percent is None


def test_check_reports_rate_time_and_uncovered_ids() -> None:
    run = _run([A, None], (A, B))
    check = _reader(run, ["passed", "failed"])._routing_check(_source())  # type: ignore[arg-type] # noqa: SLF001
    assert not check.passed
    assert (check.rate_percent, check.uncovered_publication_ids) == (50, (B,))
    assert check.observed_at == run.created_at and check.source_id == run.id


def test_the_lookup_is_by_exact_version_and_hash() -> None:
    reader = _reader(_run([A, None]), ["passed", "passed"])
    source = _source()
    assert reader._routing_check(source).passed  # type: ignore[arg-type] # noqa: SLF001
    reader.runtime.routing_evaluations.repository.latest_completed.assert_called_once_with(  # type: ignore[attr-defined]
        source.version.id, source.version.integrity_hash
    )


@pytest.mark.parametrize("healthy", [True, False])
def test_promote_is_blocked_when_the_routing_check_fails(healthy: bool) -> None:
    from agent_platform_api.release_governance.domain import Check, ReleaseError
    from tests.test_release_governance import Scenario  # type: ignore[import-not-found]

    s = Scenario()
    original = s.sources.inspect
    s.sources.inspect = lambda *a: (  # type: ignore[method-assign]
        *original(*a),
        Check(code="routing_evaluation_passed", passed=healthy),
    )
    if healthy:
        s.publish()
    else:
        with pytest.raises(ReleaseError, match="preflight_blocked"):
            s.publish()
        assert not s.repo.deployments


def test_gate_object_serializes_with_the_fields_the_web_reads() -> None:
    from agent_platform_api.agent.routing_evaluation_domain import RoutingGate

    gate = RoutingGate(
        passed=False,
        rate_percent=80,
        observed_at=datetime.now(UTC),
        uncovered_publication_ids=(A,),
        has_negative=False,
        manual_passed=1,
    )
    dumped = gate.model_dump(mode="json")
    assert {
        "passed",
        "rate_percent",
        "uncovered_publication_ids",
        "has_negative",
        "manual_passed",
    } <= set(dumped)
    assert dumped["uncovered_publication_ids"] == [str(A)]
