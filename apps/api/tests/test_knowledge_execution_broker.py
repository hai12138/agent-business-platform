"""Synthetic transports; the separate current-PG suite checks durable repository semantics."""

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from threading import RLock
from typing import cast
from uuid import UUID, uuid4

import pytest
from pydantic import SecretStr
from test_knowledge_execution import budget, command

from agent_platform_api.content.execution_broker import NormalKnowledgeBroker
from agent_platform_api.content.execution_domain import (
    DispatchPlan,
    DispatchResult,
    ExecutionBudget,
    ExecutionCommand,
    ExecutionError,
    ExecutionState,
    Status,
)
from agent_platform_api.content.execution_repository import PostgresKnowledgeExecution
from agent_platform_api.content_provider.domain import BrokerError, canonical, sha
from agent_platform_api.content_provider.transport import EmbeddingDestination


class Ledger:
    def __init__(self) -> None:
        self.budget_value = budget()
        self.request = command(self.budget_value)
        self.current = ExecutionState(
            command_id=self.request.id, revision=2, status="running", created_at=self.now()
        )
        self.plans: dict[str, DispatchPlan] = {}
        self.claims: set[UUID] = set()
        self.results: dict[UUID, tuple[DispatchResult, bytes | None]] = {}
        self.reuses: set[tuple[UUID, UUID]] = set()
        self.depth = 0
        self.lock = RLock()

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with self.lock:
            self.depth += 1
            try:
                yield
            finally:
                self.depth -= 1

    def now(self) -> datetime:
        return datetime.now(UTC)

    def active(self, engine: UUID) -> ExecutionCommand | None:
        return self.request if engine == self.request.engine_id else None

    def budget(self, identity: UUID) -> ExecutionBudget:
        assert identity == self.budget_value.id
        return self.budget_value

    def reserve(self, value: DispatchPlan, body: bytes) -> DispatchPlan:
        assert sha(body) == value.request_digest
        if value.request_digest not in self.plans:
            if self.current.status == "unknown":
                raise ExecutionError("knowledge_dispatch_unknown")
            self.plans[value.request_digest] = value
        return self.plans[value.request_digest]

    def result(self, identity: UUID) -> tuple[DispatchResult, bytes | None] | None:
        return self.results.get(identity)

    def embedding_origin(
        self, command: ExecutionCommand, budget: ExecutionBudget, request_digest: str
    ) -> DispatchPlan | None:
        return self.plans.get(request_digest)

    def reuse_embedding(self, command: ExecutionCommand, origin: UUID) -> bytes:
        result = self.result(origin)
        if not result or result[0].disposition != "succeeded" or result[1] is None:
            raise ExecutionError("knowledge_dispatch_unknown")
        self.reuses.add((command.id, origin))
        return result[1]

    def claim(self, identity: UUID) -> bool:
        if identity in self.claims:
            return False
        self.claims.add(identity)
        return True

    def state(self, identity: UUID) -> ExecutionState:
        assert identity == self.request.id
        return self.current

    def transition(
        self, identity: UUID, revision: int, status: Status, *, diagnostic_code: str
    ) -> ExecutionState:
        assert identity == self.request.id and revision == self.current.revision
        self.current = ExecutionState(
            command_id=identity,
            revision=revision + 1,
            status=status,
            diagnostic_code=diagnostic_code,
            created_at=self.now(),
        )
        return self.current

    def finish(self, value: DispatchResult, body: bytes | None) -> DispatchResult:
        assert value.dispatch_id in self.claims
        assert value.dispatch_id not in self.results
        self.results[value.dispatch_id] = value, body
        return value


class Authority:
    allowed = True
    reject_input = False
    secrets = 0

    def require(self, command: ExecutionCommand, budget: ExecutionBudget) -> None:
        if not self.allowed:
            raise ExecutionError("knowledge_denied")

    def inputs(self, command: ExecutionCommand, inputs: tuple[str, ...]) -> None:
        if self.reject_input:
            raise BrokerError("content_provider_invalid_request")

    def secret(self, budget: ExecutionBudget) -> SecretStr:
        self.secrets += 1
        return SecretStr("synthetic-no-real-provider-key")


class Transport:
    calls = 0
    lose = False
    invalid = False
    revoke = False
    during_send: Callable[[], None] | None = None

    def __init__(self, ledger: Ledger, authority: Authority) -> None:
        self.ledger, self.authority = ledger, authority

    def send(
        self,
        admission: EmbeddingDestination,
        body: bytes,
        secret: SecretStr,
        *,
        before_send: Callable[[], float],
    ) -> bytes:
        assert self.ledger.depth == 0
        assert self.ledger.claims
        assert before_send() > 0
        self.calls += 1
        if self.during_send:
            self.during_send()
        if self.lose:
            raise TimeoutError("synthetic_response_loss")
        if self.revoke:
            self.authority.allowed = False
        if self.invalid:
            return b'{"object":"list","data":[]}'
        value = json.loads(body)
        return canonical(
            {
                "object": "list",
                "model": value["model"],
                "data": [
                    {"object": "embedding", "index": i, "embedding": [0.1, 0.2]}
                    for i, _ in enumerate(value["input"])
                ],
                "usage": {"total_tokens": 2},
            }
        )


