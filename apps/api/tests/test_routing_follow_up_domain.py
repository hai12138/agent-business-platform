"""Effective verdicts, follow-up verdict and the release gate with manual overrides (CR 5m)."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import UUID

from agent_platform_api.agent.routing_evaluation_domain import (
    effective_verdict,
    follow_up_verdict,
    routing_gate,
    summarize,
)

P = UUID(int=1)
BASE = datetime(2026, 11, 12, tzinfo=UTC)


def run(cases: int) -> SimpleNamespace:
    return SimpleNamespace(
        cases=tuple(
            SimpleNamespace(
                expected_publication_id=P if i < cases - 1 else None, rewritten_from=None
            )
            for i in range(cases)
        ),
        capabilities=(SimpleNamespace(publication_id=P),),
        created_at=BASE,
    )


def result(index: int, verdict: str) -> SimpleNamespace:
    return SimpleNamespace(case_index=index, verdict=verdict)


def override(index: int, action: str, minutes: int) -> SimpleNamespace:
    return SimpleNamespace(
        case_index=index, action=action, created_at=BASE + timedelta(minutes=minutes)
    )


def test_follow_up_verdict_needs_a_unique_expected_selection() -> None:
    other = UUID(int=2)
    assert follow_up_verdict(P, "single_match", (P,)) == "passed_after_follow_up"
    assert follow_up_verdict(P, "single_match", (other,)) == "failed"
    assert follow_up_verdict(P, "ambiguous", (P, other)) == "failed"
    assert follow_up_verdict(P, "clarification_required", ()) == "failed"
    assert follow_up_verdict(P, "no_match", ()) == "failed"


def test_effective_verdict_only_overrides_failed_or_error() -> None:
    manual = override(0, "pass", 1)
    assert effective_verdict("failed", manual) == "manual_passed"  # type: ignore[arg-type]
    assert effective_verdict("error", manual) == "manual_passed"  # type: ignore[arg-type]
    assert effective_verdict("passed", manual) == "passed"  # type: ignore[arg-type]
    assert effective_verdict("passed_after_follow_up", manual) == "passed_after_follow_up"  # type: ignore[arg-type]
    assert effective_verdict("failed", None) == "failed"


def test_summary_counts_follow_up_and_manual_passes_separately_and_in_passed() -> None:
    items = run(5)
    results = tuple(
        result(i, v)
        for i, v in enumerate(["passed", "passed_after_follow_up", "failed", "error", "passed"])
    )
    plain = summarize(items, results)  # type: ignore[arg-type]
    assert (plain.passed, plain.passed_after_follow_up, plain.manual_passed) == (3, 1, 0)
    assert (plain.failed, plain.error) == (1, 1)
    overrides = (override(2, "pass", 1), override(3, "pass", 2), override(3, "revoke", 3))
    judged = summarize(items, results, overrides)  # type: ignore[arg-type]
    assert (judged.passed, judged.manual_passed, judged.failed, judged.error) == (4, 1, 0, 1)
    assert judged.by_capability[0].passed == 3 and judged.negatives.passed == 1


def test_gate_counts_effective_verdicts_reports_manual_passes_and_keeps_coverage() -> None:
    items = run(10)
    verdicts = ["passed"] * 8 + ["failed", "passed"]
    results = tuple(result(i, v) for i, v in enumerate(verdicts))
    assert routing_gate(items, results).rate_percent == 90  # type: ignore[arg-type]
    failing = tuple(result(i, "failed" if i in (7, 8) else "passed") for i in range(10))
    assert routing_gate(items, failing).passed is False  # type: ignore[arg-type]
    passed = routing_gate(items, failing, (override(7, "pass", 1),))  # type: ignore[arg-type]
    assert passed.passed is True and passed.manual_passed == 1 and passed.rate_percent == 90
    revoked = routing_gate(items, failing, (override(7, "pass", 1), override(7, "revoke", 2)))  # type: ignore[arg-type]
    assert revoked.passed is False and revoked.manual_passed == 0
    follow = tuple(result(i, "passed_after_follow_up" if i == 8 else "passed") for i in range(10))
    assert routing_gate(items, follow).passed is True  # type: ignore[arg-type]


def test_release_check_reports_manual_passes_without_changing_older_payloads() -> None:
    from agent_platform_api.release_governance.domain import Check

    assert "manual_passed" not in Check(code="routing_evaluation_passed", passed=True).model_dump(
        mode="json"
    )
    reported = Check(code="routing_evaluation_passed", passed=True, manual_passed=2)
    assert reported.model_dump(mode="json")["manual_passed"] == 2
