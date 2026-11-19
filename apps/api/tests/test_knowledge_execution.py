from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import uuid4

import pytest
from pydantic import ValidationError

from agent_platform_api.content.configuration import ExactConfigurationReference
from agent_platform_api.content.execution_domain import (
    BudgetUsage,
    DispatchPlan,
    DispatchResult,
    EmbeddingConfiguration,
    ExecutionBudget,
    ExecutionCommand,
    SpendLimit,
    allows_transition,
)


def budget() -> ExecutionBudget:
    owner = uuid4()
    now = datetime.now(UTC)
    model = EmbeddingConfiguration(
        model=ExactConfigurationReference(id=uuid4(), revision=1, sha256="a" * 64),
        credential_generation=uuid4(),
        owner_id=owner,
        provider="synthetic",
        upstream_model="synthetic-embedding",
        endpoint="https://example.test/embeddings",
        allowed_addresses=("192.0.2.1",),
        dimensions=2,
        rate_numerator=1,
        rate_denominator=10,
        currency="CNY",
    )
    return ExecutionBudget(
        id=uuid4(),
        owner_id=owner,
        generation_id=uuid4(),
        configuration_digest="b" * 64,
        kind="process",
        model=model,
        limit=SpendLimit(
            max_requests=3,
            max_input_bytes=1000,
            max_tokens=30,
            max_cost_minor=3,
            request_max_tokens=10,
        ),
        created_at=now,
        expires_at=now + timedelta(hours=1),
        idempotency_key=uuid4(),
        trace_id=uuid4(),
    )


def command(value: ExecutionBudget) -> ExecutionCommand:
    return ExecutionCommand(
        id=uuid4(),
        actor_id=value.owner_id,
        asset_id=uuid4(),
        source_revision=1,
        generation_id=value.generation_id,
        source_digest="c" * 64,
        configuration_digest=value.configuration_digest,
        budget_id=value.id,
        kind="process",
        engine_id=uuid4(),
        idempotency_key=uuid4(),
        trace_id=uuid4(),
        created_at=value.created_at,
    )


def plan(value: ExecutionCommand, body: bytes = b"synthetic") -> DispatchPlan:
    return DispatchPlan(
        id=uuid4(),
        command_id=value.id,
        step="embedding:" + sha256(body).hexdigest(),
        kind="embedding",
        request_digest=sha256(body).hexdigest(),
        input_bytes=len(body),
        max_tokens=10,
        max_cost_minor=1,
        created_at=value.created_at,
    )


@pytest.mark.parametrize("tokens,expected", [(0, 0), (1, 1), (10, 1), (11, 2), (30, 3)])
def test_integer_cost_rounds_up_per_request(tokens: int, expected: int) -> None:
    assert budget().model.cost(tokens) == expected


@pytest.mark.parametrize("tokens", [-1, True, 1.5])
def test_cost_rejects_invalid_usage(tokens: int) -> None:
    with pytest.raises(ValueError, match="invalid_embedding_usage"):
        budget().model.cost(tokens)


@pytest.mark.parametrize(
    "change",
    [
        {"audience": "authorized_knowledge_readers"},
        {"owner_id": uuid4()},
        {"expires_at": datetime.now(UTC) + timedelta(days=91)},
        {"expires_at": datetime.now(UTC) - timedelta(days=1)},
    ],
)
def test_budget_has_exact_owner_lifetime_and_processing_purpose(change: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ExecutionBudget.model_validate({**budget().model_dump(), **change})


def test_query_delegation_is_explicit_and_query_is_retained_exactly() -> None:
    value = ExecutionBudget.model_validate(
        {**budget().model_dump(), "kind": "retrieve", "audience": "authorized_knowledge_readers"}
    )
    query = "  报修后由谁处理？\n"
    result = ExecutionCommand.model_validate(
        {
            **command(value).model_dump(),
            "kind": "retrieve",
            "publication_id": uuid4(),
            "query": query,
        }
    )
    assert result.query == query
    assert query not in repr(result)


@pytest.mark.parametrize(
    "change",
    [
        {"kind": "retrieve"},
        {"query": "query"},
        {"publication_id": uuid4()},
        {"kind": "retrieve", "publication_id": uuid4(), "query": "   "},
    ],
)
def test_operation_cannot_conflate_process_and_retrieval(change: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ExecutionCommand.model_validate({**command(budget()).model_dump(), **change})


def test_reservation_checks_each_parent_limit_and_does_not_round_down() -> None:
    value = budget()
    dispatch = plan(command(value))
    assert BudgetUsage(requests=0, input_bytes=0, tokens=0, cost_minor=0).permits(dispatch, value)
    for changes in ({"requests": 3}, {"input_bytes": 1000}, {"tokens": 30}, {"cost_minor": 3}):
        used = BudgetUsage.model_validate(
            {"requests": 0, "input_bytes": 0, "tokens": 0, "cost_minor": 0, **changes}
        )
        assert not used.permits(dispatch, value)
    wrong_cost = dispatch.model_copy(update={"max_cost_minor": 2})
    assert not BudgetUsage(requests=0, input_bytes=0, tokens=0, cost_minor=0).permits(
        wrong_cost, value
    )


def test_unknown_never_claims_usage_or_response() -> None:
    unknown = dict(dispatch_id=uuid4(), disposition="unknown", created_at=datetime.now(UTC))
    assert DispatchResult.model_validate(unknown).actual_cost_minor is None
    for changes in ({"response_sha256": "a" * 64}, {"actual_tokens": 1, "actual_cost_minor": 1}):
        with pytest.raises(ValidationError):
            DispatchResult.model_validate({**unknown, **changes})


def test_terminal_commands_cannot_restart_and_unknown_cannot_redispatch() -> None:
    for status in ("queued", "running", "waiting_engine", "unknown", "completed", "failed"):
        assert not allows_transition("completed", status)
        assert not allows_transition("failed", status)
    assert not allows_transition("unknown", "running")
    assert allows_transition("running", "waiting_engine")
    assert allows_transition("waiting_engine", "completed")


def test_budget_lifetime_allows_ninety_days_and_rejects_one_second_more() -> None:
    created = datetime.now(UTC)
    base = budget().model_dump() | {"created_at": created}
    ExecutionBudget.model_validate({**base, "expires_at": created + timedelta(days=90)})
    with pytest.raises(ValidationError):
        ExecutionBudget.model_validate(
            {**base, "expires_at": created + timedelta(days=90, seconds=1)}
        )
