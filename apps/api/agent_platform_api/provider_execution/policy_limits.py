"""Policy ceilings over the existing provider ledger, with no second usage ledger."""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from psycopg.rows import dict_row

from agent_platform_api.deepseek_protocol import CONTEXT_TOKEN_CEILING
from agent_platform_api.model_governance.domain import Limits, Money
from agent_platform_api.model_governance.execution import EffectiveModelPolicy
from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.provider_boundary import chat_options

from .domain import ExecutionError, ProviderAdmission


@dataclass(frozen=True)
class PolicyUsage:
    active: int = 0
    minute_requests: int = 0
    minute_tokens: int = 0
    daily_tokens: int = 0
    daily_minor_units: int = 0
    monthly_minor_units: int = 0
    currencies: tuple[str, ...] = ()


def reserved_tokens(admission: ProviderAdmission) -> int:
    options = chat_options(admission.configuration)
    if (
        admission.configuration.protocol not in ("deepseek-chat/1", "openai-compatible/1")
        or options is None
        or options.max_tokens is None
    ):
        raise ExecutionError("policy_token_bound_unavailable")
    # Retain the codec's documented full-context bound. A guessed tokenizer must not
    # turn a configured token ceiling into best-effort accounting.
    return CONTEXT_TOKEN_CEILING + options.max_tokens


def check_limits(limits: Limits, usage: PolicyUsage, admission: ProviderAdmission) -> None:
    config, tokens = admission.configuration, reserved_tokens(admission)
    options = chat_options(config)
    assert options is not None and options.max_tokens is not None
    checks = (
        (limits.concurrency, usage.active + 1, "concurrency"),
        (limits.requests_per_minute, usage.minute_requests + 1, "request_rate"),
        (limits.tokens_per_minute, usage.minute_tokens + tokens, "token_rate"),
        (limits.daily_tokens, usage.daily_tokens + tokens, "daily_tokens"),
        (limits.context_tokens, tokens, "context_tokens"),
        (limits.timeout_seconds, config.timeout_seconds, "timeout"),
        (limits.max_output_tokens, options.max_tokens, "output_tokens"),
    )
    for ceiling, projected, reason in checks:
        if ceiling is not None and projected > ceiling:
            raise ExecutionError("policy_limit_" + reason)
    for money_ceiling, spent, reason in (
        (limits.daily_money, usage.daily_minor_units, "daily_money"),
        (limits.monthly_money, usage.monthly_minor_units, "monthly_money"),
    ):
        if not isinstance(money_ceiling, Money):
            continue
        if money_ceiling.currency != config.currency or any(
            currency != money_ceiling.currency for currency in usage.currencies
        ):
            raise ExecutionError("policy_budget_currency_mismatch")
        if Decimal(spent + config.max_cost_minor_units) > Decimal(money_ceiling.amount) * 100:
            raise ExecutionError("policy_limit_" + reason)


class PolicyUsageRepository:
    """Call under the provider reserve transaction; its shared DB latch serializes claims.

    All revisions of an identity share its usage. Parent ceilings cover every child and
    child revision whose exact selected parent references that identity. Unknown/blocked
    results retain reservations. Pending claims retain concurrency after process restart.
    """

    def __init__(self, dsn: str) -> None:
        self.dsn = dsn

    def usage(self, policy_id: UUID, now: datetime | None = None) -> PolicyUsage:
        now = now or datetime.now(UTC)
        day = now.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
        month = day.replace(day=1)
        with platform_connection(self.dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                """WITH calls AS (
                  SELECT c.created_at, f.claim_id, f.status,
                    a.payload->'configuration'->>'currency' currency,
                    CASE WHEN f.status='passed' THEN f.input_tokens+f.output_tokens
                      ELSE %(context)s+COALESCE((a.payload->'configuration'->'deepseek'
                        ->>'max_tokens')::bigint,
                        (a.payload->'configuration'->'openai_compatible'
                        ->>'max_tokens')::bigint,0) END tokens,
                    CASE WHEN f.status='passed' THEN f.cost_minor_units
                      ELSE c.reserved_minor_units END cost
                  FROM platform_provider_execution.claim c
                  JOIN platform_provider_execution.admission a ON a.id=c.admission_id
                  LEFT JOIN platform_provider_execution.completion f ON f.claim_id=c.id
                  LEFT JOIN platform_model_governance.policy_revision p
                    ON p.aggregate_id=a.policy_id AND p.revision=a.policy_revision
                  WHERE c.source IN ('agent_intent','agent_session_step')
                    AND (a.policy_id=%(policy)s OR
                    p.configuration->'parent_policy'->>'resource_id'=%(policy_text)s)
                ) SELECT
                  count(*) FILTER(WHERE claim_id IS NULL) active,
                  count(*) FILTER(WHERE created_at>%(now)s-interval '60 seconds') minute_requests,
                  COALESCE(sum(tokens) FILTER(WHERE created_at>%(now)s-interval '60 seconds'),0)
                    minute_tokens,
                  COALESCE(sum(tokens) FILTER(WHERE created_at>=%(day)s),0) daily_tokens,
                  COALESCE(sum(cost) FILTER(WHERE created_at>=%(day)s),0) daily_minor_units,
                  COALESCE(sum(cost) FILTER(WHERE created_at>=%(month)s),0) monthly_minor_units,
                  COALESCE(array_agg(DISTINCT currency) FILTER(WHERE created_at>=%(month)s),
                    ARRAY[]::text[]) currencies
                FROM calls""",
                {
                    "policy": policy_id,
                    "policy_text": str(policy_id),
                    "now": now,
                    "day": day,
                    "month": month,
                    "context": CONTEXT_TOKEN_CEILING,
                },
            ).fetchone()
        assert row is not None
        return PolicyUsage(
            active=int(row["active"]),
            minute_requests=int(row["minute_requests"]),
            minute_tokens=int(row["minute_tokens"]),
            daily_tokens=int(row["daily_tokens"]),
            daily_minor_units=int(row["daily_minor_units"]),
            monthly_minor_units=int(row["monthly_minor_units"]),
            currencies=tuple(row["currencies"]),
        )

    def check(self, policy: EffectiveModelPolicy, admission: ProviderAdmission) -> None:
        for selection in policy.chain:
            check_limits(
                selection.configuration.limits,
                self.usage(selection.reference.resource_id),
                admission,
            )