class Fixture:
    def __init__(self) -> None:
        self.ledger, self.authority = Ledger(), Authority()
        self.transport = Transport(self.ledger, self.authority)
        self.token = SecretStr("synthetic-engine-credential")
        self.service = NormalKnowledgeBroker(
            cast(PostgresKnowledgeExecution, self.ledger),
            engine_id=self.ledger.request.engine_id,
            token_sha256=sha(self.token.get_secret_value().encode()),
            model_handle="normal-embedding",
            authority=self.authority,
            transport=self.transport,
        )

    def execute(self, body: bytes | None = None) -> bytes:
        return self.service.execute(
            self.token,
            self.ledger.request.engine_id,
            body or canonical({"model": "normal-embedding", "input": ["报修"]}),
            uuid4(),
        )


def test_one_committed_claim_and_same_response_replay() -> None:
    f = Fixture()
    response = f.execute()
    assert f.execute() == response
    assert f.transport.calls == f.authority.secrets == len(f.ledger.claims) == 1
    assert json.loads(response)["model"] == "normal-embedding"
    assert len(f.ledger.results) == 1


def test_competing_request_during_send_cannot_send_again() -> None:
    f = Fixture()

    def duplicate() -> None:
        with pytest.raises(BrokerError, match="unknown"):
            f.execute()

    f.transport.during_send = duplicate
    f.execute()
    assert f.transport.calls == 1


def test_repeated_input_in_following_command_uses_original_charge() -> None:
    f = Fixture()
    response = f.execute()
    original = next(iter(f.ledger.plans.values()))
    f.ledger.request = f.ledger.request.model_copy(
        update={"id": uuid4(), "idempotency_key": uuid4()}
    )
    assert f.execute() == response
    assert (f.ledger.request.id, original.id) in f.ledger.reuses
    assert f.transport.calls == len(f.ledger.claims) == 1


def test_old_unknown_input_cannot_charge_following_command() -> None:
    f = Fixture()
    f.transport.lose = True
    with pytest.raises(BrokerError, match="unknown"):
        f.execute()
    f.ledger.request = f.ledger.request.model_copy(
        update={"id": uuid4(), "idempotency_key": uuid4()}
    )
    with pytest.raises(BrokerError, match="unknown"):
        f.execute()
    assert f.transport.calls == 1


@pytest.mark.parametrize("failure", ["lose", "invalid"])
def test_lost_or_invalid_response_keeps_claim_and_never_repeats(failure: str) -> None:
    f = Fixture()
    setattr(f.transport, failure, True)
    for _ in range(2):
        with pytest.raises(BrokerError, match="unknown"):
            f.execute()
    assert f.transport.calls == 1
    assert f.ledger.current.status == "unknown"
    result, raw = next(iter(f.ledger.results.values()))
    assert result.actual_tokens is None and raw is None


def test_revocation_after_send_retains_usage_but_hides_result() -> None:
    f = Fixture()
    f.transport.revoke = True
    with pytest.raises(BrokerError, match="denied"):
        f.execute()
    completion, _ = next(iter(f.ledger.results.values()))
    assert completion.disposition == "succeeded" and completion.actual_cost_minor == 1
    assert f.transport.calls == 1
    with pytest.raises(BrokerError, match="denied"):
        f.execute()
    assert f.transport.calls == 1


@pytest.mark.parametrize(
    "body",
    [
        b'{"model":"normal-embedding","input":["a"],"input":["b"]}',
        b'{"model":"other","input":["a"]}',
        b'{"model":"normal-embedding","input":["a"],"dimensions":true}',
        b'{"model":"normal-embedding","input":[]}',
        b'{"model":"normal-embedding","input":[1]}',
    ],
)
def test_bad_envelope_does_not_reserve_or_call(body: bytes) -> None:
    f = Fixture()
    with pytest.raises(BrokerError, match="invalid_request"):
        f.execute(body)
    assert not f.ledger.claims and not f.ledger.plans and f.transport.calls == 0


def test_identity_and_source_authority_are_checked_before_secret() -> None:
    f = Fixture()
    with pytest.raises(BrokerError, match="denied"):
        f.service.execute(SecretStr("different"), f.ledger.request.engine_id, b"{}", uuid4())
    f.authority.allowed = False
    with pytest.raises(BrokerError, match="denied"):
        f.execute()
    assert f.authority.secrets == f.transport.calls == 0
    assert not f.ledger.plans
