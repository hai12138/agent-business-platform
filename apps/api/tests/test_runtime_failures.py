import pytest

from agent_platform_api.runtime.failures import classify_failure


@pytest.mark.parametrize(
    "code,category,recovery",
    [
        ("engine_unavailable", "retryable", "reread"),
        ("engine_timeout", "retryable", "reread"),
        ("engine_activity_history_unavailable", "retryable", "reread"),
        ("invalid_request", "non_retryable", "correct_input"),
        ("deployment_unavailable", "non_retryable", "correct_input"),
        ("task_revision_or_state_conflict", "conflict", "refresh_and_confirm"),
        ("invalid_command_transition", "conflict", "refresh_and_confirm"),
        ("idempotency_key_conflict", "conflict", "refresh_and_confirm"),
        ("timer_execution_failed", "intervention_required", "repair_required"),
        ("engine_history_association_mismatch", "intervention_required", "repair_required"),
        ("required_human_unavailable", "intervention_required", "repair_required"),
        ("assignment_rule_not_unique", "intervention_required", "repair_required"),
    ],
)
def test_failure_category_never_authorizes_automatic_write_retry(
    code: str, category: str, recovery: str
) -> None:
    failure = classify_failure(code)
    assert failure.code == code and failure.category == category and failure.recovery == recovery
    assert failure.automatic_write_retry is False


def test_uncertain_write_requires_reconciliation_even_for_retryable_transport_failure() -> None:
    failure = classify_failure("engine_timeout", uncertain_write=True)
    assert failure.category == "reconciliation_needed" and failure.recovery == "reconcile"
    assert failure.automatic_write_retry is False
