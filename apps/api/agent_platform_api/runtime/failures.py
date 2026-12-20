"""Safe recovery descriptions are not permission grants or automatic write retries."""

import re
from typing import Literal

from agent_platform_api.business.domain import Definition


class RuntimeFailure(Definition):
    code: str
    category: Literal[
        "retryable", "non_retryable", "conflict", "intervention_required", "reconciliation_needed"
    ]
    recovery: Literal[
        "reread", "correct_input", "refresh_and_confirm", "repair_required", "reconcile"
    ]
    automatic_write_retry: Literal[False] = False


def classify_failure(code: str, *, uncertain_write: bool = False) -> RuntimeFailure:
    safe_code = code if re.fullmatch(r"[a-z][a-z0-9_]{0,100}", code) else "runtime_failure"
    if uncertain_write:
        return RuntimeFailure(
            code=safe_code, category="reconciliation_needed", recovery="reconcile"
        )
    if safe_code in {
        "engine_unavailable",
        "engine_timer_observation_unavailable",
        "engine_timeout",
        "engine_history_unavailable",
        "engine_activity_history_unavailable",
        "engine_task_observation_unavailable",
        "engine_activity_history_incomplete",
        "incomplete_engine_task_page",
    }:
        return RuntimeFailure(code=safe_code, category="retryable", recovery="reread")
    if safe_code in {
        "invalid_request",
        "deployment_unavailable",
        "deployment_not_ready",
        "invalid_runtime_input",
        "unknown_business_field",
        "external_source_is_not_client_owned",
        "required_business_field",
        "invalid_field_type",
        "invalid_text_encoding",
        "invalid_numeric_field",
        "field_below_minimum",
        "field_above_maximum",
        "field_too_long",
        "field_too_short",
        "invalid_choice",
        "reference_value_unknown",
        "reference_check_unavailable",
        "invalid_temporal_field",
        "field_type_not_supported",
        "field_not_editable_at_node",
        "start_source_not_enabled",
        "access_denied",
        "current_action_denied",
        "engine_denied",
    }:
        return RuntimeFailure(code=safe_code, category="non_retryable", recovery="correct_input")
    if safe_code in {
        "invalid_command_transition",
        "idempotency_key_conflict",
        "task_revision_or_state_conflict",
        "task_revision_conflict",
        "command_revision_conflict",
        "instance_revision_conflict",
        "instance_command_pending",
        "task_action_not_available",
        "instance_not_running",
        "task_command_reservation_conflict",
        "task_already_ended",
        "engine_task_already_claimed",
        "task_not_claimable",
        "task_not_releasable",
        "participant_not_ready",
        "delegation_pending",
        "delegate_result_pending",
        "engine_delegation_pending",
        "task_rule_not_satisfied",
        "conflict",
    }:
        return RuntimeFailure(code=safe_code, category="conflict", recovery="refresh_and_confirm")
    return RuntimeFailure(
        code=safe_code, category="intervention_required", recovery="repair_required"
    )
